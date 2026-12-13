"""MarketContext - everything a strategy is allowed to see at one decision moment."""
from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np

from .bars import Bars


@dataclass
class MarketContext:
    symbol: str
    now: int                       # unix seconds UTC of the decision moment
    bars: dict[str, Bars]          # CLOSED candles only, per timeframe
    bid: float
    ask: float
    primary_tf: str = "M15"
    meta: dict = field(default_factory=dict)

    @property
    def primary(self) -> Bars:
        return self.bars[self.primary_tf]

    def tf(self, name: str) -> Bars | None:
        return self.bars.get(name)

    @property
    def spread(self) -> float:
        return self.ask - self.bid

    @property
    def price(self) -> float:
        return (self.bid + self.ask) / 2.0

    def atr(self, tf: str | None = None, n: int = 14) -> float:
        b = self.bars.get(tf or self.primary_tf)
        if b is None or len(b) < n + 1:
            return float("nan")
        return b.last_atr(n)


def build_context(symbol: str, now: int, roots: dict[str, Bars], bid: float, ask: float,
                  primary_tf: str, meta: dict | None = None) -> MarketContext:
    """Create views with only the bars that are closed at `now` (no look-ahead)."""
    views = {}
    for tf, r in roots.items():
        n = r.closed_count(now)
        if n > 0:
            views[tf] = r.prefix(n)
    return MarketContext(symbol, now, views, bid, ask, primary_tf, meta or {})


def is_finite(*xs: float) -> bool:
    return all(x is not None and np.isfinite(x) for x in xs)
