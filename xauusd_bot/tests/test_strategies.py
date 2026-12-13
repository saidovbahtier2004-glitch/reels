import numpy as np
import pandas as pd
import pytest

from app.core.bars import Bars
from app.core.context import build_context
from app.core.models import Direction
from app.data.history import build_roots
from app.strategies import STRATEGY_CLASSES, build_strategies


def test_twenty_strategies_each_in_own_module():
    assert len(STRATEGY_CLASSES) == 20
    mods = {c.__module__ for c in STRATEGY_CLASSES}
    assert len(mods) == 20
    keys = [c.key for c in STRATEGY_CLASSES]
    assert len(set(keys)) == 20


def _ctx(roots, i, tf="M15"):
    p = roots[tf]
    t = int(p.time[i]) + p.tf_seconds
    m1 = roots["M1"]
    k = m1.closed_count(t)
    bid = float(m1.close[k - 1])
    return build_context("XAUUSD", t, roots, bid, bid + 0.3, tf)


def test_all_strategies_run_on_real_data(real_roots):
    strats = build_strategies()
    p = real_roots["M15"]
    seen = {s.key: set() for s in strats}
    for i in range(500, len(p), 37):
        ctx = _ctx(real_roots, i)
        for s in strats:
            r = s.analyze(ctx)
            assert r.valid, (s.key, r.reason)
            assert 0.0 <= r.strength <= 1.0
            assert r.reason
            if r.direction != Direction.NEUTRAL:
                assert r.entry is not None
                if r.stop_loss is not None:
                    assert (r.stop_loss < r.entry) if r.direction == 1 else (r.stop_loss > r.entry)
                if r.take_profit is not None:
                    assert (r.take_profit > r.entry) if r.direction == 1 else (r.take_profit < r.entry)
            seen[s.key].add(int(r.direction))
    # every strategy produced at least one directional vote on 3 months of real data
    for k, dirs in seen.items():
        assert dirs - {0}, f"{k} never voted"


def test_no_look_ahead_future_bars_do_not_change_results(real_m1):
    """Results at time t must be identical whether or not data after t exists."""
    full = build_roots(real_m1)
    strats = build_strategies()
    p = full["M15"]
    for i in (800, 1500, 3000):
        t = int(p.time[i]) + 900
        cut = build_roots(real_m1[real_m1.index < pd.Timestamp(t, unit="s", tz="UTC")])
        a = _ctx(full, i)
        b = _ctx(cut, len(cut["M15"]) - 1)
        assert a.now == b.now
        for s in strats:
            ra, rb = s.analyze(a), s.analyze(b)
            assert (ra.direction, round(ra.strength, 9), ra.stop_loss, ra.reason) == \
                   (rb.direction, round(rb.strength, 9), rb.stop_loss, rb.reason), s.key


def test_insufficient_data_is_invalid_not_guessed():
    idx = pd.date_range("2025-01-06", periods=30, freq="15min", tz="UTC")
    df = pd.DataFrame({"open": 2000.0, "high": 2001.0, "low": 1999.0, "close": 2000.5}, index=idx)
    roots = {"M15": Bars.from_df("M15", df)}
    ctx = build_context("XAUUSD", int(idx[-1].timestamp()) + 900, roots, 2000.5, 2000.8, "M15")
    for s in build_strategies():
        r = s.analyze(ctx)
        assert not r.valid
        assert r.direction == Direction.NEUTRAL


def _bars_from(prices, tf="M15"):
    idx = pd.date_range("2025-01-06 08:00", periods=len(prices), freq="15min", tz="UTC")
    a = np.array(prices, float)
    df = pd.DataFrame({"open": a[:, 0], "high": a[:, 1], "low": a[:, 2], "close": a[:, 3], "tick_volume": 5.0},
                      index=idx)
    return Bars.from_df(tf, df), idx


def test_candlestick_bullish_engulfing_at_low():
    from app.strategies.s19_candlestick import CandlestickPatterns
    rows = []
    p = 2050.0
    for _ in range(150):                    # gentle downtrend
        rows.append((p, p + 1.0, p - 1.6, p - 0.6))
        p -= 0.6
    rows.append((p, p + 0.3, p - 2.0, p - 1.8))          # bearish candle
    rows.append((p - 2.0, p + 1.5, p - 2.3, p + 1.2))    # engulfs previous body
    b, idx = _bars_from(rows)
    ctx = build_context("XAUUSD", int(idx[-1].timestamp()) + 900, {"M15": b}, p + 1.2, p + 1.5, "M15")
    r = CandlestickPatterns().analyze(ctx)
    assert r.direction == Direction.BUY, r.reason
    assert "engulfing" in r.reason


def test_liquidity_sweep_detected():
    from app.strategies.s07_liquidity_sweep import LiquiditySweep
    rows = []
    rng = np.random.default_rng(3)
    p = 2000.0
    for i in range(140):
        o = p
        p = 2000 + 3 * np.sin(i / 6) + rng.normal(0, 0.2)
        rows.append((o, max(o, p) + 0.5, min(o, p) - 0.5, p))
    b0, _ = _bars_from(rows)
    sh, sl = b0.swings(3)
    low_lvl = min(b0.low[i] for i in sl[-3:])
    last = rows[-1][3]
    rows.append((last, last + 0.3, low_lvl - 0.8, last - 0.2))         # wick below swing low
    rows.append((last - 0.2, last + 1.0, low_lvl - 0.3, low_lvl + 1.5))  # close back above
    b, idx = _bars_from(rows)
    ctx = build_context("XAUUSD", int(idx[-1].timestamp()) + 900, {"M15": b}, low_lvl + 1.5, low_lvl + 1.8, "M15")
    r = LiquiditySweep().analyze(ctx)
    assert r.direction == Direction.BUY, r.reason
    assert r.stop_loss < low_lvl - 0.8
