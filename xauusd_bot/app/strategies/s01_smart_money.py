"""1. Smart Money Concepts - trade with the latest structure, from discount (buy) / premium (sell)."""
from app.core.structure import structure_events
from .base import Strategy, atr_or_none


class SmartMoneyConcepts(Strategy):
    key, name, group = "smc", "Smart Money Concepts", "structure"
    k = 3

    def _analyze(self, ctx, b):
        atr = atr_or_none(b)
        ev = structure_events(b, self.k)
        if atr is None or len(ev.idx) == 0:
            return self.neutral("no confirmed structure yet")
        d = int(ev.direction[-1])
        sh, sl = b.swings(self.k)
        if len(sh) == 0 or len(sl) == 0:
            return self.neutral("no dealing range")
        # dealing range: impulse that produced the last break
        if d == 1:
            lo_i = int(ev.origin[-1]) if ev.origin[-1] >= 0 else int(sl[-1])
            lo = float(b.low[lo_i])
            hi = float(b.high[lo_i:].max())
        else:
            hi_i = int(ev.origin[-1]) if ev.origin[-1] >= 0 else int(sh[-1])
            hi = float(b.high[hi_i])
            lo = float(b.low[hi_i:].min())
        rng = hi - lo
        if rng < 1.5 * atr:
            return self.neutral("dealing range too small")
        c = float(b.close[-1])
        pos = (c - lo) / rng  # 0 = range low, 1 = range high
        if d == 1 and 0.0 < pos <= 0.5:
            depth = (0.5 - pos) / 0.5
            return self.signal(1, 0.55 + 0.4 * depth, c, lo - 0.1 * atr, hi,
                               f"bullish structure, price in discount ({pos:.0%} of range {lo:.2f}-{hi:.2f})",
                               (lo + 0.21 * rng, lo + 0.5 * rng))
        if d == -1 and 0.5 <= pos < 1.0:
            depth = (pos - 0.5) / 0.5
            return self.signal(-1, 0.55 + 0.4 * depth, c, hi + 0.1 * atr, lo,
                               f"bearish structure, price in premium ({pos:.0%} of range {lo:.2f}-{hi:.2f})",
                               (lo + 0.5 * rng, lo + 0.79 * rng))
        return self.neutral(f"structure {'bull' if d == 1 else 'bear'} but price not in discount/premium ({pos:.0%})")
