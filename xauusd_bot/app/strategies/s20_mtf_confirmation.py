"""20. Multi-Timeframe Confirmation - H4 / H1 / M30 / M15 trend agreement (EMA50 slope + structure)."""
import numpy as np

from app.core.structure import trend
from .base import Strategy


def tf_bias(b) -> int:
    if b is None or len(b) < 60:
        return 0
    e = b.ema(50)
    a = b.last_atr(14)
    if not (np.isfinite(e[-1]) and np.isfinite(a) and a > 0):
        return 0
    slope = (e[-1] - e[-6]) / a
    st = trend(b, 3)
    c = b.close[-1]
    score = (1 if c > e[-1] else -1) + (1 if slope > 0.05 else -1 if slope < -0.05 else 0) + st
    return 1 if score >= 2 else -1 if score <= -2 else 0


class MTFConfirmation(Strategy):
    key, name, group = "mtf", "Multi-Timeframe Confirmation", "trend"
    min_bars = 60

    def _analyze(self, ctx, b):
        tfs = ["H4", "H1", "M30", "M15"]
        bias = {t: tf_bias(ctx.tf(t)) for t in tfs}
        valid = [v for v in bias.values()]
        txt = ", ".join(f"{t}:{'+' if v > 0 else '-' if v < 0 else '0'}" for t, v in bias.items())
        if bias["H4"] == 0 and bias["H1"] == 0:
            return self.neutral(f"no higher-timeframe bias ({txt})")
        up, dn = sum(v > 0 for v in valid), sum(v < 0 for v in valid)
        c = float(b.close[-1])
        if up >= 3 and bias["H4"] >= 0 and bias["H1"] > 0:
            return self.signal(1, 0.5 + 0.12 * up, c, None, None, f"timeframes aligned bullish ({txt})")
        if dn >= 3 and bias["H4"] <= 0 and bias["H1"] < 0:
            return self.signal(-1, 0.5 + 0.12 * dn, c, None, None, f"timeframes aligned bearish ({txt})")
        return self.neutral(f"timeframes not aligned ({txt})")
