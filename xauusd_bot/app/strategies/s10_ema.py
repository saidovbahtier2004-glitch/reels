"""10. EMA 20/50/200 - stacked EMAs + pullback to EMA20/50."""
import numpy as np

from app.core.structure import protective_high, protective_low
from .base import Strategy, atr_or_none


class EMATrend(Strategy):
    key, name, group = "ema", "EMA 20/50/200", "trend"
    min_bars = 220

    def _analyze(self, ctx, b):
        atr = atr_or_none(b)
        e20, e50, e200 = b.ema(20), b.ema(50), b.ema(200)
        if atr is None or not np.isfinite(e200[-1]):
            return self.neutral("EMA200 not ready")
        c, l, h = float(b.close[-1]), float(b.low[-1]), float(b.high[-1])
        slope50 = (e50[-1] - e50[-6]) / atr
        if e20[-1] > e50[-1] > e200[-1] and slope50 > 0.05:
            touched = l <= e20[-1] + 0.2 * atr and c > e50[-1]
            if touched and c > e20[-1]:
                sl = protective_low(b, 3, c) or (float(e50[-1]) - 0.5 * atr)
                s = 0.55 + min(0.35, slope50 * 0.3)
                return self.signal(1, s, c, min(sl, float(e50[-1]) - 0.3 * atr), None,
                                   f"EMA20>EMA50>EMA200, pullback to EMA20 {e20[-1]:.2f}", (float(e50[-1]), float(e20[-1])))
            return self.neutral("bullish EMA stack, waiting for pullback")
        if e20[-1] < e50[-1] < e200[-1] and slope50 < -0.05:
            touched = h >= e20[-1] - 0.2 * atr and c < e50[-1]
            if touched and c < e20[-1]:
                sl = protective_high(b, 3, c) or (float(e50[-1]) + 0.5 * atr)
                s = 0.55 + min(0.35, -slope50 * 0.3)
                return self.signal(-1, s, c, max(sl, float(e50[-1]) + 0.3 * atr), None,
                                   f"EMA20<EMA50<EMA200, pullback to EMA20 {e20[-1]:.2f}", (float(e20[-1]), float(e50[-1])))
            return self.neutral("bearish EMA stack, waiting for pullback")
        return self.neutral("EMAs not stacked")
