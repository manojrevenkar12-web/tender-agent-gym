"""Shippers, their tenders as real .xlsx workbooks, and the market truth behind every lane.

A tender is a shipper's list of lanes (port to port, container type, reefer or not, yearly volume) with a deadline.
The shipper writes ports the way people do: codes, names, nicknames, typos, and now and then a region that could be
two ports. The workbook layout varies by shipper; layout 3 never appears in development.
"""
from __future__ import annotations

import io
import math
import random
import zlib
from dataclasses import dataclass, field

import numpy as np
from openpyxl import Workbook
from openpyxl.styles import Font

from .ports import PORTS, TRADE_BASE, trade

DAY0 = "2027-01-04"
EQUIP_WRITTEN = {
    0: {"20DV": "20DV", "40DV": "40DV", "40HC": "40HC"},
    1: {"20DV": "20'", "40DV": "40'", "40HC": "40'HC"},
    2: {"20DV": "20ft standard", "40DV": "40ft standard", "40HC": "40ft high cube"},
    3: {"20DV": "20' DV", "40DV": "40' DV", "40HC": "40' HC"},
}


@dataclass
class Lane:
    ref: str
    origin: str
    dest: str
    equipment: str
    reefer: bool
    volume: int                     # FEU a year
    origin_written: str
    dest_written: str
    ambiguous: dict = field(default_factory=dict)   # side -> written region name, when the truth is one of two


@dataclass
class Tender:
    id: str
    shipper: str
    arrival_h: float
    deadline_h: float
    contract_start_day: int
    layout: int
    lanes: list[Lane]
    workbook: bytes = b""


def _typo(s: str, r: random.Random) -> str:
    if len(s) < 5:
        return s
    i = r.randrange(1, len(s) - 1)
    return s[:i] + s[i + 1] + s[i] + s[i + 2:]


def write_port(code: str, W: dict, r: random.Random) -> str:
    how = r.choices(list(W["write_as"]), weights=list(W["write_as"].values()))[0]
    name, _, aliases = PORTS[code]
    s = code if how == "code" else name if how == "name" else r.choice(aliases)
    return _typo(s, r) if how != "code" and r.random() < W["typo_share"] else s


def market_rate(W: dict, o: str, d: str, equipment: str, reefer: bool, lane_factor: float) -> float:
    """The going base rate (EUR, without bunker surcharge) for one container on this lane."""
    base = TRADE_BASE[trade(o, d)] * W["equipment_factor"][equipment] * lane_factor
    return base * (W["reefer_factor"] if reefer else 1.0)


def draw_lanes(W: dict, r: random.Random, n: int, prefix: str) -> list[Lane]:
    codes = list(PORTS)
    amb = W["ambiguous"]
    lanes = []
    for i in range(n):
        o, d = r.sample(codes, 2)
        eq = r.choices(list(W["equipment"]), weights=list(W["equipment"].values()))[0]
        lane = Lane(f"{prefix}{i + 1:03d}", o, d, eq, r.random() < W["reefer_share"],
                    int(r.uniform(*W["volume_feu"])), write_port(o, W, r), write_port(d, W, r))
        for side in ("origin", "dest"):
            if r.random() < W["ambiguous_share"]:
                name, options = r.choice(list(amb.items()))
                setattr(lane, side, r.choice(options))
                setattr(lane, f"{side}_written", name)
                lane.ambiguous[side] = name
        if lane.origin == lane.dest:
            continue
        lanes.append(lane)
    return lanes


