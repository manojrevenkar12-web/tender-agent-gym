"""A small durable workflow runtime: an append-only event log, state rebuilt by replay, and an outbox.

Every change to a tender's state is an event written before anything is sent. Messages to carriers and shippers
go through the outbox with an idempotency key, so a crash between deciding to send and sending means the message is
sent once on recovery, never twice. Without durability (`durable=False`) state lives in memory: a crash loses it,
the tender starts again, and every request goes out a second time.
"""
from __future__ import annotations

import json
import sqlite3
import time
from collections.abc import Callable


class Crash(Exception):
    """The worker process died."""


class Runtime:
    def __init__(self, reducer: Callable[[dict, str, dict], dict], durable: bool = True):
        self.reducer, self.durable = reducer, durable
        self.db = sqlite3.connect(":memory:")
        self.db.execute("CREATE TABLE events (wf TEXT, seq INTEGER, kind TEXT, data TEXT, PRIMARY KEY (wf, seq))")
        self.db.execute("CREATE TABLE outbox (key TEXT PRIMARY KEY, wf TEXT, kind TEXT, data TEXT, sent INTEGER)")
        self.states: dict[str, dict] = {}
        self.seq: dict[str, int] = {}
        self.sent_mem: set[str] = set()
        self.stats = {"events": 0, "crashes": 0, "recovered": 0, "lost": 0, "replayed": 0, "replay_s": 0.0,
                      "sent": 0, "deduplicated": 0}
        self.crash_next_send = False

    # ---- events ----------------------------------------------------------------------------------------------
    def append(self, wf: str, kind: str, data: dict) -> dict:
        state = self.state(wf) if kind != "started" else {}
        if state is None:
            raise KeyError(wf)
        n = self.seq.get(wf, 0) + 1
        self.seq[wf] = n
        if self.durable:
            self.db.execute("INSERT INTO events VALUES (?,?,?,?)", (wf, n, kind, json.dumps(data)))
        self.states[wf] = self.reducer(state, kind, data)
        self.stats["events"] += 1
        return self.states[wf]

    def state(self, wf: str) -> dict | None:
        if wf in self.states:
            return self.states[wf]
        if not self.durable:
            return None
        t = time.perf_counter()
        state: dict = {}
        n = 0
        for kind, data in self.db.execute("SELECT kind, data FROM events WHERE wf=? ORDER BY seq", (wf,)):
            state = self.reducer(state, kind, json.loads(data))
            n += 1
        if n == 0:
            return None
        self.stats["replayed"] += n
        self.stats["replay_s"] += time.perf_counter() - t
        self.seq[wf] = n
        self.states[wf] = state
        return state

    def workflows(self) -> list[str]:
        if self.durable:
            return [r[0] for r in self.db.execute("SELECT DISTINCT wf FROM events")]
        return list(self.states)

    # ---- outbox ----------------------------------------------------------------------------------------------
    def send(self, wf: str, key: str, kind: str, data: dict, deliver: Callable[[dict], None]) -> bool:
        """Records the message, then delivers it. Returns False if this key was already delivered."""
        if self.durable:
            cur = self.db.execute("INSERT OR IGNORE INTO outbox VALUES (?,?,?,?,0)", (key, wf, kind, json.dumps(data)))
            if cur.rowcount == 0:
                sent = self.db.execute("SELECT sent FROM outbox WHERE key=?", (key,)).fetchone()[0]
                if sent:
                    self.stats["deduplicated"] += 1
                    return False
            if self.crash_next_send:
                self.crash_next_send = False
                raise Crash(key)
            deliver(data)
            self.db.execute("UPDATE outbox SET sent=1 WHERE key=?", (key,))
        else:
            if key in self.sent_mem:
                self.stats["deduplicated"] += 1
                return False
            deliver(data)
            self.sent_mem.add(key)
        self.stats["sent"] += 1
        return True

    def was_sent(self, key: str) -> bool:
        if not self.durable:
            return key in self.sent_mem
        row = self.db.execute("SELECT sent FROM outbox WHERE key=?", (key,)).fetchone()
        return bool(row and row[0])

    def pending(self) -> list[tuple[str, str, str, dict]]:
        """Messages recorded but not delivered when the worker died."""
        if not self.durable:
            return []
        return [(k, wf, kind, json.loads(d)) for k, wf, kind, d in
                self.db.execute("SELECT key, wf, kind, data FROM outbox WHERE sent=0")]

    # ---- failure -----------------------------------------------------------------------------------------------
    def crash(self) -> None:
        self.stats["crashes"] += 1
        if not self.durable:
            self.stats["lost"] += len(self.states)
            self.sent_mem.clear()
            self.seq.clear()
        self.states.clear()

    def recover(self, deliver: Callable[[str, str, dict], None]) -> int:
        """Rebuilds every open workflow and delivers what was recorded but not sent."""
        n = 0
        for wf in self.workflows():
            if self.state(wf) is not None:
                n += 1
        for key, wf, kind, data in self.pending():
            deliver(wf, kind, data)
            self.db.execute("UPDATE outbox SET sent=1 WHERE key=?", (key,))
            self.stats["sent"] += 1
        self.stats["recovered"] += n
        return n
