"""Carrier replies -> rate lines, from spreadsheets, CSV, tables pasted into email, and prose.

Everything that can be read with rules is; a fragment the rules cannot read (amounts written in words, an odd
sentence) is returned as `unread` for a model to try, so the cheap path carries the volume and the model only sees
what needs it.
"""
from __future__ import annotations

import csv
import io
import re
from dataclasses import dataclass
from datetime import date, datetime

from openpyxl import load_workbook

from .locations import normalise
from .workbook import equipment

D0 = date(2027, 1, 4)
MON = {m: i + 1 for i, m in enumerate(["jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct",
                                         "nov", "dec"])}
REF = re.compile(r"\b(L\d{3})\b")
AMT = r"(\d+(?:,\d{3})*(?:\.\d+)?)"
DATE = r"(\d{1,2} [A-Z][a-z]{2} \d{4}|\d{2}/\d{2}/\d{4}|\d{4}-\d{2}-\d{2})"


@dataclass
class RateLine:
    ref: str | None
    origin: str | None
    dest: str | None
    equipment: str | None
    base: float | None
    baf: float | None
    all_in: bool
    currency: str | None
    valid_until_day: int | None
    no_service: bool = False
    source: str = "rules"


def to_day(s) -> int | None:
    if s is None:
        return None
    if isinstance(s, (datetime, date)):
        d = s.date() if isinstance(s, datetime) else s
        return (d - D0).days
    s = str(s).strip()
    try:
        if "-" in s:
            d = date.fromisoformat(s)
        elif "/" in s:
            dd, mm, yy = s.split("/")
            d = date(int(yy), int(mm), int(dd))
        else:
            dd, mon, yy = s.split()
            d = date(int(yy), MON[mon[:3].lower()], int(dd))
    except (ValueError, KeyError):
        return None
    return (d - D0).days


def amount(s) -> float | None:
    if s is None:
        return None
    if isinstance(s, (int, float)):
        return float(s)
    m = re.search(AMT, str(s))
    return float(m.group(1).replace(",", "")) if m else None


def _row_line(ref, pol, pod, eq, base, baf, cur, valid) -> RateLine:
    no_service = "no service" in str(base or "").lower()
    baf_s = str(baf or "").lower()
    return RateLine(str(ref) if ref else None, normalise(pol).code if pol else None,
                    normalise(pod).code if pod else None, equipment(eq), None if no_service else amount(base),
                    None if ("subject" in baf_s or baf in (None, "")) else amount(baf), False,
                    (str(cur).upper() if cur else None), to_day(valid), no_service)


def parse_xlsx(data: bytes) -> list[RateLine]:
    ws = load_workbook(io.BytesIO(data), data_only=True).active
    rows = list(ws.iter_rows(values_only=True))
    return [_row_line(*r[:8]) for r in rows[1:] if r and r[0]]


def parse_csv(data: bytes) -> list[RateLine]:
    rows = list(csv.reader(io.StringIO(data.decode())))
    return [_row_line(*r[:8]) for r in rows[1:] if r and r[0]]


def parse_table(text: str) -> list[RateLine]:
    out = []
    for line in text.splitlines():
        parts = [p.strip() for p in line.split("|")]
        if len(parts) < 4 or not REF.fullmatch(parts[0]):
            continue
        if parts[3].lower() == "no service":
            out.append(RateLine(parts[0], parts[1], parts[2], None, None, None, False, None, None, True))
            continue
        cur = parts[4].split()[0]
        baf = None if "subject" in parts[5].lower() else amount(parts[5])
        out.append(RateLine(parts[0], normalise(parts[1]).code, normalise(parts[2]).code, equipment(parts[3]),
                            amount(parts[4].split(maxsplit=1)[1]), baf, False, cur,
                            to_day(parts[6].replace("valid", "").strip())))
    return out


PATTERNS = [
    (re.compile(rf"For (?P<who>.+?) we can offer (?P<cur>USD|EUR) {AMT} all in, valid until {DATE}"), "all_in"),
    (re.compile(rf"(?P<who>[^.:]+?): (?P<cur>USD|EUR) {AMT} plus BAF (?:USD|EUR) {AMT}, validity {DATE}"), "split"),
    (re.compile(rf"(?P<who>[^.:]+?): we can do (?P<cur>USD|EUR) {AMT} ocean freight, subject to BAF, valid till "
                rf"{DATE}"), "base"),
]
NO_SERVICE = re.compile(r"no service for (L\d{3})")


def _who(s: str) -> tuple[str | None, str | None, str | None, str | None]:
    s = s.strip()
    if REF.fullmatch(s):
        return s, None, None, None
    m = re.match(r"(.+?) to (.+?) (\d{2}.*)$", s)
    if not m:
        return None, None, None, None
    return None, normalise(m.group(1)).code, normalise(m.group(2)).code, equipment(m.group(3))


def parse_free_text(text: str) -> tuple[list[RateLine], list[str]]:
    """Returns the lines the rules could read, and the sentences they could not."""
    body = text.split("\n\n")[1] if "\n\n" in text else text
    sentences = [s.strip() for s in re.split(r"(?<=[0-9)]\.)\s+", body) if s.strip()]
    out, unread = [], []
    for sent in sentences:
        sent_clean = sent.removeprefix("thanks for the request. ").strip()
        if not re.search(r"\d", sent_clean) or sent_clean.lower().startswith("hi"):
            continue
        ns = NO_SERVICE.search(sent_clean)
        if ns:
            out.append(RateLine(ns.group(1), None, None, None, None, None, False, None, None, True))
            continue
        for rx, kind in PATTERNS:
            m = rx.search(sent_clean)
            if not m:
                continue
            ref, o, d, eq = _who(m.group("who"))
            g = m.groups()
            if kind == "all_in":
                out.append(RateLine(ref, o, d, eq, amount(g[2]), None, True, g[1], to_day(g[3])))
            elif kind == "split":
                out.append(RateLine(ref, o, d, eq, amount(g[2]), amount(g[3]), False, g[1], to_day(g[4])))
            else:
                out.append(RateLine(ref, o, d, eq, amount(g[2]), None, False, g[1], to_day(g[3])))
            break
        else:
            unread.append(sent_clean)
    return out, unread


def parse(message: dict) -> tuple[list[RateLine], list[str]]:
    fmt = message["format"]
    if fmt == "xlsx":
        return parse_xlsx(message["attachment"]), []
    if fmt == "csv":
        return parse_csv(message["attachment"]), []
    if fmt == "table":
        return parse_table(message["text"]), []
    return parse_free_text(message["text"])