def workbook(t: Tender) -> bytes:
    """Writes the tender as a shipper would: four layouts, different headers, title rows, units and sheets."""
    wb = Workbook()
    ws = wb.active
    L = t.layout
    eqw = EQUIP_WRITTEN[L]
    if L == 0:
        ws.title = "Lanes"
        ws.append(["Lane ID", "Origin Port", "Destination Port", "Equipment", "Reefer", "Annual Volume (FEU)"])
        for ln in t.lanes:
            ws.append([ln.ref, ln.origin_written, ln.dest_written, eqw[ln.equipment], "Y" if ln.reefer else "N",
                       ln.volume])
    elif L == 1:
        info = wb.active
        info.title = "Instructions"
        info.append([f"{t.shipper} ocean freight tender"])
        info.append(["Please quote all-in rates in EUR or USD, valid from the contract start."])
        ws = wb.create_sheet("Rates")
        ws.append([f"{t.shipper} — RFQ {t.id}"])
        ws.append([f"Deadline: day {int(t.deadline_h // 24)}"])
        ws.append([])
        ws.append(["Ref", "POL", "POD", "Container", "Temp. controlled", "Est. yearly FEU", "Your rate"])
        for ln in t.lanes:
            ws.append([ln.ref, ln.origin_written, ln.dest_written, eqw[ln.equipment],
                       "yes" if ln.reefer else "", ln.volume, None])
    elif L == 2:
        ws.title = "Tender"
        ws.append(["Line", "From", "To", "Container size", "Reefer?", "TEU per year"])
        by_trade: dict[str, list[Lane]] = {}
        for ln in t.lanes:
            by_trade.setdefault(" – ".join(trade(ln.origin, ln.dest)).upper(), []).append(ln)
        for name, lanes in sorted(by_trade.items()):
            ws.append([name])
            ws.merge_cells(start_row=ws.max_row, start_column=1, end_row=ws.max_row, end_column=6)
            ws.cell(ws.max_row, 1).font = Font(bold=True)
            for ln in lanes:
                ws.append([ln.ref, ln.origin_written, ln.dest_written, eqw[ln.equipment],
                           "Reefer" if ln.reefer else "Dry", ln.volume * 2])
    else:  # layout 3: a German template the parser was never shown
        ws.title = "Ausschreibung"
        for row in ([f"{t.shipper}"], ["Seefracht-Ausschreibung"], [f"Abgabefrist: Tag {int(t.deadline_h // 24)}"],
                    [], ["Bitte All-in-Raten angeben."]):
            ws.append(row)
        ws.append(["Pos.", "Abgangshafen", "Bestimmungshafen", "Containertyp", "Kühlcontainer (J/N)",
                   "Menge/Jahr (TEU)"])
        for ln in t.lanes:
            ws.append([ln.ref, ln.origin_written, ln.dest_written, eqw[ln.equipment], "J" if ln.reefer else "N",
                       ln.volume * 2])
        ws.append([])
        ws.append(["Summe", None, None, None, None, sum(ln.volume * 2 for ln in t.lanes)])
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


SHIPPERS = ["Helios Retail", "Nordwind Home", "Atlas Components", "Meridian Foods", "Kestrel Outdoor",
            "Linden Pharma Logistics", "Oriel Electronics", "Tagus Apparel", "Fjord Furniture", "Danube Auto Parts"]


def tenders(W: dict, split: str, seed: int) -> list[Tender]:
    r = random.Random(seed * 7919 + 11)
    rng = np.random.default_rng(seed)
    shocks = W["shocks"].get(split, [])
    peak = [s for s in shocks if s["kind"] == "peak"]
    new_layout = next((s["share"] for s in shocks if s["kind"] == "new_layout"), 0.0)
    out = []
    for day in range(W["days"]):
        rate = W["tenders_per_week"] / 5 * math.prod(s["factor"] for s in peak if s["start"] <= day < s["start"]
                                                     + s["days"])
        if day % 7 >= 5:
            continue
        for _ in range(rng.poisson(rate)):
            n = int(min(W["lanes"]["max"], max(W["lanes"]["min"], rng.lognormal(math.log(W["lanes"]["median"]),
                                                                                W["lanes"]["sigma"]))))
            tid = f"T{len(out) + 1:03d}"
            arrival = day * 24 + r.uniform(8, 17)
            deadline = arrival + r.randint(*W["deadline_days"]) * 24
            layout = 3 if r.random() < new_layout else r.choice(W["layouts"])
            t = Tender(tid, r.choice(SHIPPERS), arrival, deadline, int(deadline // 24) + 14, layout,
                       draw_lanes(W, r, n, "L"))
            t.workbook = workbook(t)
            out.append(t)
    return out


def lane_factor(seed: int, o: str, d: str, equipment: str, W: dict) -> float:
    """A lane's market level relative to its trade base. The same for every design and every carrier."""
    r = random.Random(zlib.crc32(repr((seed, o, d, equipment)).encode()))
    return math.exp(r.gauss(0, W["lane_noise"]))
