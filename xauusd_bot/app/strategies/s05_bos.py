"""5. Break of Structure - continuation after a BOS, entry on pullback toward the broken level."""
from app.core.structure import BOS, structure_events
from .base import Strategy, atr_or_none


class BreakOfStructure(Strategy):
    key, name, group = "bos", "Break of Structure", "structure"
    max_age = 24

    def _analyze(self, ctx, b):
        atr = atr_or_none(b)
        ev = structure_events(b, 3)
        if atr is None or len(ev.idx) == 0:
            return self.neutral("no structure events")
        if ev.kind[-1] != BOS:
            return self.neutral("last event is CHoCH, not BOS")
        age = len(b) - 1 - int(ev.idx[-1])
        if age > self.max_age:
            return self.neutral(f"last BOS is old ({age} bars)")
        d, lvl = int(ev.direction[-1]), float(ev.level[-1])
        c = float(b.close[-1])
        origin = int(ev.origin[-1])
        if d == 1:
            if c < lvl - 0.5 * atr:
                return self.neutral("price fell back below broken level")
            sl = float(b.low[origin]) if origin >= 0 else lvl - 1.5 * atr
            dist = (c - lvl) / atr
            s = 0.75 - min(0.35, max(0.0, dist - 0.5) * 0.2) - age / self.max_age * 0.2
            return self.signal(1, s, c, min(sl, lvl - 0.5 * atr), c + 2 * (c - sl) if c > sl else None,
                               f"bullish BOS above {lvl:.2f} {age} bars ago", (lvl, lvl + 0.5 * atr))
        if c > lvl + 0.5 * atr:
            return self.neutral("price rose back above broken level")
        sl = float(b.high[origin]) if origin >= 0 else lvl + 1.5 * atr
        dist = (lvl - c) / atr
        s = 0.75 - min(0.35, max(0.0, dist - 0.5) * 0.2) - age / self.max_age * 0.2
        return self.signal(-1, s, c, max(sl, lvl + 0.5 * atr), c - 2 * (sl - c) if sl > c else None,
                           f"bearish BOS below {lvl:.2f} {age} bars ago", (lvl - 0.5 * atr, lvl))
