"""Historical REPLAY provider (development / demo without MT5).

It serves real historical candles "as of" a replay clock. Everything it produces is
historical, so the bot labels such output as REPLAY and never presents it as live.
"""
from __future__ import annotations

import pandas as pd

from app.core.bars import resample_m1

from .base import DataProvider, DataUnavailable, Tick
from .history import load_m1_csv


class CSVReplayProvider(DataProvider):
    name = "csv"
    is_live = False

    def __init__(self, path: str, start_at: str | None = None, speed: float = 1.0):
        self.path = path
        self.m1: pd.DataFrame | None = None
        self.start_at = start_at
        self.speed = speed          # replay seconds per wall second
        self._t0_wall: float | None = None
        self._t0_replay: int | None = None

    def connect(self) -> bool:
        import time
        try:
            self.m1 = load_m1_csv(self.path)
        except FileNotFoundError as e:
            raise DataUnavailable(f"history file not found: {self.path}") from e
        first = int(self.m1.index[0].timestamp())
        start = int(pd.Timestamp(self.start_at, tz="UTC").timestamp()) if self.start_at else first + 30 * 86400
        self._t0_replay = start
        self._t0_wall = time.time()
        return True

    def is_connected(self) -> bool:
        return self.m1 is not None

    def now(self) -> int:
        import time
        if self._t0_wall is None:
            self.connect()
        return int(self._t0_replay + (time.time() - self._t0_wall) * self.speed)

    def set_now(self, ts: int) -> None:
        import time
        self._t0_replay, self._t0_wall = int(ts), time.time()

    def _visible(self) -> pd.DataFrame:
        if self.m1 is None:
            self.connect()
        now = pd.Timestamp(self.now(), unit="s", tz="UTC")
        return self.m1[self.m1.index + pd.Timedelta(minutes=1) <= now]

    def get_bars(self, tf: str, count: int) -> pd.DataFrame:
        v = self._visible()
        if v.empty:
            raise DataUnavailable("no replay data before replay clock")
        need = {"M1": 1, "M5": 5, "M15": 15, "M30": 30, "H1": 60, "H4": 240, "D1": 1440}[tf]
        v = v.iloc[-(count * need + need * 2):]
        return resample_m1(v, tf).iloc[-count:]

    def get_tick(self) -> Tick:
        v = self._visible()
        if v.empty:
            raise DataUnavailable("no replay data")
        last = v.iloc[-1]
        t = int(v.index[-1].timestamp()) + 60
        spr = float(last.get("spread", 0.3))
        return Tick(t, float(last["close"]), float(last["close"]) + spr)

    def symbol_info(self) -> dict:
        return {"point": 0.001, "digits": 3, "contract_size": 100.0, "volume_min": 0.01, "volume_step": 0.01}
