"""A quarter of tenders under one design: the agent (with its harness switches) or a pricing team by hand.

Time is simulated in hours. Carriers, shippers, analysts and worker crashes are events in one queue. The agent's
own reading of workbooks and replies is the real code in `parse/`; only what the gym's people and models do is
simulated. Every design meets the same tenders, the same carriers and the same luck.
"""
from __future__ import annotations

import heapq
import math
import random
import zlib

from ..agent.rates import BafBook, cost, index
from ..gym.award import competitor_price, true_cost, wins
from ..gym.carriers import reply
from ..gym.ports import region
from ..gym.world import Lane, Tender
from ..parse.locations import normalise
from ..parse.replies import RateLine
from ..parse.replies import parse as parse_reply
from ..parse.workbook import parse as parse_workbook
from ..runtime.engine import Crash, Runtime

_WB: dict = {}
_RP: dict = {}


def parsed_workbook(t: Tender, content_typing: bool):
    k = (t.id, len(t.workbook), hash(t.workbook), content_typing)
    if k not in _WB:
        _WB[k] = parse_workbook(t.workbook, content_typing=content_typing)
    return _WB[k]


def parsed_reply(msg: dict):
    k = (msg["format"], hash(msg["text"]), hash(msg["attachment"] or b""))
    if k not in _RP:
        if len(_RP) > 20000:
            _RP.clear()
        _RP[k] = parse_reply(msg)
    lines, unread = _RP[k]
    return list(lines), list(unread)


def _rng(*key) -> random.Random:
    return random.Random(zlib.crc32(repr(key).encode()))


