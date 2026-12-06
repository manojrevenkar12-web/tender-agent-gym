"""Turning parsed quote lines into comparable costs, and the checks that decide which ones can be trusted."""
from __future__ import annotations

from statistics import median

from ..gym.ports import TRADE_BASE, trade
from ..parse.replies import RateLine


def index(o: str, d: str, equipment: str, reefer: bool, W: dict) -> float:
    """The agent's own rate index for a lane (trade base, container and reefer factors), all-in."""
    return TRADE_BASE[trade(o, d)] * W["equipment_factor"][equipment] * (W["reefer_factor"] if reefer else 1) * 1.2


class BafBook:
    """Each carrier's bunker surcharge as a share of its base rate, learned from the quotes that state both."""

    def __init__(self, default: float):
        self.default, self.seen = default, {}

    def learn(self, carrier: str, line: RateLine) -> None:
        if line.base and line.baf:
            self.seen.setdefault(carrier, []).append(line.baf / line.base)

    def share(self, carrier: str) -> float:
        s = self.seen.get(carrier)
        return median(s) if len(s or []) >= 3 else self.default


def cost(line: RateLine, carrier: str, A: dict, baf: BafBook, validate: bool) -> tuple[float, dict]:
    """All-in cost in EUR and what was assumed to get it."""
    fx = A["usd_eur"] if (line.currency or "EUR") == "USD" else 1.0
    base = (line.base or 0.0) * fx
    if line.all_in:
        return base, {"baf": "included"}
    if line.baf is not None:
        return base + line.baf * fx, {"baf": "stated"}
    if not validate:  # "subject to BAF" read as all-in
        return base, {"baf": "ignored"}
    return base * (1 + baf.share(carrier)), {"baf": "estimated"}
