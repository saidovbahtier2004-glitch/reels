"""17. Trendline Breakout - line through the last two swing highs (lows) broken by a close."""
from .base import Strategy, atr_or_none


class TrendlineBreakout(Strategy):
    key, name, group = "trendline", "Trendline Breakout", "trend"
    k = 4

    def _analyze(self, ctx, b):
        atr = atr_or_none(b)
        if atr is None:
            return self.neutral("ATR unavailable")
        sh, sl = b.swings(self.k)
        n = len(b)
        c, pc = float(b.close[-1]), float(b.close[-2])
        if len(sh) >= 2:
            i1, i2 = int(sh[-2]), int(sh[-1])
            if b.high[i2] < b.high[i1] and i2 - i1 >= 5:  # descending resistance
                slope = (b.high[i2] - b.high[i1]) / (i2 - i1)
                line_now = b.high[i2] + slope * (n - 1 - i2)
                line_prev = b.high[i2] + slope * (n - 2 - i2)
                if c > line_now + 0.1 * atr and pc <= line_prev and c > b.open[-1]:
                    lo = float(b.low[i2:].min())
                    return self.signal(1, 0.6 + min(0.3, (c - line_now) / atr * 0.3), c, lo - 0.1 * atr,
                                       float(b.high[i1]), f"close broke descending trendline ({line_now:.2f})")
        if len(sl) >= 2:
            i1, i2 = int(sl[-2]), int(sl[-1])
            if b.low[i2] > b.low[i1] and i2 - i1 >= 5:  # ascending support
                slope = (b.low[i2] - b.low[i1]) / (i2 - i1)
                line_now = b.low[i2] + slope * (n - 1 - i2)
                line_prev = b.low[i2] + slope * (n - 2 - i2)
                if c < line_now - 0.1 * atr and pc >= line_prev and c < b.open[-1]:
                    hi = float(b.high[i2:].max())
                    return self.signal(-1, 0.6 + min(0.3, (line_now - c) / atr * 0.3), c, hi + 0.1 * atr,
                                       float(b.low[i1]), f"close broke ascending trendline ({line_now:.2f})")
        return self.neutral("no trendline break")