class Analysts:
    """People who work office hours on weekdays; book() returns when a task finishes."""

    def __init__(self, n: int, hours: tuple[int, int]):
        self.free = [0.0] * n
        self.h0, self.h1 = hours

    def _open(self, t: float) -> float:
        while True:
            day, h = divmod(t, 24)
            if day % 7 >= 5:
                t = (day // 7 * 7 + 7) * 24 + self.h0
            elif h < self.h0:
                t = day * 24 + self.h0
            elif h >= self.h1:
                t = (day + 1) * 24 + self.h0
            else:
                return t

    def book(self, ready: float, hours: float) -> float:
        i = min(range(len(self.free)), key=lambda k: self.free[k])
        t = self._open(max(ready, self.free[i]))
        left = hours
        while left > 1e-9:
            t = self._open(t)
            day_end = (t // 24) * 24 + self.h1
            step = min(left, day_end - t)
            t += step
            left -= step
        self.free[i] = t
        return t


def reduce(state: dict, kind: str, d: dict) -> dict:
    """The tender workflow's state is a fold over its events (the runtime replays these after a crash)."""
    s = dict(state)
    if kind == "started":
        s = {"id": d["id"], "deadline": d["deadline"], "contract": d["contract"], "lanes": {}, "rfq": {},
             "quotes": {}, "asked": [], "flags": {}, "bid": None, "done": False, "batches": 0}
    elif kind == "parsed":
        s["lanes"] = d["lanes"]
    elif kind == "asked":
        s["asked"] = s["asked"] + d["refs"]
    elif kind == "located":
        lanes = dict(s["lanes"])
        for ref, v in d["lanes"].items():
            lanes[ref] = {**lanes[ref], **v}
        s["lanes"] = lanes
    elif kind == "rfq_sent":
        rfq = dict(s["rfq"])
        rfq[d["key"]] = {"carrier": d["carrier"], "refs": d["refs"], "attempt": d["attempt"], "at": d["at"],
                         "answered": False}
        s["rfq"], s["batches"] = rfq, max(s["batches"], d.get("batch", 0) + 1)
    elif kind == "quotes":
        q = {k: list(v) for k, v in s["quotes"].items()}
        for line in d["lines"]:
            q.setdefault(line["ref"], []).append(line)
        s["quotes"] = q
        rfq = dict(s["rfq"])
        for k in d["answered"]:
            if k in rfq:
                rfq[k] = {**rfq[k], "answered": True}
        s["rfq"] = rfq
    elif kind == "flagged":
        s["flags"] = {**s["flags"], **d["flags"]}
    elif kind == "priced":
        s["bid"] = d["bid"]
    elif kind == "submitted":
        s["done"] = True
        s["bid"] = d["bid"]
    return s


class Sim:
    def __init__(self, W: dict, A: dict, L: dict, split: str, seed: int, design: dict, tenders: list[Tender],
                 winmodel):
        self.W, self.A, self.L, self.split, self.seed, self.d = W, A, L, split, seed, design
        self.tenders = {t.id: t for t in tenders}
        self.win = winmodel
        self.q: list = []
        self.n = 0
        self.rt = Runtime(reduce, durable=design.get("durable", True))
        self.people = Analysts(W["people"]["analysts"], tuple(W["people"]["hours"]))
        self.baf = BafBook(A["default_baf_share"])
        self.carriers = {c["id"]: c for c in W["carriers"]}
        self.epoch = 0
        self.m = {"emails": 0, "duplicate_emails": 0, "chases": 0, "requotes": 0, "questions": 0,
                  "analyst_h": 0.0, "llm_eur": 0.0, "lines_read": 0, "lines_by_model": 0, "lines_rejected": 0,
                  "quotes_lost": 0, "manual_maps": 0, "peak_open_requests": 0}
        self.delivered: dict[str, int] = {}
        self.manual_state: dict[str, dict] = {}
        self.results: dict[str, dict] = {}

    # ---- queue ------------------------------------------------------------------------------------------------
    def at(self, t: float, kind: str, **data):
        self.n += 1
        heapq.heappush(self.q, (t, self.n, kind, data))

    def run(self) -> dict:
        for t in self.tenders.values():
            self.at(t.arrival_h, "tender", tid=t.id)
            self.at(t.deadline_h, "deadline", tid=t.id, epoch=0)
        if self.d["mode"] == "agent":
            rate = self.W["runtime"]["crashes_per_day"]
            r = _rng(self.seed, self.split, "crashes")
            storms = [s for s in self.W["shocks"].get(self.split, []) if s["kind"] == "crash_storm"]
            t = 0.0
            while t < self.W["days"] * 24 + 400:
                day = t / 24
                f = math.prod(s["factor"] for s in storms if s["start"] <= day < s["start"] + s["days"])
                t += r.expovariate(rate * f / 24)
                self.at(t, "crash", mid_send=r.random() < self.A["crash_mid_send"])
        while self.q:
            t, _, kind, data = heapq.heappop(self.q)
            self.now = t
            try:
                getattr(self, f"on_{kind}")(**data)
            except Crash:
                self._crashed(mid_send=False)
        return self.totals()

    # ---- delivery to the gym ------------------------------------------------------------------------------------
    def _deliver(self, tid: str, kind: str, data: dict):
        k = data["key"]
        self.delivered[k] = self.delivered.get(k, 0) + 1
        if self.delivered[k] > 1:
            self.m["duplicate_emails"] += 1
        if kind == "ask":
            r = _rng(self.seed, self.split, tid, "answer", tuple(data["refs"]))
            if r.random() < self.W["shipper"]["answer_p"]:
                self.at(self.now + r.uniform(*self.W["shipper"]["answer_hours"]), "answer", tid=tid,
                        refs=data["refs"])
            return
        self.m["emails"] += 1
        t = self.tenders[tid]
        st = self.rt.state(tid)
        lanes = [Lane(ref, st["lanes"][ref]["o"], st["lanes"][ref]["d"], st["lanes"][ref]["eq"],
                      st["lanes"][ref]["rf"], 1, "", "") for ref in data["refs"]]
        msg = reply(self.W, self.seed, self.split, self.carriers[data["carrier"]], t.id, lanes, self.now,
                    data["attempt"])
        if msg is not None:
            self.at(msg["at_h"], "message", tid=tid, key=k, msg=msg)

    def send(self, tid: str, key: str, kind: str, data: dict):
        data = {**data, "key": key}
        self.rt.send(tid, key, kind, data, lambda dd: self._deliver(tid, kind, dd))

    # ---- agent ----------------------------------------------------------------------------------------------------
    def on_tender(self, tid: str):
        if self.d["mode"] == "manual":
            return self.manual(self.tenders[tid])
        self.start(tid)

    def start(self, tid: str):
        t = self.tenders[tid]
        self.rt.append(tid, "started", {"id": tid, "deadline": t.deadline_h, "contract": t.contract_start_day})
        self.m["llm_eur"] += self.W["llm"]["eur_per_tender"]
        p = parsed_workbook(t, self.d.get("content_typing", True))
        if not p.ok:  # a person maps the workbook by hand
            self.m["manual_maps"] += 1
            hours = len(t.lanes) * self.W["people"]["minutes"]["map_lane"] / 60
            self.m["analyst_h"] += hours
            done = self.people.book(self.now, hours)
            lanes = {ln.ref: {"o": ln.origin, "d": ln.dest, "eq": ln.equipment, "rf": ln.reefer, "vol": ln.volume,
                              "conf": 1.0} for ln in t.lanes}
            self.at(done, "mapped", tid=tid, lanes=lanes, epoch=self.epoch)
            return
        lanes = {}
        for pl in p.lanes:
            mo, md = normalise(pl.origin_text), normalise(pl.dest_text)
            if pl.equipment is None or mo.code is None or md.code is None:
                continue
            lanes[pl.ref] = {"o": mo.code, "d": md.code, "eq": pl.equipment, "rf": pl.reefer,
                             "vol": pl.volume or 0, "conf": min(mo.confidence, md.confidence)}
        self.on_mapped(tid, lanes, self.epoch)

    def on_mapped(self, tid: str, lanes: dict, epoch: int):
        if epoch != self.epoch and not self.rt.durable:
            return
        st = self.rt.append(tid, "parsed", {"lanes": lanes})
        unsure = [ref for ref, v in st["lanes"].items() if v["conf"] < self.A["location_confidence"]]
        if unsure and self.d.get("clarify", True):
            self.rt.append(tid, "asked", {"refs": unsure})
            self.m["questions"] += 1
            self.send(tid, f"{tid}:ask", "ask", {"refs": unsure})
            self.at(self.now + self.A["clarify_wait_h"], "clarify_timeout", tid=tid, epoch=self.epoch)
        sure = [ref for ref in st["lanes"] if ref not in unsure or not self.d.get("clarify", True)]
        if unsure and not self.d.get("clarify", True):
            self.rt.append(tid, "flagged", {"flags": {ref: "guessed port" for ref in unsure}})
        self.request(tid, sure)
        self.at(st["deadline"] - self.A["price_before_h"], "price", tid=tid, epoch=self.epoch)

    def on_answer(self, tid: str, refs: list[str]):
        st = self.rt.state(tid)
        if st is None or st["done"]:
            return
        t = self.tenders[tid]
        truth = {ln.ref: ln for ln in t.lanes}
        fixed = {ref: {"o": truth[ref].origin, "d": truth[ref].dest, "conf": 1.0} for ref in refs if ref in truth
                 and ref in st["lanes"]}
        st = self.rt.append(tid, "located", {"lanes": fixed})
        pending = [ref for ref in fixed if not any(ref in r["refs"] for r in st["rfq"].values())]
        self.request(tid, pending)

    def on_clarify_timeout(self, tid: str, epoch: int):
        st = self.rt.state(tid)
        if st is None or st["done"]:
            return
        left = [ref for ref in st["asked"] if st["lanes"][ref]["conf"] < 1.0 and
                not any(ref in r["refs"] for r in st["rfq"].values())]
        if left:
            self.rt.append(tid, "flagged", {"flags": {ref: "guessed port" for ref in left}})
            self.request(tid, left)

    def request(self, tid: str, refs: list[str], attempt: int = 0, only: set | None = None):
        if not refs:
            return
        st = self.rt.state(tid)
        batch = st["batches"]
        by_carrier: dict[str, list[str]] = {}
        for ref in refs:
            v = st["lanes"][ref]
            for c in self.W["carriers"]:
                if (only is None or c["id"] in only) and region(v["o"]) in c["regions"] and \
                        region(v["d"]) in c["regions"]:
                    by_carrier.setdefault(c["id"], []).append(ref)
        keys = {}
        for cid, rs in by_carrier.items():  # record the whole plan first, then send
            keys[cid] = f"{tid}:{cid}:b{batch}:a{attempt}"
            self.rt.append(tid, "rfq_sent", {"key": keys[cid], "carrier": cid, "refs": rs, "attempt": attempt,
                                             "at": self.now, "batch": batch})
        for cid, rs in by_carrier.items():
            key = keys[cid]
            self.send(tid, key, "rfq", {"carrier": cid, "refs": rs, "attempt": attempt})
            if self.d.get("chase", True) and attempt == 0:
                for i, h in enumerate(self.A["chase_after_h"]):
                    self.at(self.now + h, "chase", tid=tid, key=key, n=i + 1, epoch=self.epoch)
        open_req = sum(len(r["refs"]) for s in self.rt.states.values() if not s.get("done")
                       for r in s.get("rfq", {}).values() if not r["answered"])
        self.m["peak_open_requests"] = max(self.m["peak_open_requests"], open_req)

    def on_chase(self, tid: str, key: str, n: int, epoch: int):
        st = self.rt.state(tid)
        if st is None or st["done"] or key not in st["rfq"] or st["rfq"][key]["answered"]:
            return
        if self.now > st["deadline"] - self.A["stop_chasing_h"]:
            return
        r = st["rfq"][key]
        self.m["chases"] += 1
        ck = f"{key}:chase{n}"
        self.rt.append(tid, "rfq_sent", {"key": ck, "carrier": r["carrier"], "refs": r["refs"], "attempt": n,
                                         "at": self.now, "batch": st["batches"] - 1})
        self.send(tid, ck, "rfq", {"carrier": r["carrier"], "refs": r["refs"], "attempt": n})

    def on_message(self, tid: str, key: str, msg: dict):
        st = self.rt.state(tid)
        if st is None or st["done"]:
            return
        if key not in st["rfq"]:  # the request this answers was lost with the worker's memory
            self.m["quotes_lost"] += len(msg["truth"])
            return
        lines, unread = parsed_reply(msg)
        self.m["llm_eur"] += self.W["llm"]["eur_per_message"]
        lines += self.model_reads(msg, lines, unread)
        sent_refs = set(st["rfq"][key]["refs"])
        out, bad_validity = [], []
        validate = self.d.get("validate", True)
        for ln in lines:
            if ln.no_service:
                continue
            ref = ln.ref if ln.ref in sent_refs else self._match(st, sent_refs, ln)
            if ref is None or ln.base is None:
                self.m["lines_rejected"] += 1
                continue
            self.baf.learn(msg["carrier"], ln)
            eur, how = cost(ln, msg["carrier"], self.A, self.baf, validate)
            v = st["lanes"][ref]
            if validate:
                idx = index(v["o"], v["d"], v["eq"], v["rf"], self.W)
                if not (self.A["plausible"][0] <= eur / idx <= self.A["plausible"][1]):
                    self.m["lines_rejected"] += 1
                    continue
                if ln.valid_until_day is not None and ln.valid_until_day < st["contract"]:
                    bad_validity.append(ref)
                    continue
            out.append({"ref": ref, "carrier": msg["carrier"], "cost": eur, "baf": how["baf"],
                        "valid": ln.valid_until_day, "issued": self.now, "source": ln.source})
            self.m["lines_read"] += 1
        self.rt.append(tid, "quotes", {"lines": out, "answered": [k for k, r in st["rfq"].items()
                                                                  if r["carrier"] == msg["carrier"]
                                                                  and r["refs"] == st["rfq"][key]["refs"]]})
        if bad_validity and self.now < st["deadline"] - self.A["stop_chasing_h"]:
            self.m["requotes"] += 1
            st2 = self.rt.state(tid)
            rk = f"{key}:requote"
            self.rt.append(tid, "rfq_sent", {"key": rk, "carrier": msg["carrier"], "refs": bad_validity,
                                             "attempt": 9, "at": self.now, "batch": st2["batches"] - 1})
            self.send(tid, rk, "rfq", {"carrier": msg["carrier"], "refs": bad_validity, "attempt": 9})

    def _match(self, st: dict, refs: set, ln: RateLine) -> str | None:
        hits = [r for r in refs if st["lanes"][r]["o"] == ln.origin and st["lanes"][r]["d"] == ln.dest and
                st["lanes"][r]["eq"] == ln.equipment]
        return hits[0] if len(hits) == 1 else None

    def model_reads(self, msg: dict, lines: list[RateLine], unread: list[str]) -> list[RateLine]:
        """A model reads the sentences the rules could not (simulated: right with probability free_text_p)."""
        if not unread:
            return []
        got = {ln.ref for ln in lines if ln.ref} | {(ln.origin, ln.dest, ln.equipment) for ln in lines}
        missing = [q for q in msg["truth"] if q["ref"] not in got and (q["origin"], q["dest"], q["equipment"])
                   not in got]
        fx = self.W["usd_eur"] if msg["currency"] == "USD" else 1.0
        out = []
        for q in missing[: len(unread)]:
            r = _rng(self.seed, self.split, msg["tender"], msg["carrier"], q["ref"], "model")
            ok = r.random() < self.W["llm"]["free_text_p"]
            base = q["base_eur"] / fx * (1 if ok else r.choice([0.1, 10, 0.9, 1.1]))
            out.append(RateLine(q["ref"], q["origin"], q["dest"], q["equipment"], base,
                                None if q["base_only"] else q["baf_eur"] / fx, False, msg["currency"],
                                q["valid_until_day"], source="model"))
            self.m["lines_by_model"] += 1
        return out

    def on_price(self, tid: str, epoch: int):
        st = self.rt.state(tid)
        if st is None or st["done"] or st["bid"] is not None:
            return
        bid, flags = {}, dict(st["flags"])
        for ref, v in st["lanes"].items():
            qs = st["quotes"].get(ref, [])
            if not qs:
                continue
            best = min(qs, key=lambda q: q["cost"])
            lane = Lane(ref, v["o"], v["d"], v["eq"], v["rf"], int(v["vol"] or 1), "", "")
            if self.d.get("win_model", True):
                m, _ = self.win.best_margin(lane, best["cost"], self.A["margin_grid"][1:])
            else:
                m = self.A["fixed_margin"]
            bid[ref] = {**best, "margin": m, "price": best["cost"] * (1 + m), "o": v["o"], "d": v["d"],
                        "eq": v["eq"]}
            if best["baf"] == "estimated":
                flags.setdefault(ref, "bunker surcharge estimated")
            if best["source"] == "model" and len(qs) == 1:
                flags.setdefault(ref, "only quote read by a model")
        flags = {k: v for k, v in flags.items() if k in bid}
        st = self.rt.append(tid, "priced", {"bid": bid})
        if self.d.get("review", True) and flags:
            hours = len(flags) * self.W["people"]["minutes"]["review_lane"] / 60
            self.m["analyst_h"] += hours
            done = self.people.book(self.now, hours)
            if done <= st["deadline"]:
                self.at(done, "reviewed", tid=tid, refs=list(flags))
                return
        self.at(self.now, "submit", tid=tid)

    def on_reviewed(self, tid: str, refs: list[str]):
        """A pricing analyst checks each flagged lane: confirms the port and gets the real surcharge."""
        st = self.rt.state(tid)
        if st is None or st["done"]:
            return
        t = self.tenders[tid]
        truth = {ln.ref: ln for ln in t.lanes}
        bid = dict(st["bid"])
        for ref in refs:
            if ref not in bid or ref not in truth:
                continue
            b, ln = bid[ref], truth[ref]
            r = _rng(self.seed, self.split, tid, ref, "review")
            if (b["o"], b["d"]) != (ln.origin, ln.dest) and r.random() < 0.9:
                bid.pop(ref)  # wrong port: withdrawn rather than bid blind
                continue
            if b["baf"] == "estimated" or b["source"] == "model":
                c = self.carriers[b["carrier"]]
                real = true_cost(self.W, self.seed, self.split, c, Lane(ref, b["o"], b["d"], b["eq"], ln.reefer, 1,
                                                                        "", ""), b["issued"] / 24)
                bid[ref] = {**b, "cost": real, "price": real * (1 + b["margin"]), "baf": "confirmed"}
        self.rt.append(tid, "priced", {"bid": bid})
        self.on_submit(tid)

    def on_submit(self, tid: str):
        st = self.rt.state(tid)
        if st is None or st["done"]:
            return
        self.rt.append(tid, "submitted", {"bid": st["bid"] or {}})
        self.score(self.tenders[tid], st["bid"] or {}, self.now)

    def on_deadline(self, tid: str, epoch: int):
        if self.d["mode"] == "manual":
            return
        st = self.rt.state(tid)
        if st is not None and not st["done"]:
            if st["bid"] is None:
                self.on_price(tid, self.epoch)
            st = self.rt.state(tid)
            if not st["done"]:
                self.on_submit(tid)

    # ---- failure ------------------------------------------------------------------------------------------------
    def on_crash(self, mid_send: bool):
        if mid_send and self.rt.durable:
            self.rt.crash_next_send = True
            return
        self._crashed(mid_send)

    def _crashed(self, mid_send: bool):
        open_ids = [tid for tid, s in self.rt.states.items() if not s.get("done")]
        if not self.rt.durable:
            for tid in open_ids:
                st = self.rt.states[tid]
                self.m["quotes_lost"] += sum(len(v) for v in st["quotes"].values())
        self.rt.crash()
        self.epoch += 1
        if self.rt.durable:
            self.rt.recover(lambda wf, kind, data: self._deliver(wf, kind, data))
            for tid in open_ids:  # requests planned in the log but never handed to the outbox
                st = self.rt.state(tid)
                for key, r in st["rfq"].items():
                    if not self.rt.was_sent(key):
                        self.send(tid, key, "rfq", {"carrier": r["carrier"], "refs": r["refs"],
                                                    "attempt": r["attempt"]})
        else:
            for tid in open_ids:  # the inbox still holds the tender: start it again from nothing
                if self.now < self.tenders[tid].deadline_h:
                    self.start(tid)

    # ---- the pricing team by hand ---------------------------------------------------------------------------------
    def manual(self, t: Tender):
        """Two analysts in a spreadsheet: map the lanes, email carriers, chase once, key replies, price at the end.
        Every task is booked when it becomes possible, so the team's time is spent in the order work arrives."""
        P = self.W["people"]["minutes"]
        hours = len(t.lanes) * P["map_lane"] / 60 + sum(bool(ln.ambiguous) for ln in t.lanes) * P[
            "answer_question"] / 60
        self.m["analyst_h"] += hours
        self.at(self.people.book(self.now, hours), "m_mapped", tid=t.id)

    def on_m_mapped(self, tid: str):
        t, P = self.tenders[tid], self.W["people"]["minutes"]
        r = _rng(self.seed, self.split, tid, "manual")
        lanes = {}
        for ln in t.lanes:
            o = ln.origin if r.random() > 0.01 else (normalise(ln.origin_written).code or ln.origin)
            lanes[ln.ref] = {"o": o, "d": ln.dest, "eq": ln.equipment, "rf": ln.reefer, "vol": ln.volume}
        carriers: dict[str, list[str]] = {}
        for ref, v in lanes.items():
            for c in self.W["carriers"]:
                if region(v["o"]) in c["regions"] and region(v["d"]) in c["regions"]:
                    carriers.setdefault(c["id"], []).append(ref)
        hours = len(carriers) * P["rfq_email"] / 60
        self.m["analyst_h"] += hours
        sent = self.people.book(self.now, hours)
        self.manual_state[tid] = {"lanes": lanes, "quotes": {}}
        for cid, refs in carriers.items():
            req = [Lane(ref, lanes[ref]["o"], lanes[ref]["d"], lanes[ref]["eq"], lanes[ref]["rf"], 1, "", "")
                   for ref in refs]
            for attempt, when in ((0, sent), (1, sent + 72)):
                if when >= t.deadline_h - 24:
                    break
                self.m["emails"] += 1
                if attempt:
                    self.m["chases"] += 1
                    self.m["analyst_h"] += P["rfq_email"] / 120
                msg = reply(self.W, self.seed, self.split, self.carriers[cid], t.id, req, when, attempt)
                if msg is not None:
                    self.at(msg["at_h"], "m_reply", tid=tid, msg=msg)
                    break
        self.at(max(self.now, t.deadline_h - 30), "m_price", tid=tid)

    def on_m_reply(self, tid: str, msg: dict):
        t, P = self.tenders[tid], self.W["people"]["minutes"]
        hours = len(msg["truth"]) * P["key_rate_line"] / 60
        self.m["analyst_h"] += hours
        if self.people.book(self.now, hours) > t.deadline_h - 4:
            return
        for q in msg["truth"]:
            if q["valid_until_day"] >= t.contract_start_day:
                self.manual_state[tid]["quotes"].setdefault(q["ref"], []).append(
                    {"carrier": msg["carrier"], "cost": q["base_eur"] + q["baf_eur"], "issued": msg["at_h"],
                     "valid": q["valid_until_day"], "baf": "stated", "source": "person"})

    def on_m_price(self, tid: str):
        t, P, ms = self.tenders[tid], self.W["people"]["minutes"], self.manual_state[tid]
        bid = {}
        for ref, qs in ms["quotes"].items():
            done = self.people.book(self.now, P["price_lane"] / 60)
            if done > t.deadline_h:
                break
            self.m["analyst_h"] += P["price_lane"] / 60
            best = min(qs, key=lambda q: q["cost"])
            v = ms["lanes"][ref]
            m = self.A["fixed_margin"]
            bid[ref] = {**best, "margin": m, "price": best["cost"] * (1 + m), "o": v["o"], "d": v["d"], "eq": v["eq"]}
        self.score(t, bid, t.deadline_h)

    # ---- scoring against the gym's truth --------------------------------------------------------------------------
    def score(self, t: Tender, bid: dict, at: float):
        if t.id in self.results:
            return
        res = {"lanes": len(t.lanes), "bid": 0, "won": 0, "profit": 0.0, "won_at_loss": 0, "leak": 0.0,
               "wrong_port": 0, "expired_used": 0, "baf_missed": 0, "volume_won": 0}
        for ln in t.lanes:
            b = bid.get(ln.ref)
            if not b:
                continue
            res["bid"] += 1
            c = self.carriers[b["carrier"]]
            wrong = (b["o"], b["d"]) != (ln.origin, ln.dest)
            expired = b["valid"] is not None and b["valid"] < t.contract_start_day
            day = t.contract_start_day if (wrong or expired) else b["issued"] / 24
            real = true_cost(self.W, self.seed, self.split, c, ln, day)
            comp = competitor_price(self.W, self.seed, self.split, t.id, ln, t.contract_start_day)
            res["wrong_port"] += wrong
            res["expired_used"] += expired
            res["baf_missed"] += b["baf"] == "ignored"
            if wins(self.W, self.seed, self.split, t.id, ln, b["price"], comp):
                res["won"] += 1
                res["volume_won"] += ln.volume
                profit = (b["price"] - real) * ln.volume
                res["profit"] += profit
                res["won_at_loss"] += profit < 0
                res["leak"] += max(0.0, real - b["cost"]) * ln.volume
        res["late"] = at > t.deadline_h + 1e-6
        self.results[t.id] = res

    def totals(self) -> dict:
        R = list(self.results.values())
        lanes = sum(r["lanes"] for r in R)
        s = lambda k: sum(r[k] for r in R)  # noqa: E731
        rt = self.rt.stats
        people_eur = self.m["analyst_h"] * self.W["people"]["rate_eur_hour"]
        return {
            "tenders": len(R), "lanes": lanes, "lanes_bid_share": s("bid") / max(lanes, 1), "lanes_won": s("won"),
            "win_rate": s("won") / max(s("bid"), 1), "gross_profit": s("profit"), "won_at_loss": s("won_at_loss"),
            "margin_leak": s("leak"), "wrong_port_bids": s("wrong_port"), "expired_quotes_used": s("expired_used"),
            "baf_missed": s("baf_missed"), "late_tenders": s("late"), "analyst_hours": self.m["analyst_h"],
            "people_eur": people_eur, "llm_eur": self.m["llm_eur"],
            "profit_after_costs": s("profit") - people_eur - self.m["llm_eur"],
            "emails": self.m["emails"], "duplicate_emails": self.m["duplicate_emails"], "chases": self.m["chases"],
            "requotes": self.m["requotes"], "questions": self.m["questions"], "lines_read": self.m["lines_read"],
            "lines_by_model": self.m["lines_by_model"], "lines_rejected": self.m["lines_rejected"],
            "quotes_lost": self.m["quotes_lost"], "manual_maps": self.m["manual_maps"],
            "crashes": rt["crashes"], "events": rt["events"], "replayed": rt["replayed"],
            "replay_events_per_s": rt["replayed"] / rt["replay_s"] if rt["replay_s"] else 0.0,
            "deduplicated": rt["deduplicated"], "peak_open_requests": self.m["peak_open_requests"],
        }
