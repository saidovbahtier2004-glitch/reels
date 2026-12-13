"""Base class for all strategies.

Rules every strategy must follow:
* Only read the MarketContext (closed candles). Never fetch data itself.
* If there is not enough data, return an INVALID result - never guess.
* Return direction, strength (0..1), entry/zone, SL, TP and a human readable reason.
"""
from __future__ import annotations

import logging
from abc import ABC, abstractmethod

import numpy as np

from app.core.bars import Bars
from app.core.context import MarketContext
from app.core.models import Direction, StrategyResult

log = logging.getLogger(__name__)


class Strategy(ABC):
    key: str = ""
    name: str = ""
    group: str = ""
    min_bars: int = 120
    timeframe: str | None = None     # None -> context primary timeframe

    def analyze(self, ctx: MarketContext) -> StrategyResult:
        tf = self.timeframe or ctx.primary_tf
        b = ctx.tf(tf)
        if b is None or len(b) < self.min_bars:
            return StrategyResult.invalid(self.name, self.group, f"insufficient data on {tf}")
        try:
            r = self._analyze(ctx, b)
        except Exception as e:  # a broken strategy must never produce a fake vote
            log.exception("strategy %s failed", self.key)
            return StrategyResult.invalid(self.name, self.group, f"error: {e}")
        r.timeframe = tf
        if r.valid and r.direction != Direction.NEUTRAL:
            if not np.isfinite(r.strength):
                return StrategyResult.invalid(self.name, self.group, "non-finite strength")
            r.strength = float(min(1.0, max(0.0, r.strength)))
        return r

    @abstractmethod
    def _analyze(self, ctx: MarketContext, b: Bars) -> StrategyResult: ...

    # -------------------------------------------------------------- helpers
    def neutral(self, reason: str) -> StrategyResult:
        return StrategyResult(self.name, self.group, Direction.NEUTRAL, 0.0, reason=reason)

    def signal(self, d: int, strength: float, entry: float, sl: float | None, tp: float | None,
               reason: str, zone: tuple[float, float] | None = None) -> StrategyResult:
        d = Direction(d)
        # sanity: SL / TP must be on the correct side, otherwise drop them
        if sl is not None and ((d == 1 and sl >= entry) or (d == -1 and sl <= entry)):
            sl = None
        if tp is not None and ((d == 1 and tp <= entry) or (d == -1 and tp >= entry)):
            tp = None
        if zone is not None:
            zone = (float(min(zone)), float(max(zone)))
        return StrategyResult(self.name, self.group, d, float(strength), float(entry), zone,
                              None if sl is None else float(sl), None if tp is None else float(tp), reason)


def atr_or_none(b: Bars, n: int = 14) -> float | None:
    a = b.last_atr(n)
    return a if np.isfinite(a) and a > 0 else None
