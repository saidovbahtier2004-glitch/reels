"""14. VWAP - session VWAP reclaim / rejection with VWAP slope."""
import numpy as np

from app.core.structure import protective_high, protective_low
from .base import Strategy, atr_or_none


class VWAPStrategy(Strategy):
    key, name, group = "vwap", "VWAP", "volatility"

    def _analyze(self, ctx, b):
        atr = atr_or_none(b)
        v = b.vwap()
        if atr is None or len(v) < 10 or not np.isfinite(v[-1]):
            return self.neutral("VWAP unavailable")
        day = b.time // 86400
        bars_today = int((day == day[-1]).sum())
        if bars_today < 8:
            return self.neutral("session VWAP too young")
        c, l, h = float(b.close[-1]), float(b.low[-1]), float(b.high[-1])
        slope = (v[-1] - v[-5]) / atr
        if c > v[-1] and l <= v[-1] + 0.15 * atr and slope > 0.02:
            sl = protective_low(b, 3, c) or float(v[-1]) - atr
            return self.signal(1, 0.55 + min(0.3, slope), c, min(sl, float(v[-1]) - 0.3 * atr), None,
                               f"bullish VWAP hold/reclaim at {v[-1]:.2f}, VWAP rising", (float(v[-1]), c))
        if c < v[-1] and h >= v[-1] - 0.15 * atr and slope < -0.02:
            sl = protective_high(b, 3, c) or float(v[-1]) + atr
            return self.signal(-1, 0.55 + min(0.3, -slope), c, max(sl, float(v[-1]) + 0.3 * atr), None,
                               f"bearish VWAP rejection at {v[-1]:.2f}, VWAP falling", (c, float(v[-1])))
        return self.neutral(f"no VWAP setup (price {'above' if c > v[-1] else 'below'} {v[-1]:.2f})")
