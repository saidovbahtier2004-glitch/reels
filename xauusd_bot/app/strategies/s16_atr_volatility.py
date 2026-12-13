"""16. ATR Volatility - volatility regime + displacement candle direction.

Returns NEUTRAL in dead (too quiet) or chaotic (too wild) regimes, which also lowers the
consensus breadth. In a healthy regime the direction is the one of a fresh displacement.
"""
import numpy as np

from .base import Strategy


class ATRVolatility(Strategy):
    key, name, group = "atr_volatility", "ATR Volatility", "volatility"
    min_bars = 150

    def _analyze(self, ctx, b):
        a = b.atr(14)
        if not np.isfinite(a[-100:]).all():
            return self.neutral("ATR not ready")
        cur = float(a[-1])
        pct = float((a[-100:-1] < cur).mean())
        if pct < 0.15:
            return self.neutral(f"volatility too low (ATR pct {pct:.0%})")
        if pct > 0.97:
            return self.neutral(f"volatility extreme (ATR pct {pct:.0%}) - unsafe")
        c, o, h, l = float(b.close[-1]), float(b.open[-1]), float(b.high[-1]), float(b.low[-1])
        rng = h - l
        if rng >= 1.3 * cur:
            pos = (c - l) / rng if rng else 0.5
            if c > o and pos > 0.7:
                return self.signal(1, 0.5 + min(0.35, (rng / cur - 1.3) * 0.3), c, l - 0.1 * cur, None,
                                   f"bullish displacement {rng:.2f} = {rng / cur:.1f}x ATR, close near high")
            if c < o and pos < 0.3:
                return self.signal(-1, 0.5 + min(0.35, (rng / cur - 1.3) * 0.3), c, h + 0.1 * cur, None,
                                   f"bearish displacement {rng:.2f} = {rng / cur:.1f}x ATR, close near low")
        return self.neutral(f"normal volatility (ATR {cur:.2f}, pct {pct:.0%}), no displacement")
