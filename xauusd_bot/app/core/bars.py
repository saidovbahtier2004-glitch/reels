"""Bars: an OHLC series (closed candles only) with cached causal indicators.

A Bars object can be a *view* (prefix slice) of a root series. Indicators are computed
once on the root and sliced, which is exact because every indicator is causal. Swing
points are filtered so that a pivot is visible only after its confirmation bar closed.
That design is what prevents look-ahead bias in the backtest while keeping it fast.
"""
from __future__ import annotations

from typing import Callable

import numpy as np
import pandas as pd

from . import indicators as ind

TF_SECONDS = {"M1": 60, "M5": 300, "M15": 900, "M30": 1800, "H1": 3600, "H4": 14400, "D1": 86400}
TF_PANDAS = {"M1": "1min", "M5": "5min", "M15": "15min", "M30": "30min", "H1": "1h", "H4": "4h", "D1": "1D"}
ALL_TFS = ("M1", "M5", "M15", "M30", "H1", "H4", "D1")


class Bars:
    __slots__ = ("tf", "tf_seconds", "time", "open", "high", "low", "close", "volume", "spread",
                 "_root", "_end", "_cache")

    def __init__(self, tf: str, time: np.ndarray, open_: np.ndarray, high: np.ndarray, low: np.ndarray,
                 close: np.ndarray, volume: np.ndarray | None = None, spread: np.ndarray | None = None,
                 _root: "Bars | None" = None, _end: int | None = None):
        self.tf = tf
        self.tf_seconds = TF_SECONDS[tf]
        self.time = time
        self.open = open_
        self.high = high
        self.low = low
        self.close = close
        n = len(close)
        self.volume = volume if volume is not None else np.ones(n)
        self.spread = spread if spread is not None else np.full(n, np.nan)
        self._root = _root
        self._end = n if _end is None else _end
        self._cache: dict = {}

    # ------------------------------------------------------------------ construction
    @classmethod
    def from_df(cls, tf: str, df: pd.DataFrame) -> "Bars":
        """df indexed by bar open time (UTC) with open/high/low/close[/tick_volume/spread]."""
        idx = df.index
        if not isinstance(idx, pd.DatetimeIndex):
            idx = pd.to_datetime(idx, utc=True)
        t = np.asarray(idx.tz_convert("UTC").as_unit("s").asi8 if idx.tz is not None
                       else idx.as_unit("s").asi8, dtype=np.int64)
        vol = df["tick_volume"].to_numpy(float) if "tick_volume" in df else None
        spr = df["spread"].to_numpy(float) if "spread" in df else None
        return cls(tf, t, df["open"].to_numpy(float), df["high"].to_numpy(float), df["low"].to_numpy(float),
                   df["close"].to_numpy(float), vol, spr)

    def __len__(self) -> int:
        return len(self.close)

    @property
    def root(self) -> "Bars":
        return self._root if self._root is not None else self

    def prefix(self, end: int) -> "Bars":
        """View with bars [0, end) of the ROOT series."""
        r = self.root
        b = Bars(r.tf, r.time[:end], r.open[:end], r.high[:end], r.low[:end], r.close[:end],
                 r.volume[:end], r.spread[:end], _root=r, _end=end)
        return b

    def closed_count(self, now_s: int) -> int:
        """How many root bars are fully CLOSED at time now_s (open + tf <= now)."""
        r = self.root
        return int(np.searchsorted(r.time + r.tf_seconds, now_s, side="right"))

    def close_time(self, i: int = -1) -> int:
        return int(self.time[i]) + self.tf_seconds

    # ------------------------------------------------------------------ indicators
    def _ind(self, key, fn: Callable[["Bars"], np.ndarray]):
        r = self.root
        if key not in r._cache:
            r._cache[key] = fn(r)
        v = r._cache[key]
        if isinstance(v, tuple):
            return tuple(a[: self._end] for a in v)
        return v[: self._end]

    def ema(self, n: int) -> np.ndarray:
        return self._ind(("ema", n), lambda r: ind.ema(r.close, n))

    def sma(self, n: int) -> np.ndarray:
        return self._ind(("sma", n), lambda r: ind.sma(r.close, n))

    def rsi(self, n: int = 14) -> np.ndarray:
        return self._ind(("rsi", n), lambda r: ind.rsi(r.close, n))

    def atr(self, n: int = 14) -> np.ndarray:
        return self._ind(("atr", n), lambda r: ind.atr(r.high, r.low, r.close, n))

    def macd(self, f: int = 12, s: int = 26, sig: int = 9):
        return self._ind(("macd", f, s, sig), lambda r: ind.macd(r.close, f, s, sig))

    def bollinger(self, n: int = 20, k: float = 2.0):
        return self._ind(("bb", n, k), lambda r: ind.bollinger(r.close, n, k))

    def vwap(self) -> np.ndarray:
        return self._ind(("vwap",), lambda r: ind.session_vwap(r.time, r.high, r.low, r.close, r.volume))

    def avg_volume(self, n: int = 20) -> np.ndarray:
        return self._ind(("vol_sma", n), lambda r: ind.sma(r.volume.astype(float), n))

    # ------------------------------------------------------------------ swings (look-ahead safe)
    def swings(self, k: int = 3):
        """Return (swing_high_idx, swing_low_idx) that are CONFIRMED inside this view."""
        r = self.root
        key = ("piv", k)
        if key not in r._cache:
            r._cache[key] = ind.pivots(r.high, r.low, k)
        sh, sl = r._cache[key]
        lim = self._end - 1 - k  # pivot i is confirmed when bar i+k is in the view
        sh = sh[: np.searchsorted(sh, lim, side="right")]
        sl = sl[: np.searchsorted(sl, lim, side="right")]
        return sh, sl

    # ------------------------------------------------------------------ helpers
    def last_atr(self, n: int = 14) -> float:
        a = self.atr(n)
        return float(a[-1]) if len(a) and not np.isnan(a[-1]) else float("nan")


def resample_m1(m1: pd.DataFrame, tf: str) -> pd.DataFrame:
    """Aggregate M1 bars (indexed by UTC open time) into a higher timeframe."""
    if tf == "M1":
        return m1
    rule = TF_PANDAS[tf]
    agg = {"open": "first", "high": "max", "low": "min", "close": "last"}
    if "tick_volume" in m1:
        agg["tick_volume"] = "sum"
    if "spread" in m1:
        agg["spread"] = "mean"
    out = m1.resample(rule, label="left", closed="left").agg(agg)
    return out.dropna(subset=["open"])
