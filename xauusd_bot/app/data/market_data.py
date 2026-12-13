"""MarketDataService: fetch all timeframes, validate freshness, drop forming candles."""
from __future__ import annotations

import asyncio
import logging
from dataclasses import dataclass

from app.core.bars import ALL_TFS, TF_SECONDS, Bars
from app.core.context import MarketContext, build_context

from .base import DataProvider, DataUnavailable, Tick

log = logging.getLogger(__name__)

BAR_COUNTS = {"M1": 1500, "M5": 1500, "M15": 1000, "M30": 800, "H1": 700, "H4": 500, "D1": 300}


@dataclass
class Snapshot:
    ctx: MarketContext
    tick: Tick
    roots: dict[str, Bars]
    provider: str
    is_live: bool


class MarketDataService:
    def __init__(self, provider: DataProvider, symbol: str, max_age_s: int = 180):
        self.p = provider
        self.symbol = symbol
        self.max_age_s = max_age_s
        self.last_error: str | None = None
        self.last_ok: int | None = None

    def snapshot_sync(self, primary_tf: str = "M15", tfs=ALL_TFS) -> Snapshot:
        try:
            tick = self.p.get_tick()
            now = self.p.now()
            age = now - tick.time
            if age > self.max_age_s:
                raise DataUnavailable(f"stale price: last tick {age}s old (market closed or feed down)")
            if tick.ask < tick.bid:
                raise DataUnavailable("invalid quote (ask < bid)")
            roots = {}
            for tf in tfs:
                df = self.p.get_bars(tf, BAR_COUNTS[tf])
                b = Bars.from_df(tf, df)
                n = b.closed_count(now)          # forming candle removed here
                if n == 0:
                    raise DataUnavailable(f"no closed {tf} candles")
                roots[tf] = Bars.from_df(tf, df.iloc[:n])
            # the latest closed primary candle must be the one that just closed
            p = roots[primary_tf]
            lag = now - p.close_time(-1)
            if lag > TF_SECONDS[primary_tf] + self.max_age_s:
                raise DataUnavailable(f"{primary_tf} candles are stale ({lag}s since last close)")
            ctx = build_context(self.symbol, now, roots, tick.bid, tick.ask, primary_tf)
            self.last_error = None
            self.last_ok = now
            return Snapshot(ctx, tick, roots, self.p.name, self.p.is_live)
        except DataUnavailable as e:
            self.last_error = str(e)
            raise

    async def snapshot(self, primary_tf: str = "M15") -> Snapshot:
        return await asyncio.to_thread(self.snapshot_sync, primary_tf)

    async def tick(self) -> Tick:
        return await asyncio.to_thread(self.p.get_tick)


def make_provider(settings) -> DataProvider:
    if settings.data_provider == "mt5":
        from .mt5_provider import MT5Provider
        return MT5Provider(settings.mt5_symbol, settings.mt5_login, settings.mt5_password, settings.mt5_server,
                           settings.mt5_path, settings.mt5_server_utc_offset_hours)
    if settings.data_provider == "mt5_bridge":
        from .bridge_provider import MT5BridgeProvider
        return MT5BridgeProvider(settings.mt5_bridge_url, settings.mt5_bridge_token)
    if settings.data_provider == "csv":
        from .csv_provider import CSVReplayProvider
        return CSVReplayProvider(settings.csv_m1_path, settings.csv_replay_start, settings.csv_replay_speed)
    raise ValueError(f"unknown DATA_PROVIDER {settings.data_provider}")
