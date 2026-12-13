"""19. Candlestick Patterns - engulfing, pin bar, morning/evening star at a meaningful location."""
from .base import Strategy, atr_or_none


class CandlestickPatterns(Strategy):
    key, name, group = "candlestick", "Candlestick Patterns", "price_action"

    def _analyze(self, ctx, b):
        atr = atr_or_none(b)
        if atr is None:
            return self.neutral("ATR unavailable")
        o, h, l, c = b.open, b.high, b.low, b.close
        rng = h[-1] - l[-1]
        if rng < 0.5 * atr:
            return self.neutral("last candle too small")
        lo20, hi20 = float(l[-20:].min()), float(h[-20:].max())
        span = max(hi20 - lo20, 1e-9)
        loc = (c[-1] - lo20) / span  # 0 = at 20-bar low, 1 = at 20-bar high
        body = abs(c[-1] - o[-1])
        up_w = h[-1] - max(o[-1], c[-1])
        lo_w = min(o[-1], c[-1]) - l[-1]
        bull = bear = None
        if c[-1] > o[-1] and c[-2] < o[-2] and c[-1] >= o[-2] and o[-1] <= c[-2] and body > abs(c[-2] - o[-2]):
            bull = ("bullish engulfing", 0.65)
        elif lo_w >= 2 * body and lo_w >= 0.6 * rng and up_w <= 0.25 * rng:
            bull = ("hammer / bullish pin bar", 0.6)
        elif (c[-3] < o[-3] and abs(c[-2] - o[-2]) < 0.3 * abs(c[-3] - o[-3]) and c[-1] > o[-1]
              and c[-1] > (o[-3] + c[-3]) / 2):
            bull = ("morning star", 0.7)
        if c[-1] < o[-1] and c[-2] > o[-2] and c[-1] <= o[-2] and o[-1] >= c[-2] and body > abs(c[-2] - o[-2]):
            bear = ("bearish engulfing", 0.65)
        elif up_w >= 2 * body and up_w >= 0.6 * rng and lo_w <= 0.25 * rng:
            bear = ("shooting star / bearish pin bar", 0.6)
        elif (c[-3] > o[-3] and abs(c[-2] - o[-2]) < 0.3 * abs(c[-3] - o[-3]) and c[-1] < o[-1]
              and c[-1] < (o[-3] + c[-3]) / 2):
            bear = ("evening star", 0.7)
        cl = float(c[-1])
        if bull and loc <= 0.4:
            return self.signal(1, bull[1] + (0.4 - loc) * 0.5, cl, float(min(l[-3:])) - 0.15 * atr, hi20,
                               f"{bull[0]} near 20-bar low (location {loc:.0%})")
        if bear and loc >= 0.6:
            return self.signal(-1, bear[1] + (loc - 0.6) * 0.5, cl, float(max(h[-3:])) + 0.15 * atr, lo20,
                               f"{bear[0]} near 20-bar high (location {loc:.0%})")
        if bull or bear:
            return self.neutral(f"{(bull or bear)[0]} but in the wrong location")
        return self.neutral("no pattern")
