import numpy as np
import pandas as pd

from app.core import indicators as ind
from app.core.bars import Bars, resample_m1


def rnd(n=600, seed=1):
    r = np.random.default_rng(seed)
    c = 2000 + np.cumsum(r.normal(0, 1, n))
    h = c + r.uniform(0, 1.5, n)
    l = c - r.uniform(0, 1.5, n)
    return h, l, c


def test_indicators_are_causal():
    h, l, c = rnd()
    t = np.arange(len(c)) * 60
    full = {"ema": ind.ema(c, 20), "rsi": ind.rsi(c, 14), "atr": ind.atr(h, l, c, 14), "bb": ind.bollinger(c)[0],
            "macd": ind.macd(c)[2], "vwap": ind.session_vwap(t, h, l, c, np.ones(len(c)))}
    for k in (100, 250, 599):
        pre = {"ema": ind.ema(c[:k], 20), "rsi": ind.rsi(c[:k], 14), "atr": ind.atr(h[:k], l[:k], c[:k], 14),
               "bb": ind.bollinger(c[:k])[0], "macd": ind.macd(c[:k])[2],
               "vwap": ind.session_vwap(t[:k], h[:k], l[:k], c[:k], np.ones(k))}
        for name in full:
            np.testing.assert_allclose(pre[name], full[name][:k], equal_nan=True, err_msg=name)


def test_rsi_bounds_and_atr_positive():
    h, l, c = rnd()
    r = ind.rsi(c)
    assert np.nanmin(r) >= 0 and np.nanmax(r) <= 100
    assert np.all(ind.atr(h, l, c)[20:] > 0)


def test_ema_matches_formula():
    x = np.array([1.0, 2, 3, 4, 5])
    e = ind.ema(x, 3)
    a = 2 / 4
    ref = [1.0]
    for v in x[1:]:
        ref.append(a * v + (1 - a) * ref[-1])
    np.testing.assert_allclose(e, ref)


def test_pivots_need_confirmation_and_views_hide_unconfirmed():
    h = np.array([1, 2, 3, 9, 3, 2, 1, 2, 3, 2], float)
    l = h - 0.5
    sh, sl = ind.pivots(h, l, 3)
    assert 3 in sh
    b = Bars("M1", np.arange(10) * 60, h, h, l, h)
    # pivot at index 3 is only known once bar 6 (3+k) is closed
    assert 3 not in b.prefix(6).swings(3)[0]
    assert 3 in b.prefix(7).swings(3)[0]


def test_closed_count_excludes_forming_candle():
    idx = pd.date_range("2025-01-06", periods=10, freq="15min", tz="UTC")
    df = pd.DataFrame({"open": 1.0, "high": 1.0, "low": 1.0, "close": 1.0}, index=idx)
    b = Bars.from_df("M15", df)
    t0 = int(idx[0].timestamp())
    assert b.closed_count(t0 + 15 * 60) == 1          # first candle just closed
    assert b.closed_count(t0 + 15 * 60 - 1) == 0      # still forming
    assert b.closed_count(t0 + 10 * 900) == 10


def test_resample_ohlc():
    idx = pd.date_range("2025-01-06", periods=30, freq="1min", tz="UTC")
    v = np.arange(30, dtype=float)
    df = pd.DataFrame({"open": v, "high": v + 1, "low": v - 1, "close": v + 0.5, "tick_volume": 1.0, "spread": 0.2},
                      index=idx)
    r = resample_m1(df, "M15")
    assert len(r) == 2
    assert r.iloc[0]["open"] == 0 and r.iloc[0]["close"] == 14.5 and r.iloc[0]["high"] == 15 and r.iloc[0]["low"] == -1
    assert r.iloc[0]["tick_volume"] == 15
