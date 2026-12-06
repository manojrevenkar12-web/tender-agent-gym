"""Port names as people write them -> UN/LOCODE, with a confidence the agent can act on."""
from __future__ import annotations

import difflib
import re
import unicodedata
from dataclasses import dataclass
from functools import lru_cache

from ..gym.ports import PORTS


def _key(s: str) -> str:
    s = unicodedata.normalize("NFKD", s).encode("ascii", "ignore").decode()
    return re.sub(r"[^a-z0-9]+", " ", s.lower()).strip()


@lru_cache(maxsize=1)
def _index() -> dict[str, str]:
    idx: dict[str, str] = {}
    for code, (name, _, aliases) in PORTS.items():
        for s in (code, name, *aliases):
            if _key(s):
                idx.setdefault(_key(s), code)
    return idx


@dataclass(frozen=True)
class Match:
    code: str | None
    confidence: float
    candidates: tuple[str, ...]


def normalise(text: str | None) -> Match:
    """Exact code, name or alias first; then the closest known spelling. Two close candidates or a weak best
    match return low confidence so the agent asks the shipper instead of guessing."""
    if not text or not str(text).strip():
        return Match(None, 0.0, ())
    raw = str(text).strip()
    if raw.upper() in PORTS:
        return Match(raw.upper(), 1.0, (raw.upper(),))
    k = _key(raw)
    idx = _index()
    if k in idx:
        return Match(idx[k], 0.98, (idx[k],))
    scored = sorted(((difflib.SequenceMatcher(None, k, s).ratio(), c) for s, c in idx.items()), reverse=True)
    best: dict[str, float] = {}
    for sc, c in scored:
        if c not in best:
            best[c] = sc
        if len(best) == 3:
            break
    ranked = sorted(best.items(), key=lambda kv: -kv[1])
    (c1, s1), (_, s2) = ranked[0], ranked[1]
    conf = s1 - max(0.0, 0.25 - (s1 - s2))  # penalise a close runner-up
    return Match(c1, round(max(conf, 0.0), 3), tuple(c for c, _ in ranked))
