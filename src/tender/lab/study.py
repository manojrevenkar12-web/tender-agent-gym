"""Every design on every seed of a split, the same tenders and luck for each, then paired comparisons."""
from __future__ import annotations

import sys

import numpy as np
from scipy import stats

from ..agent.winmodel import WinModel
from ..config import agent, lab, world
from ..gym.world import tenders
from .sim import Sim

METRICS = ("tenders", "lanes", "lanes_bid_share", "lanes_won", "win_rate", "gross_profit", "won_at_loss",
           "margin_leak", "wrong_port_bids", "expired_quotes_used", "baf_missed", "late_tenders", "analyst_hours",
           "people_eur", "llm_eur", "profit_after_costs", "emails", "duplicate_emails", "chases", "requotes",
           "questions", "lines_read", "lines_by_model", "lines_rejected", "quotes_lost", "manual_maps", "crashes",
           "events", "replayed", "replay_events_per_s", "deduplicated", "peak_open_requests")


def designs(L: dict) -> dict:
    out = dict(L["designs"])
    for k, v in L["ablations"].items():
        d = dict(L["designs"][L["primary"]])
        d.update(v)
        out[k] = d
    return out


def run_seed(split: str, seed: int) -> dict:
    W, A, L = world(), agent(), lab()
    ts = tenders(W, split, seed)
    wm = WinModel(W, seed)
    out = {"seed": seed, "designs": {}, "layouts": {}, "win_model_n": wm.n}
    for t in ts:
        out["layouts"][str(t.layout)] = out["layouts"].get(str(t.layout), 0) + 1
    for name, d in designs(L).items():
        o = Sim(W, A, L, split, seed, d, ts, wm).run()
        out["designs"][name] = {k: o[k] for k in METRICS}
        print(f"[{split}] seed {seed} {name:24s} bid {o['lanes_bid_share']:.2f} won {o['lanes_won']:5d} "
              f"profit €{o['gross_profit'] / 1e6:6.2f}m loss-lanes {o['won_at_loss']:4d} "
              f"leak €{o['margin_leak'] / 1e3:6.0f}k"
              f" analyst h {o['analyst_hours']:6.0f} dup {o['duplicate_emails']:4d} wrongport {o['wrong_port_bids']}",
              file=sys.stderr)
    return out


def _ci(x) -> dict:
    a = np.asarray([v for v in x if v is not None], dtype=float)
    if len(a) == 0:
        return {"mean": None, "lo": None, "hi": None, "n": 0}
    m = float(a.mean())
    if len(a) < 2:
        return {"mean": m, "lo": m, "hi": m, "n": 1}
    h = float(stats.t.ppf(0.975, len(a) - 1) * a.std(ddof=1) / np.sqrt(len(a)))
    return {"mean": m, "lo": m - h, "hi": m + h, "n": len(a)}


def _rel(a, b):
    return (a - b) / abs(b) if b else None


def aggregate(split: str, L: dict, runs: list[dict]) -> dict:
    names = list(runs[0]["designs"])
    D = {n: {m: _ci([r["designs"][n][m] for r in runs]) for m in METRICS} for n in names}
    prim, p = L["primary"], {}
    for other in ("manual", "agent_alone"):
        for m in ("gross_profit", "profit_after_costs", "analyst_hours", "lanes_won", "margin_leak"):
            p[f"{m}_vs_{other}"] = _ci([r["designs"][prim][m] - r["designs"][other][m] for r in runs])
            p[f"{m}_rel_vs_{other}"] = _ci([_rel(r["designs"][prim][m], r["designs"][other][m]) for r in runs])
    for k in L["ablations"]:
        for m in ("gross_profit", "won_at_loss", "margin_leak", "duplicate_emails", "analyst_hours",
                  "wrong_port_bids", "lanes_won", "quotes_lost", "lanes_bid_share"):
            p[f"{k}.{m}"] = _ci([r["designs"][k][m] - r["designs"][prim][m] for r in runs])
    layouts: dict[str, int] = {}
    for r in runs:
        for k, v in r["layouts"].items():
            layouts[k] = layouts.get(k, 0) + v
    return {"split": split, "seeds": [r["seed"] for r in runs], "designs": D, "paired": p, "layouts": layouts,
            "win_model_n": runs[0]["win_model_n"]}


