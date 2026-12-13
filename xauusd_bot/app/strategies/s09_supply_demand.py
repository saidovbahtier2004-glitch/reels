"""9. Supply and Demand - fresh base -> impulsive departure zones, entry on first return."""
from .base import Strategy, atr_or_none


class SupplyDemand(Strategy):
    key, name, group = "supply_demand", "Supply and Demand", "zones"
    lookback = 120

    def _analyze(self, ctx, b):
        atr_arr = b.atr(14)
        atr = atr_or_none(b)
        if atr is None:
            return self.neutral("ATR unavailable")
        n = len(b)
        o, h, l, c = b.open, b.high, b.low, b.close
        last = float(c[-1])
        for i in range(n - 3, max(3, n - self.lookback), -1):
            a = atr_arr[i]
            if not a > 0:
                continue
            body = c[i] - o[i]
            if abs(body) < 1.5 * a:
                continue
            # base: 1-3 small candles right before the impulse
            j = i - 1
            base = []
            while j >= i - 3 and abs(c[j] - o[j]) < 0.5 * a:
                base.append(j)
                j -= 1
            if not base:
                continue
            z_lo = float(min(l[k] for k in base))
            z_hi = float(max(h[k] for k in base))
            if z_hi - z_lo > 1.5 * a:
                continue
            if body > 0:  # demand
                if l[i + 1:n - 1].min(initial=1e18) <= z_hi:
                    continue  # not fresh
                if l[-1] <= z_hi and last > z_lo:
                    return self.signal(1, 0.6 + min(0.3, abs(body) / a * 0.08), last, z_lo - 0.15 * atr,
                                       float(h[i:].max()), f"first return to fresh demand {z_lo:.2f}-{z_hi:.2f}",
                                       (z_lo, z_hi))
            else:  # supply
                if h[i + 1:n - 1].max(initial=-1e18) >= z_lo:
                    continue
                if h[-1] >= z_lo and last < z_hi:
                    return self.signal(-1, 0.6 + min(0.3, abs(body) / a * 0.08), last, z_hi + 0.15 * atr,
                                       float(l[i:].min()), f"first return to fresh supply {z_lo:.2f}-{z_hi:.2f}",
                                       (z_lo, z_hi))
        return self.neutral("no fresh zone being tested")
