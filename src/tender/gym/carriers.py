"""Carriers and agents answering rate requests, each in its own way.

Every carrier has a true price for every lane it serves. What reaches the forwarder is a message: a spreadsheet, a
CSV, a table pasted into an email, or prose. Some quote the base rate "subject to BAF" without the surcharge, some
quote validity too short for the contract, some quote in USD, some never answer until chased. The truth of every
quoted line travels with the message so the gym can score what the agent made of it.
"""
from __future__ import annotations

import csv
import io
import math
import random
import zlib
from datetime import date, timedelta

from openpyxl import Workbook

from .ports import PORTS, region
from .world import EQUIP_WRITTEN, Lane, lane_factor, market_rate

D0 = date(2027, 1, 4)
WORDS = {1: "one", 2: "two", 3: "three", 4: "four", 5: "five", 6: "six", 7: "seven", 8: "eight", 9: "nine"}


def _rng(*key) -> random.Random:
    return random.Random(zlib.crc32(repr(key).encode()))


def day_to_date(day: float) -> date:
    return D0 + timedelta(days=int(day))


def fmt_date(d: date, style: int) -> str:
    return [d.strftime("%d %b %Y"), d.strftime("%d/%m/%Y"), d.isoformat()][style]


def serves(c: dict, ln: Lane) -> bool:
    return region(ln.origin) in c["regions"] and region(ln.dest) in c["regions"]


