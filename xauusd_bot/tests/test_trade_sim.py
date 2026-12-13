import numpy as np

from app.engine.trade_sim import SimTrade, simulate


def arr(rows, spread=0.2):
    a = np.array(rows, float)
    t = np.arange(len(a)) * 60 + 1_000_000
    return t, a[:, 1], a[:, 2], a[:, 0], a[:, 3], np.full(len(a), spread)


def test_buy_tp1_then_breakeven():
    # entry 100 sl 98 tp 104/106/109
    rows = [(100, 100.5, 99.5, 100), (100, 104.2, 99.8, 104), (104, 104.1, 99.9, 100)]
    t, h, l, o, c, s = arr(rows)
    tr = SimTrade(1, "MARKET", 100.0, 98.0, (104, 106, 109), cost=0.0, market_fill="entry")
    r = simulate(tr, t, h, l, o, c, s, 0)
    assert r.status == "CLOSED"
    assert [e[1] for e in r.events] == ["FILLED", "TP1", "BE"]
    assert abs(r.r_multiple - 0.5 * 4 / 2) < 1e-9   # 50% at +2R, rest at BE


def test_sl_assumed_first_when_same_candle():
    rows = [(100, 104.5, 97.5, 100)]
    t, h, l, o, c, s = arr(rows)
    r = simulate(SimTrade(1, "MARKET", 100, 98, (104, 106, 109), 0.0, market_fill="entry"), t, h, l, o, c, s, 0)
    assert r.hit == "SL" and r.r_multiple == -1.0


def test_sell_stop_triggers_on_ask():
    # bid high 101.9 + spread 0.2 = ask 102.1 >= SL 102
    rows = [(100, 101.9, 99.9, 100)]
    t, h, l, o, c, s = arr(rows, 0.2)
    r = simulate(SimTrade(-1, "MARKET", 100, 102, (96, 94, 91), 0.0, market_fill="entry"), t, h, l, o, c, s, 0)
    assert r.hit == "SL"


def test_limit_expires_if_not_filled():
    rows = [(100, 100.5, 99.5, 100)] * 10
    t, h, l, o, c, s = arr(rows)
    r = simulate(SimTrade(1, "LIMIT", 98.0, 96.0, (102, 104, 107), 0.0, expiry_s=300), t, h, l, o, c, s, 0)
    assert r.status == "EXPIRED"


def test_costs_reduce_r():
    rows = [(100, 100.5, 99.5, 100), (100, 109.5, 99.9, 109)]
    t, h, l, o, c, s = arr(rows)
    r = simulate(SimTrade(1, "MARKET", 100, 98, (104, 106, 109), cost=0.17, market_fill="entry"),
                 t, h, l, o, c, s, 0)
    assert r.hit == "TP3"
    gross = 0.5 * 4 + 0.3 * 6 + 0.2 * 9
    assert abs(r.pnl_per_unit - (gross - 0.17)) < 1e-9
    assert abs(r.r_multiple - (gross - 0.17) / 2.17) < 1e-9


def test_open_when_now_limit_reached():
    rows = [(100, 100.5, 99.5, 100)] * 5
    t, h, l, o, c, s = arr(rows)
    r = simulate(SimTrade(1, "MARKET", 100, 98, (104, 106, 109), 0.0, market_fill="entry"), t, h, l, o, c, s, 0,
                 now_limit=int(t[3]))
    assert r.status == "OPEN" and r.filled_at is not None
