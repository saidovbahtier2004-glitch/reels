import numpy as np
import pandas as pd

from app.core.bars import Bars
from app.core.context import build_context
from app.core.models import Direction, StrategyResult
from app.engine.consensus import ConsensusConfig, ConsensusEngine
from app.engine.risk import RiskConfig, RiskManager, RiskState
from app.engine.sl_tp import SLTPConfig, SLTPPlanner
from app.engine.stats import StatsStore, StrategyStats
from app.strategies import build_strategies

STRATS = build_strategies()
KEYS = [s.key for s in STRATS]
GROUP = {s.key: s.group for s in STRATS}


def results(votes: dict[str, int], strength=0.8):
    out = []
    for s in STRATS:
        d = votes.get(s.key, 0)
        out.append(StrategyResult(s.name, s.group, Direction(d), strength if d else 0.0, 2000.0, reason="t"))
    return out


HTF_BULL = {"H4": 1, "H1": 1}


def test_correlated_strategies_count_as_one_group():
    # 4 structure strategies + 5 zone strategies agree = only 2 independent groups -> NO TRADE
    votes = {k: 1 for k in KEYS if GROUP[k] in ("structure", "zones")}
    c = ConsensusEngine().evaluate(None, results(votes), KEYS, htf=HTF_BULL)
    assert c.direction == Direction.BUY
    assert len(c.groups_confirmed) == 2
    assert c.decision == "NO_TRADE"
    assert any("groups" in r for r in c.reasons)


def test_signal_when_enough_independent_groups_agree():
    votes = {"ema": 1, "mtf": 1, "macd": 1, "rsi_divergence": 1, "bos": 1, "smc": 1, "order_block": 1,
             "fvg": 1, "vwap": 1, "liquidity_sweep": 1, "candlestick": 1}
    c = ConsensusEngine().evaluate(None, results(votes, 0.9), KEYS, htf=HTF_BULL)
    assert len(c.groups_confirmed) == 6
    assert c.score >= 80
    assert c.decision == "SIGNAL", c.reasons


def test_conflict_gives_no_trade():
    votes = {"ema": 1, "mtf": 1, "macd": 1, "bos": 1, "fvg": 1, "vwap": 1, "candlestick": 1,
             "trendline": -1, "rsi_divergence": -1, "choch": -1, "ict": -1, "supply_demand": -1, "bollinger": -1,
             "breakout_retest": -1}
    c = ConsensusEngine().evaluate(None, results(votes), KEYS, htf=HTF_BULL)
    assert c.decision == "NO_TRADE"


def test_htf_opposition_blocks():
    votes = {"ema": 1, "mtf": 1, "macd": 1, "rsi_divergence": 1, "bos": 1, "smc": 1, "fvg": 1, "vwap": 1,
             "liquidity_sweep": 1, "candlestick": 1}
    c = ConsensusEngine().evaluate(None, results(votes, 0.9), KEYS, htf={"H4": -1, "H1": -1})
    assert c.decision == "NO_TRADE"
    assert any("H1 and H4" in r for r in c.reasons)


def test_weights_from_stats_are_shrunk():
    small = StrategyStats(trades=10, wins=9, win_rate=0.9, profit_factor=9, expectancy_r=1.5)
    big = StrategyStats(trades=1000, wins=600, win_rate=0.6, profit_factor=1.8, expectancy_r=0.4)
    assert small.weight < big.weight          # 10 lucky trades must not dominate
    assert StrategyStats().weight == 1.0
    bad = StrategyStats(trades=500, wins=100, win_rate=0.2, profit_factor=0.5, expectancy_r=-0.4)
    assert bad.weight < 1.0


def test_invalid_strategies_are_not_counted():
    rs = results({"ema": 1})
    for r in rs[:10]:
        r.valid = False
    c = ConsensusEngine().evaluate(None, rs, KEYS, htf=HTF_BULL)
    assert c.decision == "NO_TRADE"
    assert "valid data" in c.reasons[0]


# ---------------------------------------------------------------- SL / TP
def make_ctx(swing_low_depth=3.0, spread=0.3, atr_scale=1.0):
    rng = np.random.default_rng(7)
    n = 300
    idx = pd.date_range("2025-02-03", periods=n, freq="15min", tz="UTC")
    base = 2000 + np.cumsum(rng.normal(0.05, 0.8, n)) * atr_scale
    c = base
    o = np.concatenate(([c[0]], c[:-1]))
    h = np.maximum(o, c) + 0.8 * atr_scale
    l = np.minimum(o, c) - 0.8 * atr_scale
    # a clear swing low 6 bars ago
    l[-6] = c[-6] - swing_low_depth
    df = pd.DataFrame({"open": o, "high": h, "low": l, "close": c, "tick_volume": 10.0}, index=idx)
    b = Bars.from_df("M15", df)
    t = int(idx[-1].timestamp()) + 900
    return build_context("XAUUSD", t, {"M15": b}, float(c[-1]), float(c[-1]) + spread, "M15")


