import time
from types import SimpleNamespace

import httpx
import numpy as np
import pandas as pd
import pytest

from app.data.base import DataProvider, DataUnavailable, Tick
from app.data.bridge_provider import MT5BridgeProvider
from app.data.market_data import MarketDataService
from app.data.mt5_provider import MT5Provider, rates_to_df


class FakeMT5:
    """Mimics the MetaTrader5 module API surface used by MT5Provider."""
    TIMEFRAME_M1, TIMEFRAME_M5, TIMEFRAME_M15, TIMEFRAME_M30, TIMEFRAME_H1, TIMEFRAME_H4, TIMEFRAME_D1 = range(7)

    def __init__(self, offset_h=2, fail_first=0):
        self.offset = offset_h * 3600
        self.fail_left = fail_first
        self.init_calls = 0

    def initialize(self, **kw):
        self.init_calls += 1
        return True

    def symbol_select(self, s, on):
        return True

    def symbol_info(self, s):
        return SimpleNamespace(point=0.01, digits=2, trade_contract_size=100.0, volume_min=0.01, volume_step=0.01,
                               volume_max=100, spread=25)

    def account_info(self):
        return SimpleNamespace(server="Demo", trade_mode=0)

    def terminal_info(self):
        return SimpleNamespace(connected=True)

    def last_error(self):
        return (-10004, "No IPC connection")

    def symbol_info_tick(self, s):
        now = int(time.time()) + self.offset
        return SimpleNamespace(time=now, time_msc=now * 1000, bid=2650.10, ask=2650.35)

    def copy_rates_from_pos(self, s, tf, start, count):
        if self.fail_left > 0:
            self.fail_left -= 1
            return None
        dt = [("time", "i8"), ("open", "f8"), ("high", "f8"), ("low", "f8"), ("close", "f8"),
              ("tick_volume", "i8"), ("spread", "i4"), ("real_volume", "i8")]
        t0 = (int(time.time()) // 60) * 60 + self.offset
        a = np.zeros(count, dtype=dt)
        a["time"] = t0 - np.arange(count)[::-1] * 60
        a["open"] = a["high"] = a["low"] = a["close"] = 2650.0
        a["spread"] = 25
        return a

    def shutdown(self):
        pass


def test_mt5_provider_converts_server_time_to_utc():
    p = MT5Provider("XAUUSD", mt5_module=FakeMT5(offset_h=2))
    assert p.connect()
    assert p._offset_s == 7200
    tick = p.get_tick()
    assert abs(tick.time - time.time()) < 5
    df = p.get_bars("M1", 10)
    assert abs(df.index[-1].timestamp() - (time.time() // 60) * 60) < 61
    assert df["spread"].iloc[-1] == pytest.approx(0.25)


def test_mt5_provider_retries_and_recovers(monkeypatch):
    monkeypatch.setattr(time, "sleep", lambda s: None)
    fake = FakeMT5(fail_first=2)
    p = MT5Provider("XAUUSD", mt5_module=fake, max_retries=4)
    p.connect()
    df = p.get_bars("M5", 5)
    assert len(df) == 5
    assert fake.init_calls >= 2          # reconnected after failures


def test_mt5_provider_gives_up_with_error(monkeypatch):
    monkeypatch.setattr(time, "sleep", lambda s: None)
    p = MT5Provider("XAUUSD", mt5_module=FakeMT5(fail_first=99), max_retries=3)
    p.connect()
    with pytest.raises(DataUnavailable):
        p.get_bars("M5", 5)


def test_rates_to_df_empty_raises():
    with pytest.raises(DataUnavailable):
        rates_to_df(None, 0.01, 0)


class StaticProvider(DataProvider):
    name = "static"

    def __init__(self, m1: pd.DataFrame, now: int, tick_age=5):
        self.m1 = m1
        self._now = now
        self.tick_age = tick_age

    def connect(self):
        return True

    def is_connected(self):
        return True

    def now(self):
        return self._now

    def get_tick(self):
        last = self.m1.iloc[-1]
        return Tick(self._now - self.tick_age, float(last.close), float(last.close) + 0.3)

    def get_bars(self, tf, count):
        from app.core.bars import resample_m1
        return resample_m1(self.m1, tf).iloc[-count:]


def test_market_data_drops_forming_candle_and_checks_staleness(real_m1):
    end = 40000
    while (real_m1.index[end - 1] - real_m1.index[end - 31]).total_seconds() != 1800:
        end += 1          # pick a moment inside a continuous trading session
    m1 = real_m1.iloc[:end]
    last_open = int(m1.index[-1].timestamp())
    now = last_open + 30          # the last M1 candle is still forming
    svc = MarketDataService(StaticProvider(m1, now), "XAUUSD", 180)
    snap = svc.snapshot_sync("M15")
    assert snap.ctx.tf("M1").close_time(-1) <= now
    assert int(snap.ctx.tf("M1").time[-1]) == last_open - 60
    for tf, b in snap.ctx.bars.items():
        assert b.close_time(-1) <= now, tf
    stale = MarketDataService(StaticProvider(m1, now, tick_age=4000), "XAUUSD", 180)
    with pytest.raises(DataUnavailable, match="stale"):
        stale.snapshot_sync("M15")


def test_bridge_provider_with_mock_transport():
    def handler(req: httpx.Request):
        if req.headers.get("X-Bridge-Token") != "tok":
            return httpx.Response(401)
        if req.url.path == "/tick":
            return httpx.Response(200, json={"time": 1700000000, "bid": 2000.1, "ask": 2000.4})
        if req.url.path == "/bars":
            return httpx.Response(200, json={"bars": [
                {"time": 1700000000, "open": 1, "high": 2, "low": 0.5, "close": 1.5, "tick_volume": 3, "spread": 0.3}]})
        return httpx.Response(200, json={"connected": True})
    client = httpx.Client(transport=httpx.MockTransport(handler), headers={"X-Bridge-Token": "tok"})
    p = MT5BridgeProvider("http://bridge", client=client)
    assert p.connect()
    assert p.get_tick().ask == 2000.4
    df = p.get_bars("M15", 1)
    assert df.index[0].timestamp() == 1700000000 and df["close"].iloc[0] == 1.5


def test_bridge_provider_unavailable(monkeypatch):
    monkeypatch.setattr(time, "sleep", lambda s: None)
    client = httpx.Client(transport=httpx.MockTransport(lambda r: httpx.Response(503, text="down")))
    p = MT5BridgeProvider("http://bridge", client=client, retries=2)
    with pytest.raises(DataUnavailable):
        p.get_tick()
