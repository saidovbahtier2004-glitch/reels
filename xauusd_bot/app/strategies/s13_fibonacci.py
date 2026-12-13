"""13. Fibonacci Retracement - OTE (0.618-0.786) pullback of the last impulse leg."""
from app.core.structure import structure_events
from .base import Strategy, atr_or_none


class FibonacciRetracement(Strategy):
    key, name, group = "fibonacci", "Fibonacci Retracement", "zones"

    def _analyze(self, ctx, b):
        atr = atr_or_none(b)
        ev = structure_events(b, 3)
        if atr is None or len(ev.idx) == 0 or ev.origin[-1] < 0:
            return self.neutral("no impulse leg")
        d, o_i, bi = int(ev.direction[-1]), int(ev.origin[-1]), int(ev.idx[-1])
        c, o = float(b.close[-1]), float(b.open[-1])
        if d == 1:
            lo = float(b.low[o_i])
            hi_i = bi + int(b.high[bi:].argmax())
            hi = float(b.high[hi_i])
            leg = hi - lo
            if leg < 2 * atr or hi_i == len(b) - 1:
                return self.neutral("leg too small or still extending")
            r = (hi - c) / leg
            if 0.5 <= r <= 0.79 and c > o and b.low[hi_i:].min() > lo:
                s = 0.55 + (0.3 if 0.618 <= r <= 0.786 else 0.1)
                return self.signal(1, s, c, lo - 0.1 * atr, hi + 0.272 * leg,
                                   f"bullish leg {lo:.2f}->{hi:.2f}, retraced {r:.3f} (OTE zone)",
                                   (hi - 0.786 * leg, hi - 0.618 * leg))
            return self.neutral(f"retracement {r:.2f} outside 0.5-0.79")
        hi = float(b.high[o_i])
        lo_i = bi + int(b.low[bi:].argmin())
        lo = float(b.low[lo_i])
        leg = hi - lo
        if leg < 2 * atr or lo_i == len(b) - 1:
            return self.neutral("leg too small or still extending")
        r = (c - lo) / leg
        if 0.5 <= r <= 0.79 and c < o and b.high[lo_i:].max() < hi:
            s = 0.55 + (0.3 if 0.618 <= r <= 0.786 else 0.1)
            return self.signal(-1, s, c, hi + 0.1 * atr, lo - 0.272 * leg,
                               f"bearish leg {hi:.2f}->{lo:.2f}, retraced {r:.3f} (OTE zone)",
                               (lo + 0.618 * leg, lo + 0.786 * leg))
        return self.neutral(f"retracement {r:.2f} outside 0.5-0.79")
