"""6. Change of Character - first break against the prevailing structure (reversal)."""
from app.core.structure import CHOCH, structure_events
from .base import Strategy, atr_or_none


class ChangeOfCharacter(Strategy):
    key, name, group = "choch", "Change of Character", "structure"
    max_age = 16

    def _analyze(self, ctx, b):
        atr = atr_or_none(b)
        ev = structure_events(b, 3)
        if atr is None or len(ev.idx) == 0:
            return self.neutral("no structure events")
        if ev.kind[-1] != CHOCH:
            return self.neutral("no recent CHoCH")
        age = len(b) - 1 - int(ev.idx[-1])
        if age > self.max_age:
            return self.neutral(f"CHoCH too old ({age} bars)")
        d, lvl, c = int(ev.direction[-1]), float(ev.level[-1]), float(b.close[-1])
        origin = int(ev.origin[-1])
        s = 0.8 - 0.3 * age / self.max_age
        if d == 1:
            if c < lvl - 0.75 * atr:
                return self.neutral("CHoCH failed (back below level)")
            sl = float(b.low[origin]) if origin >= 0 else lvl - 1.5 * atr
            return self.signal(1, s, c, sl, None, f"bullish CHoCH: close above {lvl:.2f} ended bearish structure",
                               (lvl - 0.25 * atr, lvl + 0.25 * atr))
        if c > lvl + 0.75 * atr:
            return self.neutral("CHoCH failed (back above level)")
        sl = float(b.high[origin]) if origin >= 0 else lvl + 1.5 * atr
        return self.signal(-1, s, c, sl, None, f"bearish CHoCH: close below {lvl:.2f} ended bullish structure",
                           (lvl - 0.25 * atr, lvl + 0.25 * atr))
