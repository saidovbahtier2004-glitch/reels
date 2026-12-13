"""4. Fair Value Gap - retrace into an unfilled 3-candle imbalance in trend direction."""
from app.core.structure import trend
from .base import Strategy, atr_or_none


class FairValueGap(Strategy):
    key, name, group = "fvg", "Fair Value Gap", "zones"
    lookback = 40

    def _analyze(self, ctx, b):
        atr = atr_or_none(b)
        if atr is None:
            return self.neutral("ATR unavailable")
        tr = trend(b, 3)
        n = len(b)
        h, l, c = b.high, b.low, float(b.close[-1])
        for i in range(n - 2, max(2, n - self.lookback), -1):
            if tr >= 0 and l[i] > h[i - 2] and (l[i] - h[i - 2]) >= 0.25 * atr:
                top, bot = float(l[i]), float(h[i - 2])
                later = l[i + 1:n - 1]
                if len(later) and later.min() <= bot:
                    continue  # already filled
                if l[-1] <= top and c > bot and tr == 1:
                    return self.signal(1, 0.55 + min(0.35, (top - bot) / atr * 0.2), c, bot - 0.3 * atr,
                                       float(h[i - 2:n].max()), f"price in unfilled bullish FVG {bot:.2f}-{top:.2f}",
                                       (bot, top))
            if tr <= 0 and h[i] < l[i - 2] and (l[i - 2] - h[i]) >= 0.25 * atr:
                top, bot = float(l[i - 2]), float(h[i])
                later = h[i + 1:n - 1]
                if len(later) and later.max() >= top:
                    continue
                if h[-1] >= bot and c < top and tr == -1:
                    return self.signal(-1, 0.55 + min(0.35, (top - bot) / atr * 0.2), c, top + 0.3 * atr,
                                       float(l[i - 2:n].min()), f"price in unfilled bearish FVG {bot:.2f}-{top:.2f}",
                                       (bot, top))
        return self.neutral("no unfilled FVG being retested")
