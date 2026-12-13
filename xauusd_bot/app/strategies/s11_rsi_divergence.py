"""11. RSI Divergence - regular (reversal) and hidden (continuation) divergence on confirmed swings."""
import numpy as np

from .base import Strategy, atr_or_none


class RSIDivergence(Strategy):
    key, name, group = "rsi_divergence", "RSI Divergence", "momentum"
    k = 3
    fresh = 8

    def _analyze(self, ctx, b):
        atr = atr_or_none(b)
        r = b.rsi(14)
        if atr is None or not np.isfinite(r[-1]):
            return self.neutral("RSI not ready")
        sh, sl = b.swings(self.k)
        n = len(b)
        c = float(b.close[-1])
        if len(sl) >= 2 and n - 1 - sl[-1] <= self.fresh and 5 <= sl[-1] - sl[-2] <= 60:
            i1, i2 = sl[-2], sl[-1]
            if b.low[i2] < b.low[i1] and r[i2] > r[i1] + 2 and r[i2] < 40:
                return self.signal(1, 0.6 + min(0.3, (r[i2] - r[i1]) / 30), c, float(b.low[i2]) - 0.2 * atr,
                                   float(b.high[i1:].max()),
                                   f"bullish regular divergence: price LL {b.low[i2]:.2f}<{b.low[i1]:.2f}, RSI HL {r[i2]:.0f}>{r[i1]:.0f}")
            if b.low[i2] > b.low[i1] and r[i2] < r[i1] - 2 and r[i2] < 50:
                return self.signal(1, 0.5, c, float(b.low[i2]) - 0.2 * atr, None,
                                   f"bullish hidden divergence: price HL, RSI LL ({r[i2]:.0f}<{r[i1]:.0f})")
        if len(sh) >= 2 and n - 1 - sh[-1] <= self.fresh and 5 <= sh[-1] - sh[-2] <= 60:
            i1, i2 = sh[-2], sh[-1]
            if b.high[i2] > b.high[i1] and r[i2] < r[i1] - 2 and r[i2] > 60:
                return self.signal(-1, 0.6 + min(0.3, (r[i1] - r[i2]) / 30), c, float(b.high[i2]) + 0.2 * atr,
                                   float(b.low[i1:].min()),
                                   f"bearish regular divergence: price HH {b.high[i2]:.2f}>{b.high[i1]:.2f}, RSI LH {r[i2]:.0f}<{r[i1]:.0f}")
            if b.high[i2] < b.high[i1] and r[i2] > r[i1] + 2 and r[i2] > 50:
                return self.signal(-1, 0.5, c, float(b.high[i2]) + 0.2 * atr, None,
                                   f"bearish hidden divergence: price LH, RSI HH ({r[i2]:.0f}>{r[i1]:.0f})")
        return self.neutral("no fresh RSI divergence")
