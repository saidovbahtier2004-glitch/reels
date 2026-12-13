"""Market structure analysis (swings, BOS / CHoCH, liquidity levels).

Everything is computed causally on the ROOT series once and then filtered by the view
end index, so a view never sees an event that happened after its last closed bar.
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from .bars import Bars

BOS, CHOCH = 0, 1


@dataclass
class StructureEvents:
    idx: np.ndarray        # bar index where the break was confirmed (close beyond level)
    direction: np.ndarray  # +1 bullish break, -1 bearish break
    kind: np.ndarray       # BOS / CHOCH
    level: np.ndarray      # broken swing level
    pivot: np.ndarray      # index of the broken swing
    origin: np.ndarray     # index of the opposite swing that started the impulse


def _compute_events(r: Bars, k: int) -> StructureEvents:
    sh, sl = r.swings(k) if r._root is None else r.root.swings(k)
    close = r.close
    n = len(close)
    # pivots become known at pivot+k
    known_h = {int(i) + k: int(i) for i in sh}
    known_l = {int(i) + k: int(i) for i in sl}
    last_h = last_l = -1
    h_broken = l_broken = True
    trend = 0
    ev = []
    for j in range(n):
        if j in known_h:
            last_h = known_h[j]
            h_broken = False
        if j in known_l:
            last_l = known_l[j]
            l_broken = False
        c = close[j]
        if last_h >= 0 and not h_broken and c > r.high[last_h]:
            ev.append((j, 1, CHOCH if trend == -1 else BOS, r.high[last_h], last_h, last_l))
            trend = 1
            h_broken = True
        elif last_l >= 0 and not l_broken and c < r.low[last_l]:
            ev.append((j, -1, CHOCH if trend == 1 else BOS, r.low[last_l], last_l, last_h))
            trend = -1
            l_broken = True
    if not ev:
        e = np.array([], dtype=np.int64)
        return StructureEvents(e, e, e, np.array([]), e, e)
    a = np.array(ev, dtype=float)
    return StructureEvents(a[:, 0].astype(np.int64), a[:, 1].astype(np.int64), a[:, 2].astype(np.int64),
                           a[:, 3], a[:, 4].astype(np.int64), a[:, 5].astype(np.int64))


def structure_events(b: Bars, k: int = 3) -> StructureEvents:
    r = b.root
    key = ("struct", k)
    if key not in r._cache:
        r._cache[key] = _compute_events(r, k)
    e: StructureEvents = r._cache[key]
    m = int(np.searchsorted(e.idx, len(b) - 1, side="right"))
    return StructureEvents(e.idx[:m], e.direction[:m], e.kind[:m], e.level[:m], e.pivot[:m], e.origin[:m])


def trend(b: Bars, k: int = 3) -> int:
    e = structure_events(b, k)
    return int(e.direction[-1]) if len(e.idx) else 0


def last_swing_levels(b: Bars, k: int = 3, count: int = 3):
    """Return (highs, lows) as lists of (index, price), most recent last."""
    sh, sl = b.swings(k)
    hs = [(int(i), float(b.high[i])) for i in sh[-count:]]
    ls = [(int(i), float(b.low[i])) for i in sl[-count:]]
    return hs, ls


def protective_low(b: Bars, k: int, below: float, lookback: int = 60) -> float | None:
    """Most recent confirmed swing low under `below` within lookback bars."""
    sh, sl = b.swings(k)
    n = len(b)
    for i in sl[::-1]:
        if i < n - lookback:
            break
        if b.low[i] < below:
            return float(b.low[i])
    return None


def protective_high(b: Bars, k: int, above: float, lookback: int = 60) -> float | None:
    sh, sl = b.swings(k)
    n = len(b)
    for i in sh[::-1]:
        if i < n - lookback:
            break
        if b.high[i] > above:
            return float(b.high[i])
    return None
