"""15. Bollinger Bands - squeeze breakout (continuation) or band re-entry (mean reversion)."""
import numpy as np

from .base import Strategy, atr_or_none


class BollingerBands(Strategy):
    key, name, group = "bollinger", "Bollinger Bands", "volatility"

    def _analyze(self, ctx, b):
        atr = atr_or_none(b)
        lo, mid, up = b.bollinger(20, 2.0)
        if atr is None or not np.isfinite(mid[-120:]).all():
            return self.neutral("bands not ready")
        bw = (up - lo) / mid
        pct = float((bw[-120:-1] < bw[-2]).mean())  # squeeze percentile of the previous bar
        c, o = float(b.close[-1]), float(b.open[-1])
        # squeeze breakout
        if pct < 0.2:
            if c > up[-1] and c > o:
                return self.signal(1, 0.65, c, float(mid[-1]) - 0.2 * atr, None,
                                   f"Bollinger squeeze breakout up (bandwidth pct {pct:.0%})")
            if c < lo[-1] and c < o:
                return self.signal(-1, 0.65, c, float(mid[-1]) + 0.2 * atr, None,
                                   f"Bollinger squeeze breakout down (bandwidth pct {pct:.0%})")
        # mean reversion: previous close outside, now back inside
        if b.close[-2] < lo[-2] and c > lo[-1] and c > o and pct < 0.8:
            return self.signal(1, 0.55, c, float(min(b.low[-2:])) - 0.2 * atr, float(mid[-1]),
                               "close back inside lower band (mean reversion)")
        if b.close[-2] > up[-2] and c < up[-1] and c < o and pct < 0.8:
            return self.signal(-1, 0.55, c, float(max(b.high[-2:])) + 0.2 * atr, float(mid[-1]),
                               "close back inside upper band (mean reversion)")
        return self.neutral("no Bollinger setup")
