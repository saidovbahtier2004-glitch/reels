"""Technical indicators implemented with numpy/pandas.

All indicators are CAUSAL: the value at index i only depends on data[0..i].
(Verified in tests/test_indicators.py by comparing prefix vs. full computation.)
Implemented here instead of pandas-ta/TA-Lib to avoid binary/version issues; the
formulas follow the standard (Wilder) definitions used by MT5/TradingView.
"""
from __future__ import annotations

import numpy as np
import pandas as pd


def ema(x: np.ndarray, n: int) -> np.ndarray:
    return pd.Series(x).ewm(span=n, adjust=False).mean().to_numpy(copy=True)


def sma(x: np.ndarray, n: int) -> np.ndarray:
    return pd.Series(x).rolling(n, min_periods=n).mean().to_numpy(copy=True)


def rolling_std(x: np.ndarray, n: int) -> np.ndarray:
    return pd.Series(x).rolling(n, min_periods=n).std(ddof=0).to_numpy(copy=True)


def wilder(x: np.ndarray, n: int) -> np.ndarray:
    return pd.Series(x).ewm(alpha=1.0 / n, adjust=False).mean().to_numpy(copy=True)


def rsi(close: np.ndarray, n: int = 14) -> np.ndarray:
    d = np.diff(close, prepend=close[0])
    up = wilder(np.clip(d, 0, None), n)
    dn = wilder(np.clip(-d, 0, None), n)
    with np.errstate(divide="ignore", invalid="ignore"):
        rs = up / dn
        out = 100.0 - 100.0 / (1.0 + rs)
    out = np.where(dn == 0, 100.0, out)
    out[:n] = np.nan
    return out


def true_range(high: np.ndarray, low: np.ndarray, close: np.ndarray) -> np.ndarray:
    pc = np.concatenate(([close[0]], close[:-1]))
    return np.maximum(high - low, np.maximum(np.abs(high - pc), np.abs(low - pc)))


def atr(high: np.ndarray, low: np.ndarray, close: np.ndarray, n: int = 14) -> np.ndarray:
    out = wilder(true_range(high, low, close), n)
    out[: n - 1] = np.nan
    return out


def macd(close: np.ndarray, fast: int = 12, slow: int = 26, signal: int = 9):
    line = ema(close, fast) - ema(close, slow)
    sig = ema(line, signal)
    hist = line - sig
    line[: slow - 1] = np.nan
    sig[: slow + signal - 2] = np.nan
    hist[: slow + signal - 2] = np.nan
    return line, sig, hist


def bollinger(close: np.ndarray, n: int = 20, k: float = 2.0):
    mid = sma(close, n)
    sd = rolling_std(close, n)
    return mid - k * sd, mid, mid + k * sd


def session_vwap(time_s: np.ndarray, high: np.ndarray, low: np.ndarray, close: np.ndarray,
                 volume: np.ndarray) -> np.ndarray:
    """VWAP reset every UTC day, using typical price and tick volume."""
    day = time_s // 86400
    tp = (high + low + close) / 3.0
    v = np.where(volume > 0, volume, 1.0).astype(float)
    df = pd.DataFrame({"d": day, "pv": tp * v, "v": v})
    g = df.groupby("d", sort=False)
    return (g["pv"].cumsum() / g["v"].cumsum()).to_numpy(copy=True)


def pivots(high: np.ndarray, low: np.ndarray, k: int):
    """Fractal swing points. A swing high at i needs k bars on both sides, so it is only
    KNOWN at bar i+k (callers must respect the confirmation lag - Bars does this)."""
    n = len(high)
    if n < 2 * k + 1:
        return np.array([], dtype=np.int64), np.array([], dtype=np.int64)
    w = 2 * k + 1
    hv = np.lib.stride_tricks.sliding_window_view(high, w)
    lv = np.lib.stride_tricks.sliding_window_view(low, w)
    ch = high[k:n - k]
    cl = low[k:n - k]
    left_h = hv[:, :k].max(axis=1)
    right_h = hv[:, k + 1:].max(axis=1)
    left_l = lv[:, :k].min(axis=1)
    right_l = lv[:, k + 1:].min(axis=1)
    sh = np.nonzero((ch > left_h) & (ch >= right_h))[0] + k
    sl = np.nonzero((cl < left_l) & (cl <= right_l))[0] + k
    return sh.astype(np.int64), sl.astype(np.int64)
