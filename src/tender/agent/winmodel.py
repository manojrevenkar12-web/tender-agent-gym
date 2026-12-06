"""The chance of winning a lane at a given margin, learned from past tenders, and the margin that maximises
expected profit. Past tenders are a separate draw from the gym (their outcomes are known); nothing from the quarter
being scored is used."""
from __future__ import annotations

import math
import random

import numpy as np
from sklearn.linear_model import LogisticRegression

from ..agent.rates import index
from ..gym.award import competitor_price, true_cost, wins
from ..gym.ports import region, trade
from ..gym.world import draw_lanes

REGIONS = ("asia", "europe", "america", "mideast", "africa", "oceania")


def features(margin: float, cost_to_index: float, lane) -> list[float]:
    z = math.log(cost_to_index)
    small, reefer = float(lane.volume < 20), float(lane.reefer)
    x = [margin, margin * margin, z, z * margin, math.log1p(lane.volume), reefer, small, margin * reefer,
         margin * small, float(lane.equipment == "20DV")]
    busy = float(trade(lane.origin, lane.dest) in {("asia", "europe"), ("asia", "america")})
    x += [busy, margin * busy]
    x += [float(region(lane.origin) == g) for g in REGIONS] + [float(region(lane.dest) == g) for g in REGIONS]
    return x


class WinModel:
    def __init__(self, W: dict, seed: int):
        r = random.Random(seed * 31 + 500)
        lanes = draw_lanes(W, r, W["history_tenders"] * 20, "H")
        X, y = [], []
        self.W = W
        for i, ln in enumerate(lanes):
            day = 10 + (i % 60)
            got = [true_cost(W, seed + 500, "history", c, ln, day) for c in W["carriers"]
                   if region(ln.origin) in c["regions"] and region(ln.dest) in c["regions"] and r.random() < 0.7]
            if not got:
                continue
            m = r.uniform(-0.02, 0.25)
            comp = competitor_price(W, seed + 500, "history", "H", ln, day)
            X.append(features(m, min(got) / index(ln.origin, ln.dest, ln.equipment, ln.reefer, W), ln))
            y.append(wins(W, seed + 500, "history", f"H{i}", ln, min(got) * (1 + m), comp))
        self.model = LogisticRegression(C=1.0, max_iter=2000).fit(np.array(X), np.array(y))
        self.n = len(y)

    def p_win(self, margin: float, cost: float, lane) -> float:
        idx = index(lane.origin, lane.dest, lane.equipment, lane.reefer, self.W)
        return float(self.model.predict_proba(np.array([features(margin, cost / idx, lane)]))[0, 1])

    def best_margin(self, lane, cost: float, grid: list[float]) -> tuple[float, float]:
        """The margin on our buy rate that maximises P(win at that price) x margin."""
        ps = [(m, self.p_win(m, cost, lane)) for m in grid]
        m, p = max(ps, key=lambda mp: mp[1] * mp[0])
        return m, p
