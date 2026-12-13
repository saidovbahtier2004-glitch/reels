"""18. Breakout and Retest - range high/low broken, retested from the other side and held."""
from .base import Strategy, atr_or_none


class BreakoutRetest(Strategy):
    key, name, group = "breakout_retest", "Breakout and Retest", "price_action"
    range_len = 48
    window = 12

    def _analyze(self, ctx, b):
        atr = atr_or_none(b)
        if atr is None:
            return self.neutral("ATR unavailable")
        n = len(b)
        start = n - self.window - self.range_len
        if start < 0:
            return self.neutral("not enough bars")
        rh = float(b.high[start:n - self.window].max())
        rl = float(b.low[start:n - self.window].min())
        c, l, h, o = float(b.close[-1]), float(b.low[-1]), float(b.high[-1]), float(b.open[-1])
        recent_c = b.close[n - self.window:n - 1]
        tol = 0.3 * atr
        if (recent_c > rh + 0.2 * atr).any() and l <= rh + tol and c > rh and c > o:
            return self.signal(1, 0.7, c, min(l, rh) - 0.4 * atr, c + (rh - rl),
                               f"broke range high {rh:.2f}, retest held", (rh, rh + tol))
        if (recent_c < rl - 0.2 * atr).any() and h >= rl - tol and c < rl and c < o:
            return self.signal(-1, 0.7, c, max(h, rl) + 0.4 * atr, c - (rh - rl),
                               f"broke range low {rl:.2f}, retest held", (rl - tol, rl))
        return self.neutral(f"no breakout+retest (range {rl:.2f}-{rh:.2f})")
