"""7. Liquidity Sweep - wick through a confirmed swing (stop hunt) and close back inside."""
from .base import Strategy, atr_or_none


class LiquiditySweep(Strategy):
    key, name, group = "liquidity_sweep", "Liquidity Sweep", "price_action"
    k = 3
    recent = 3

    def _analyze(self, ctx, b):
        atr = atr_or_none(b)
        if atr is None:
            return self.neutral("ATR unavailable")
        sh, sl = b.swings(self.k)
        n = len(b)
        c = float(b.close[-1])
        first = n - self.recent
        # swings known BEFORE the sweep window
        lows = [i for i in sl[-6:] if i + self.k < first]
        highs = [i for i in sh[-6:] if i + self.k < first]
        sweep_lo = float(b.low[first:].min())
        sweep_hi = float(b.high[first:].max())
        for i in reversed(lows):
            lvl = float(b.low[i])
            if b.low[i + 1:first].min(initial=1e18) < lvl:
                continue  # already taken earlier
            if sweep_lo < lvl and c > lvl and sweep_lo > lvl - 1.5 * atr and c > b.open[-1]:
                depth = (lvl - sweep_lo) / atr
                tgt = float(b.high[highs[-1]]) if highs else None
                return self.signal(1, 0.6 + min(0.3, depth * 0.3), c, sweep_lo - 0.1 * atr, tgt,
                                   f"sell-side liquidity below {lvl:.2f} swept to {sweep_lo:.2f}, closed back above",
                                   (lvl, c))
        for i in reversed(highs):
            lvl = float(b.high[i])
            if b.high[i + 1:first].max(initial=-1e18) > lvl:
                continue
            if sweep_hi > lvl and c < lvl and sweep_hi < lvl + 1.5 * atr and c < b.open[-1]:
                depth = (sweep_hi - lvl) / atr
                tgt = float(b.low[lows[-1]]) if lows else None
                return self.signal(-1, 0.6 + min(0.3, depth * 0.3), c, sweep_hi + 0.1 * atr, tgt,
                                   f"buy-side liquidity above {lvl:.2f} swept to {sweep_hi:.2f}, closed back below",
                                   (c, lvl))
        return self.neutral("no liquidity sweep in last bars")