def test_sl_is_behind_structure_and_rr_at_least_2():
    ctx = make_ctx()
    pr = SLTPPlanner(SLTPConfig(blocking_level_r=0.0)).plan(ctx, Direction.BUY, [])
    assert pr.plan is not None, pr.reason
    p = pr.plan
    atr = ctx.primary.last_atr()
    assert p.stop_loss < p.entry
    assert p.sl_distance >= 0.6 * atr - 1e-9 and p.sl_distance <= 2.5 * atr + 1e-9
    # SL is below a real swing low (not an arbitrary number)
    lows = ctx.primary.low
    assert any(abs((lv - 0.1 * atr) - p.stop_loss) < 0.02 for lv in lows[-80:])
    assert p.rr_tp1 >= 2.0 and p.rr_tp2 > p.rr_tp1 and p.rr_tp3 > p.rr_tp2
    assert p.tp1 > p.entry


def test_sell_sl_includes_spread():
    ctx = make_ctx(spread=0.5)
    pr = SLTPPlanner(SLTPConfig(blocking_level_r=0.0)).plan(ctx, Direction.SELL, [])
    assert pr.plan is not None, pr.reason
    p = pr.plan
    highs = ctx.primary.high
    atr = ctx.primary.last_atr()
    assert any(abs((hv + 0.1 * atr + 0.5) - p.stop_loss) < 0.02 for hv in highs[-80:])


def test_too_wide_sl_cancels_signal():
    ctx = make_ctx()
    pr = SLTPPlanner(SLTPConfig(max_sl_usd=0.5, min_sl_usd=0.1, min_sl_atr=0.01, blocking_level_r=0)).plan(
        ctx, Direction.BUY, [])
    assert pr.plan is None


def test_too_small_sl_not_accepted():
    """With a huge min distance, a tight swing is rejected instead of being used."""
    ctx = make_ctx()
    atr = ctx.primary.last_atr()
    cfg = SLTPConfig(min_sl_atr=2.4, max_sl_atr=2.5, blocking_level_r=0)
    pr = SLTPPlanner(cfg).plan(ctx, Direction.BUY, [])
    if pr.plan is not None:
        assert pr.plan.sl_distance >= 2.4 * atr - 1e-9


# ---------------------------------------------------------------- risk
def test_lot_size_from_balance_and_sl():
    rm = RiskManager(RiskConfig(risk_per_trade_pct=0.5))
    lots, amount = rm.lot_size(10000, 5.0, cost_per_unit=0.17)
    assert amount == 50.0
    # 0.09 lots * 100 oz * 5.17 = 46.5 <= 50 ; 0.10 would be 51.7 > 50
    assert lots == 0.09


def test_risk_pct_is_clamped():
    assert RiskManager(RiskConfig(risk_per_trade_pct=2.0)).cfg.risk_per_trade_pct == 0.5
    assert RiskManager(RiskConfig(risk_per_trade_pct=0.1)).cfg.risk_per_trade_pct == 0.25


def test_risk_limits():
    rm = RiskManager(RiskConfig())
    ok = RiskState(balance=10000)
    assert rm.evaluate(ok, 0.3, 4.0, 2.2).allowed
    assert not rm.evaluate(RiskState(balance=10000, day_pnl=-150, day_start_balance=10000), 0.3, 4, 2.2).allowed
    assert not rm.evaluate(RiskState(balance=10000, consecutive_losses=3), 0.3, 4, 2.2).allowed
    assert not rm.evaluate(RiskState(balance=10000, open_positions=2), 0.3, 4, 2.2).allowed
    assert not rm.evaluate(ok, 0.3, 4, 1.8).allowed           # RR < 2
    assert not rm.evaluate(ok, 0.9, 4, 2.2).allowed           # spread too high
    assert not rm.evaluate(ok, 0.5, 2.0, 2.2).allowed         # spread 25% of SL
    assert not rm.evaluate(RiskState(balance=100), 0.3, 8.0, 2.2).allowed  # min lot too risky
