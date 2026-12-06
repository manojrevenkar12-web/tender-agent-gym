"""How the shipper awards lanes and what the forwarder really earns on them (the gym's answer key)."""
from __future__ import annotations

import math
import random
import zlib

from .carriers import true_quote
from .ports import trade
from .world import Lane, lane_factor, market_rate


def _r(*key) -> random.Random:
    return random.Random(zlib.crc32(repr(key).encode()))


def true_cost(W: dict, seed: int, split: str, carrier: dict | None, lane: Lane, day: float) -> float:
    """What moving this lane costs at the contract start with this carrier: its real all-in rate then, or the
    market plus 15% if it does not serve the lane (the forwarder buys on the spot market)."""
    shocks = W["shocks"].get(split, [])
    if carrier is not None:
        q = true_quote(W, seed, carrier, lane, day, shocks)
        if q is not None:
            return q["base_eur"] + q["baf_eur"]
    lf = lane_factor(seed, lane.origin, lane.dest, lane.equipment, W)
    base = market_rate(W, lane.origin, lane.dest, lane.equipment, lane.reefer, lf)
    gri = next((s for s in shocks if s["kind"] == "gri" and day >= s["day"]), None)
    return base * 1.2 * 1.15 * (1 + (gri["increase"] if gri else 0))


def competitor_price(W: dict, seed: int, split: str, tender_id: str, lane: Lane, day: float) -> float:
    S = W["shipper"]
    costs = [true_cost(W, seed, split, c, lane, day) for c in W["carriers"]]
    best = min(costs)
    r = _r(seed, split, tender_id, lane.ref, "comp")
    by = S["competitor_margin_by"]
    t = trade(lane.origin, lane.dest)
    extra = by["reefer"] * lane.reefer + by["small_volume"] * (lane.volume < 20) + by["busy_trades"] * (
        t in {("asia", "europe"), ("asia", "america")})
    return best * (1 + r.uniform(*S["competitor_margin"]) + extra) * math.exp(r.gauss(0, S["competitor_spread"]))


def wins(W: dict, seed: int, split: str, tender_id: str, lane: Lane, bid: float, comp: float) -> bool:
    r = _r(seed, split, tender_id, lane.ref, "award")
    return bid < comp * (1 + r.gauss(0, W["shipper"]["award_noise"]))
