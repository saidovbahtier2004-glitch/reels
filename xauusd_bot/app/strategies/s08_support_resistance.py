"""8. Support and Resistance - multi-touch horizontal levels (H1 + primary swings), rejection entries."""
import numpy as np

from .base import Strategy, atr_or_none


def cluster_levels(prices: list[float], tol: float) -> list[tuple[float, int]]:
    out: list[list[float]] = []
    for p in sorted(prices):
        if out and p - out[-1][-1] <= tol:
            out[-1].append(p)
        else:
            out.append([p])
    return [(float(np.mean(c)), len(c)) for c in out]


class SupportResistance(Strategy):
    key, name, group = "support_resistance", "Support and Resistance", "zones"

    def _analyze(self, ctx, b):
        atr = atr_or_none(b)
        if atr is None:
            return self.neutral("ATR unavailable")
        pts = []
        for tfb, k, look in ((b, 3, 200), (ctx.tf("H1"), 3, 150)):
            if tfb is None or len(tfb) < 30:
                continue
            sh, sl = tfb.swings(k)
            lim = len(tfb) - look
            pts += [float(tfb.high[i]) for i in sh if i >= lim]
            pts += [float(tfb.low[i]) for i in sl if i >= lim]
        if len(pts) < 4:
            return self.neutral("not enough swing points")
        levels = [(p, t) for p, t in cluster_levels(pts, 0.35 * atr) if t >= 2]
        if not levels:
            return self.neutral("no multi-touch levels")
        c, o, h, l = float(b.close[-1]), float(b.open[-1]), float(b.high[-1]), float(b.low[-1])
        rng = max(h - l, 1e-9)
        sup = [(p, t) for p, t in levels if p < c]
        res = [(p, t) for p, t in levels if p > c]
        if sup:
            p, t = max(sup, key=lambda x: x[0])
            lower_wick = min(o, c) - l
            if l <= p + 0.3 * atr and c > p and (c > o or lower_wick / rng > 0.5):
                tgt = min((x for x, _ in res), default=None)
                return self.signal(1, 0.5 + min(0.4, 0.1 * t), c, min(l, p) - 0.2 * atr, tgt,
                                   f"rejection from support {p:.2f} ({t} touches)", (p, p + 0.3 * atr))
        if res:
            p, t = min(res, key=lambda x: x[0])
            upper_wick = h - max(o, c)
            if h >= p - 0.3 * atr and c < p and (c < o or upper_wick / rng > 0.5):
                tgt = max((x for x, _ in sup), default=None)
                return self.signal(-1, 0.5 + min(0.4, 0.1 * t), c, max(h, p) + 0.2 * atr, tgt,
                                   f"rejection from resistance {p:.2f} ({t} touches)", (p - 0.3 * atr, p))
        return self.neutral("price not reacting at a key level")