def run_split(split: str) -> dict:
    L = lab()
    out = aggregate(split, L, [run_seed(split, s) for s in L["seeds"][split]])
    out["reading"] = reading_split(split)
    return out


def reading(split: str, seed: int, n_tenders: int = 20) -> dict:
    """How well the agent's readers do on this seed's own workbooks, ports and carrier replies, line by line."""
    from ..gym.carriers import reply
    from ..parse.locations import normalise
    from ..parse.replies import parse as parse_reply
    from ..parse.workbook import parse as parse_workbook

    W, A = world(), agent()
    ts = tenders(W, split, seed)
    wb: dict = {}
    for t in ts:
        truth = {ln.ref: ln for ln in t.lanes}
        for ct in (False, True):
            p = parse_workbook(t.workbook, content_typing=ct)
            right = sum(pl.ref in truth and (pl.equipment, pl.reefer, pl.volume) == (
                truth[pl.ref].equipment, truth[pl.ref].reefer, truth[pl.ref].volume) for pl in p.lanes) if p.ok else 0
            k = f"{t.layout}:{'content' if ct else 'headers'}"
            a = wb.setdefault(k, [0, 0])
            a[0] += right
            a[1] += len(t.lanes)
    ports = {"right": 0, "wrong": 0, "asked": 0}
    for t in ts:
        for ln in t.lanes:
            for side in ("origin", "dest"):
                m = normalise(getattr(ln, side + "_written"))
                if m.confidence < A["location_confidence"]:
                    ports["asked"] += 1
                else:
                    ports["right" if m.code == getattr(ln, side) else "wrong"] += 1
    fm: dict = {}
    for t in ts[:n_tenders]:
        for c in W["carriers"]:
            msg = reply(W, seed, split, c, t.id, t.lanes, t.arrival_h, 0)
            if msg is None:
                continue
            lines, unread = parse_reply(msg)
            by_ref = {x.ref: x for x in lines if x.ref}
            fx = W["usd_eur"] if msg["currency"] == "USD" else 1
            a = fm.setdefault(msg["format"], [0, 0, 0])
            a[1] += len(msg["truth"])
            a[2] += len(unread)
            for q in msg["truth"]:
                x = by_ref.get(q["ref"]) or next((y for y in lines if y.ref is None and (y.origin, y.dest, y.equipment)
                                                  == (q["origin"], q["dest"], q["equipment"])), None)
                if x is not None and x.base is not None and x.valid_until_day == q["valid_until_day"]:
                    got = (x.base + (x.baf or 0)) * fx if not x.all_in else x.base * fx
                    want = q["base_eur"] + (0 if q["base_only"] else q["baf_eur"])
                    a[0] += abs(got - want) < 1.5
    return {"workbooks": {k: v[0] / v[1] for k, v in wb.items() if v[1]},
            "workbook_lanes": {k: v[1] for k, v in wb.items()},
            "ports": {k: v / max(sum(ports.values()), 1) for k, v in ports.items()},
            "replies": {k: {"exact": v[0] / max(v[1], 1), "lines": v[1], "left_for_model": v[2] / max(v[1], 1)}
                        for k, v in fm.items()}}


def reading_split(split: str) -> dict:
    L = lab()
    runs = [reading(split, s) for s in L["seeds"][split]]
    out: dict = {"workbooks": {}, "ports": {}, "replies": {}}
    for k in {k for r in runs for k in r["workbooks"]}:
        out["workbooks"][k] = _ci([r["workbooks"].get(k) for r in runs])
    for k in runs[0]["ports"]:
        out["ports"][k] = _ci([r["ports"][k] for r in runs])
    for k in {k for r in runs for k in r["replies"]}:
        out["replies"][k] = {m: _ci([r["replies"][k][m] for r in runs if k in r["replies"]])
                             for m in ("exact", "lines", "left_for_model")}
    return out
