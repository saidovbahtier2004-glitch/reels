"""12. MACD - signal-line cross, weighted by zero-line position and histogram momentum."""
import numpy as np

from app.core.structure import protective_high, protective_low
from .base import Strategy, atr_or_none


class MACDStrategy(Strategy):
    key, name, group = "macd", "MACD", "momentum"

    def _analyze(self, ctx, b):
        atr = atr_or_none(b)
        line, sig, hist = b.macd()
        if atr is None or not np.isfinite(hist[-3:]).all():
            return self.neutral("MACD not ready")
        c = float(b.close[-1])
        crossed_up = hist[-1] > 0 and (hist[-2] <= 0 or hist[-3] <= 0)
        crossed_dn = hist[-1] < 0 and (hist[-2] >= 0 or hist[-3] >= 0)
        if crossed_up and hist[-1] > hist[-2]:
            s = 0.55 + (0.2 if line[-1] < 0 else 0.05) + min(0.15, hist[-1] / atr)
            sl = protective_low(b, 3, c) or c - 1.5 * atr
            return self.signal(1, s, c, sl, None,
                               f"MACD bullish cross ({'below' if line[-1] < 0 else 'above'} zero), hist {hist[-1]:.2f}")
        if crossed_dn and hist[-1] < hist[-2]:
            s = 0.55 + (0.2 if line[-1] > 0 else 0.05) + min(0.15, -hist[-1] / atr)
            sl = protective_high(b, 3, c) or c + 1.5 * atr
            return self.signal(-1, s, c, sl, None,
                               f"MACD bearish cross ({'above' if line[-1] > 0 else 'below'} zero), hist {hist[-1]:.2f}")
        return self.neutral("no fresh MACD cross")
