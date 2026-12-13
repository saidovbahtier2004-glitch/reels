"""3. Order Block - last opposite candle before the impulse that broke structure; trade the retest."""
from app.core.structure import structure_events
from .base import Strategy, atr_or_none


class OrderBlock(Strategy):
    key, name, group = "order_block", "Order Block", "zones"
    k = 3
    max_age = 60

    def _analyze(self, ctx, b):
        atr = atr_or_none(b)
        ev = structure_events(b, self.k)
        if atr is None or len(ev.idx) == 0:
            return self.neutral("no structure break")
        n = len(b)
        c = float(b.close[-1])
        for j in range(len(ev.idx) - 1, max(-1, len(ev.idx) - 4), -1):
            bi, d = int(ev.idx[j]), int(ev.direction[j])
            if n - 1 - bi > self.max_age:
                break
            start = int(ev.origin[j]) if ev.origin[j] >= 0 else max(0, bi - 20)
            ob = None
            for i in range(bi, max(start - 1, bi - 25), -1):  # last opposite-colour candle
                if (d == 1 and b.close[i] < b.open[i]) or (d == -1 and b.close[i] > b.open[i]):
                    ob = i
                    break
            if ob is None:
                continue
            lo, hi = float(b.low[ob]), float(b.high[ob])
            if hi - lo > 2.5 * atr:
                continue
            after = slice(bi + 1, n)
            if d == 1:
                if bi + 1 < n and b.close[after].min() < lo:
                    continue  # mitigated / invalidated
                touched = float(b.low[-1]) <= hi and c > lo
                if touched and c >= b.open[-1]:
                    s = 0.6 + 0.3 * max(0.0, 1 - (n - 1 - bi) / self.max_age)
                    return self.signal(1, s, c, lo - 0.15 * atr, float(b.high[bi:].max()),
                                       f"retest of bullish OB {lo:.2f}-{hi:.2f} (formed before BOS @ {ev.level[j]:.2f})",
                                       (lo, hi))
            else:
                if bi + 1 < n and b.close[after].max() > hi:
                    continue
                touched = float(b.high[-1]) >= lo and c < hi
                if touched and c <= b.open[-1]:
                    s = 0.6 + 0.3 * max(0.0, 1 - (n - 1 - bi) / self.max_age)
                    return self.signal(-1, s, c, hi + 0.15 * atr, float(b.low[bi:].min()),
                                       f"retest of bearish OB {lo:.2f}-{hi:.2f} (formed before BOS @ {ev.level[j]:.2f})",
                                       (lo, hi))
        return self.neutral("no fresh order block being retested")
