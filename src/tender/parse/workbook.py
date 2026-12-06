"""Reads a shipper's tender workbook into lanes, whatever the layout.

First by headers (the synonyms below were collected from layouts 0-2). When a column cannot be found by its
header, `content_typing` looks at the values instead: a column whose cells resolve to ports is a port column, one
with 20/40/HC is equipment, and so on. Units come from the header ("TEU" halves the volume).
"""
from __future__ import annotations

import io
import re
from dataclasses import dataclass, field

from openpyxl import load_workbook

from .locations import normalise

HEADERS = {
    "ref": ["lane id", "ref", "line", "lane", "reference"],
    "origin": ["origin port", "pol", "from", "origin", "port of loading"],
    "dest": ["destination port", "pod", "to", "destination", "port of discharge"],
    "equipment": ["equipment", "container", "container size", "type"],
    "reefer": ["reefer", "temp controlled", "reefer?", "temperature"],
    "volume": ["annual volume", "est yearly feu", "teu per year", "volume", "yearly"],
}
REQUIRED = ("origin", "dest", "equipment", "volume")


def _norm(s) -> str:
    return re.sub(r"\s+", " ", re.sub(r"[^a-z0-9? ]+", " ", str(s or "").lower())).strip()


def equipment(v) -> str | None:
    s = _norm(v).replace(" ", "")
    if "20" in s:
        return "20DV"
    if "40" in s:
        return "40HC" if ("hc" in s or "high" in s or "hq" in s) else "40DV"
    return None


def reefer(v) -> bool:
    return _norm(v) in {"y", "yes", "j", "ja", "reefer", "true", "1", "rf"}


@dataclass
class ParsedLane:
    ref: str
    origin_text: str
    dest_text: str
    equipment: str | None
    reefer: bool
    volume: float | None


@dataclass
class Parsed:
    lanes: list[ParsedLane] = field(default_factory=list)
    sheet: str = ""
    header_row: int = 0
    columns: dict = field(default_factory=dict)
    by_content: list[str] = field(default_factory=list)
    unit: str = "FEU"
    issues: list[str] = field(default_factory=list)

    @property
    def ok(self) -> bool:
        return all(k in self.columns for k in REQUIRED) and bool(self.lanes)


def _header_map(row: list) -> dict[str, int]:
    out: dict[str, int] = {}
    cells = [_norm(c) for c in row]
    for field_, syns in HEADERS.items():
        for i, c in enumerate(cells):
            if not c or i in out.values():
                continue
            if any(c == s or c.startswith(s + " ") or c.startswith(s + "(") for s in syns):
                out[field_] = i
                break
    return out


def _content_types(rows: list[list], start: int, known: dict[str, int]) -> dict[str, int]:
    """Infers missing columns from their values in the first data rows."""
    sample = [r for r in rows[start:start + 25] if sum(c is not None and str(c).strip() != "" for c in r) >= 3]
    ncol = max((len(r) for r in sample), default=0)
    found: dict[str, int] = {}
    ports = []
    for j in range(ncol):
        if j in known.values():
            continue
        vals = [r[j] for r in sample if j < len(r) and r[j] not in (None, "")]
        if not vals:
            continue
        if sum(normalise(str(v)).confidence >= 0.8 for v in vals) >= 0.6 * len(vals) and not all(
                isinstance(v, (int, float)) for v in vals):
            ports.append(j)
        elif sum(equipment(v) is not None and not isinstance(v, (int, float)) for v in vals) >= 0.8 * len(vals):
            found.setdefault("equipment", j)
        elif all(_norm(v) in {"y", "n", "j", "yes", "no", "ja", "nein", "reefer", "dry", ""} for v in vals):
            found.setdefault("reefer", j)
        elif all(isinstance(v, (int, float)) for v in vals):
            found.setdefault("volume", j)
        elif "ref" not in known and len(set(map(str, vals))) == len(vals):
            found.setdefault("ref", j)
    if "origin" not in known and ports:
        found["origin"] = ports.pop(0)
    if "dest" not in known and ports:
        found["dest"] = ports.pop(0)
    return found


def parse(data: bytes, content_typing: bool = True) -> Parsed:
    wb = load_workbook(io.BytesIO(data), data_only=True)
    best = Parsed()
    for ws in wb.worksheets:
        rows = [list(r) for r in ws.iter_rows(values_only=True)]
        for hi, row in enumerate(rows[:15]):
            cols = _header_map(row)
            if len(cols) < 2 or len(cols) <= len(best.columns):
                continue
            p = Parsed(sheet=ws.title, header_row=hi + 1, columns=dict(cols))
            if content_typing and any(k not in cols for k in REQUIRED):
                extra = _content_types(rows, hi + 1, cols)
                p.columns.update(extra)
                p.by_content = sorted(extra)
            vol_header = _norm(row[p.columns["volume"]]) if "volume" in p.columns and p.columns["volume"] < len(
                row) else ""
            p.unit = "TEU" if "teu" in vol_header else "FEU"
            p.lanes = _lanes(rows[hi + 1:], p)
            best = p
    if content_typing and not best.ok:
        best = _by_content_only(wb) or best
    if not best.ok:
        best.issues.append("could not find " + ", ".join(k for k in REQUIRED if k not in best.columns))
    return best


def _by_content_only(wb) -> Parsed | None:
    """No recognisable header anywhere: find the first row from which the values look like lanes."""
    for ws in wb.worksheets:
        rows = [list(r) for r in ws.iter_rows(values_only=True)]
        for start in range(min(len(rows), 20)):
            cols = _content_types(rows, start, {})
            if not all(k in cols for k in REQUIRED):
                continue
            p = Parsed(sheet=ws.title, header_row=start, columns=cols, by_content=sorted(cols))
            head = rows[start - 1] if start > 0 else []
            unit_cell = head[cols["volume"]] if cols["volume"] < len(head) else ""
            p.unit = "TEU" if "teu" in _norm(unit_cell) else "FEU"
            p.lanes = _lanes(rows[start:], p)
            if p.lanes:
                return p
    return None


def _lanes(rows: list[list], p: Parsed) -> list[ParsedLane]:
    c = p.columns
    out = []
    for i, r in enumerate(rows):
        def get(k, r=r):
            return r[c[k]] if k in c and c[k] < len(r) else None

        if get("origin") in (None, "") or get("dest") in (None, ""):
            continue  # blank, merged region header, totals
        vol = get("volume")
        try:
            vol = float(vol) / (2 if p.unit == "TEU" else 1)
        except (TypeError, ValueError):
            vol = None
        out.append(ParsedLane(str(get("ref") or f"R{i + 1:03d}"), str(get("origin")), str(get("dest")),
                              equipment(get("equipment")), reefer(get("reefer")), vol))
    return out