def true_quote(W: dict, seed: int, c: dict, ln: Lane, issued_day: float, split_shocks: list[dict]) -> dict | None:
    """The carrier's real offer for one lane, in EUR, or None if it does not serve it."""
    r = _rng(seed, c["id"], ln.origin, ln.dest, ln.equipment, ln.reefer)
    if not serves(c, ln) or r.random() < W["no_service"]:
        return None
    base = market_rate(W, ln.origin, ln.dest, ln.equipment, ln.reefer,
                       lane_factor(seed, ln.origin, ln.dest, ln.equipment, W)) * c["factor"] * math.exp(
        r.gauss(0, W["carrier_noise"]))
    baf_share = r.uniform(*W["baf_share"])
    gri = next((s for s in split_shocks if s["kind"] == "gri"), None)
    if gri and issued_day >= gri["day"]:
        base *= 1 + gri["increase"]
    r2 = _rng(seed, c["id"], ln.ref, issued_day // 7)
    short = r2.random() < c["short_validity"]
    valid = issued_day + (r2.uniform(14, 21) if short else r2.uniform(*W["validity_days"]))
    if gri and issued_day < gri["day"]:
        valid = min(valid, gri["day"])
    return {"ref": ln.ref, "origin": ln.origin, "dest": ln.dest, "equipment": ln.equipment, "reefer": ln.reefer,
            "base_eur": base, "baf_eur": base * baf_share, "valid_until_day": int(valid),
            "base_only": r2.random() < c["base_only"]}


def formats_for(c: dict, split_shocks: list[dict]) -> dict:
    for s in split_shocks:
        if s["kind"] == "format_change" and s["carrier"] == c["id"]:
            return s["formats"]
    return c["formats"]


def _amount(v: float) -> str:
    return f"{v:,.0f}"


def render(c: dict, quotes: list[dict], declined: list[Lane], fmt: str, cur: str, fx: float, r: random.Random) -> \
        tuple[str, bytes | None]:
    """Turns quote lines into the message the carrier sends. Returns (email text, attachment bytes or None)."""
    style = r.randint(0, 2)
    conv = (lambda e: e / fx) if cur == "USD" else (lambda e: e)  # noqa: E731
    rows = []
    for q in quotes:
        eq = EQUIP_WRITTEN[r.randint(0, 2)][q["equipment"]] + (" RF" if q["reefer"] else "")
        rows.append((q["ref"], q["origin"], q["dest"], eq, conv(q["base_eur"]),
                     None if q["base_only"] else conv(q["baf_eur"]),
                     fmt_date(day_to_date(q["valid_until_day"]), style)))
    greeting = f"Dear partner,\n\nplease find our rates below.\n\nBest regards\n{c['name']} pricing\n"
    if fmt == "xlsx":
        wb = Workbook()
        ws = wb.active
        ws.append(["Ref", "POL", "POD", "Type", "Ocean freight", "BAF", "Currency", "Valid until"])
        for ref, o, d, eq, base, baf, valid in rows:
            ws.append([ref, o, d, eq, round(base, 2), "subject to" if baf is None else round(baf, 2), cur, valid])
        for ln in declined:
            ws.append([ln.ref, ln.origin, ln.dest, None, "no service", None, None, None])
        buf = io.BytesIO()
        wb.save(buf)
        return greeting, buf.getvalue()
    if fmt == "csv":
        out = io.StringIO()
        w = csv.writer(out)
        w.writerow(["ref", "pol", "pod", "equipment", "rate", "baf", "currency", "valid_to"])
        for ref, o, d, eq, base, baf, valid in rows:
            w.writerow([ref, o, d, eq, f"{base:.2f}", "" if baf is None else f"{baf:.2f}", cur, valid])
        for ln in declined:
            w.writerow([ln.ref, ln.origin, ln.dest, "", "NO SERVICE", "", "", ""])
        return greeting, out.getvalue().encode()
    if fmt == "table":
        lines = [f"{ref} | {o} | {d} | {eq} | {cur} {_amount(base)} | "
                 f"{'subject to BAF' if baf is None else 'BAF ' + cur + ' ' + _amount(baf)} | valid {valid}"
                 for ref, o, d, eq, base, baf, valid in rows]
        lines += [f"{ln.ref} | {ln.origin} | {ln.dest} | no service" for ln in declined]
        return greeting.replace("below.", "below.\n\n" + "\n".join(lines)), None
    # free text
    sent = []
    for ref, o, d, eq, base, baf, valid in rows:
        on, dn = PORTS[o][0], PORTS[d][0]
        who = ref if r.random() < 0.5 else f"{on} to {dn} {eq}"
        k = r.random()
        if k < 0.08:   # amounts in words: the regex reader cannot read these
            thousands = int(base // 1000)
            words = f"{WORDS.get(thousands, str(thousands))} thousand {int(base % 1000)}"
            tail = " subject to BAF" if baf is None else f" plus BAF {cur} {_amount(baf)}"
            sent.append(f"{who}: {words} {cur} ocean freight{tail}, valid until {valid}.")
        elif baf is None:
            sent.append(f"{who}: we can do {cur} {_amount(base)} ocean freight, subject to BAF, valid till {valid}.")
        elif k < 0.5:
            sent.append(f"For {who} we can offer {cur} {_amount(base + baf)} all in, valid until {valid}.")
        else:
            sent.append(f"{who}: {cur} {_amount(base)} plus BAF {cur} {_amount(baf)}, validity {valid}.")
    for ln in declined:
        sent.append(f"Sorry, no service for {ln.ref} ({PORTS[ln.origin][0]} - {PORTS[ln.dest][0]}).")
    body = "Hi,\n\nthanks for the request. " + " ".join(sent) + f"\n\nKind regards\n{c['name']}"
    return body, None


def reply(W: dict, seed: int, split: str, c: dict, tender_id: str, lanes: list[Lane], sent_h: float,
          attempt: int) -> dict | None:
    """The carrier's answer to one request (attempt 0) or chase (attempt >= 1), or None if it stays silent."""
    shocks = W["shocks"].get(split, [])
    r = _rng(seed, split, c["id"], tender_id, attempt)
    p = c["reply_p"] if attempt == 0 else W["chase_lift"]
    if r.random() > p:
        return None
    delay = max(1.0, r.lognormvariate(math.log(c["latency_h"]), 0.6))
    at = sent_h + delay
    issued_day = at / 24
    quotes, declined = [], []
    for ln in lanes:
        q = true_quote(W, seed, c, ln, issued_day, shocks)
        if q is None:
            if serves(c, ln):
                declined.append(ln)
            continue
        quotes.append(q)
    fmt = r.choices(list(formats_for(c, shocks)), weights=list(formats_for(c, shocks).values()))[0]
    text, attachment = render(c, quotes, declined, fmt, c["currency"], W["usd_eur"], r)
    return {"carrier": c["id"], "tender": tender_id, "at_h": at, "format": fmt, "text": text,
            "attachment": attachment, "currency": c["currency"], "truth": quotes,
            "declined": [ln.ref for ln in declined]}
