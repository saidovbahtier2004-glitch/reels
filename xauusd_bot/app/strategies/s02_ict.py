"""2. ICT Concepts - Asian range liquidity raid inside London / New York kill zone + displacement."""
import numpy as np

from .base import Strategy, atr_or_none

KILLZONES_UTC = ((7, 10), (12, 15))   # London open, New York open (UTC hours)


class ICTConcepts(Strategy):
    key, name, group = "ict", "ICT Concepts", "structure"

    def _analyze(self, ctx, b):
        atr = atr_or_none(b)
        if atr is None:
            return self.neutral("ATR unavailable")
        t_last_close = b.close_time(-1)
        hour = (t_last_close // 3600) % 24
        if not any(a <= hour < z for a, z in KILLZONES_UTC):
            return self.neutral(f"outside kill zones (UTC hour {hour})")
        day0 = (t_last_close // 86400) * 86400
        asia = (b.time >= day0) & (b.time < day0 + 6 * 3600)
        if asia.sum() < 6:
            return self.neutral("Asian session range unavailable")
        a_hi, a_lo = float(b.high[asia].max()), float(b.low[asia].min())
        after = np.nonzero(b.time >= day0 + 6 * 3600)[0]
        if len(after) < 2:
            return self.neutral("no post-Asia bars yet")
        seg_lo, seg_hi = float(b.low[after].min()), float(b.high[after].max())
        c, o = float(b.close[-1]), float(b.open[-1])
        body = abs(c - o)
        displacement = body >= 0.8 * atr
        # Judas swing below Asia low then bullish displacement back inside the range
        if seg_lo < a_lo and c > a_lo and c > o and displacement and seg_hi <= a_hi + 0.5 * atr:
            s = 0.6 + min(0.35, (a_lo - seg_lo) / atr * 0.15)
            return self.signal(1, s, c, seg_lo - 0.1 * atr, a_hi,
                               f"Asian low {a_lo:.2f} raided to {seg_lo:.2f}, bullish displacement in kill zone",
                               (a_lo, c))
        if seg_hi > a_hi and c < a_hi and c < o and displacement and seg_lo >= a_lo - 0.5 * atr:
            s = 0.6 + min(0.35, (seg_hi - a_hi) / atr * 0.15)
            return self.signal(-1, s, c, seg_hi + 0.1 * atr, a_lo,
                               f"Asian high {a_hi:.2f} raided to {seg_hi:.2f}, bearish displacement in kill zone",
                               (c, a_hi))
        return self.neutral("no Asian-range raid + displacement")
