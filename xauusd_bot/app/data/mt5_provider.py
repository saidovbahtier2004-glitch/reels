"""MetaTrader 5 data provider (READ ONLY - this project never sends orders).

The official `MetaTrader5` Python package works only on Windows, next to an installed and
logged-in MT5 terminal. On Linux/Docker use the bridge (mt5_bridge/server.py on Windows +
DATA_PROVIDER=mt5_bridge).
"""
from __future__ import annotations

import logging
import threading
import time
from typing import Any

import numpy as np
import pandas as pd

from .base import DataProvider, DataUnavailable, Tick

log = logging.getLogger(__name__)

TF_MAP_NAMES = {"M1": "TIMEFRAME_M1", "M5": "TIMEFRAME_M5", "M15": "TIMEFRAME_M15", "M30": "TIMEFRAME_M30",
                "H1": "TIMEFRAME_H1", "H4": "TIMEFRAME_H4", "D1": "TIMEFRAME_D1"}


def rates_to_df(rates: Any, point: float, offset_s: int) -> pd.DataFrame:
    """Convert MT5 copy_rates structured array to the standard frame (times -> UTC)."""
    if rates is None or len(rates) == 0:
        raise DataUnavailable("MT5 returned no bars")
    arr = np.asarray(rates)
    t = arr["time"].astype(np.int64) - offset_s
    df = pd.DataFrame({
        "open": arr["open"].astype(float), "high": arr["high"].astype(float), "low": arr["low"].astype(float),
        "close": arr["close"].astype(float), "tick_volume": arr["tick_volume"].astype(float),
        "spread": arr["spread"].astype(float) * point,
    }, index=pd.to_datetime(t, unit="s", utc=True))
    df.index.name = "time"
    return df


class MT5Provider(DataProvider):
    name = "mt5"

    def __init__(self, symbol: str = "XAUUSD", login: int | None = None, password: str | None = None,
                 server: str | None = None, path: str | None = None, utc_offset_hours: float | None = None,
                 max_retries: int = 5, mt5_module: Any = None):
        self.symbol = symbol
        self.login, self.password, self.server, self.path = login, password, server, path
        self._fixed_offset = utc_offset_hours
        self._offset_s: int | None = None if utc_offset_hours is None else int(utc_offset_hours * 3600)
        self.max_retries = max_retries
        self._mt5 = mt5_module
        self._connected = False
        self._lock = threading.RLock()
        self._point = 0.01

    # ------------------------------------------------------------------ connection
    def _lib(self):
        if self._mt5 is None:
            try:
                import MetaTrader5 as mt5  # type: ignore
            except ImportError as e:  # pragma: no cover - depends on platform
                raise DataUnavailable("MetaTrader5 package not installed (Windows only). "
                                      "Use DATA_PROVIDER=mt5_bridge on Linux/Docker.") from e
            self._mt5 = mt5
        return self._mt5

    def connect(self) -> bool:
        with self._lock:
            mt5 = self._lib()
            kw = {}
            if self.path:
                kw["path"] = self.path
            if self.login:
                kw.update(login=int(self.login), password=self.password or "", server=self.server or "")
            if not mt5.initialize(**kw):
                log.error("MT5 initialize failed: %s", mt5.last_error())
                self._connected = False
                return False
            if not mt5.symbol_select(self.symbol, True):
                log.error("MT5 symbol_select(%s) failed: %s", self.symbol, mt5.last_error())
                self._connected = False
                return False
            info = mt5.symbol_info(self.symbol)
            if info is not None:
                self._point = float(info.point)
            self._connected = True
            self._detect_offset()
            acc = mt5.account_info()
            log.info("MT5 connected: %s, server=%s, trade_mode=%s, utc_offset=%ss",
                     self.symbol, getattr(acc, "server", "?"), getattr(acc, "trade_mode", "?"), self._offset_s)
            return True

    def _detect_offset(self) -> None:
        if self._fixed_offset is not None:
            return
        tick = self._lib().symbol_info_tick(self.symbol)
        if tick is None:
            self._offset_s = 0
            return
        # server time is shown as if it were UTC: offset = server - utc, rounded to 30 min
        diff = int(tick.time) - int(time.time())
        self._offset_s = int(round(diff / 1800.0)) * 1800
        if abs(diff - self._offset_s) > 600:
            log.warning("last tick is %ss old - offset detection may be inaccurate (market closed?)",
                        diff - self._offset_s)

    def is_connected(self) -> bool:
        if not self._connected:
            return False
        try:
            return self._lib().terminal_info() is not None
        except Exception:
            return False

    def _call(self, fn_name: str, *args):
        """Call an MT5 function with automatic reconnect + exponential backoff."""
        delay = 1.0
        last_err = None
        for attempt in range(1, self.max_retries + 1):
            with self._lock:
                if not self._connected and not self.connect():
                    last_err = self._lib().last_error()
                else:
                    res = getattr(self._lib(), fn_name)(*args)
                    if res is not None:
                        return res
                    last_err = self._lib().last_error()
                    self._connected = self._lib().terminal_info() is not None and self._connected
            log.warning("MT5 %s failed (attempt %d/%d): %s", fn_name, attempt, self.max_retries, last_err)
            if attempt < self.max_retries:
                time.sleep(delay)
                delay = min(delay * 2, 30)
                self._connected = False
        raise DataUnavailable(f"MT5 {fn_name} failed after {self.max_retries} attempts: {last_err}")

    # ------------------------------------------------------------------ data
    def get_bars(self, tf: str, count: int) -> pd.DataFrame:
        mt5 = self._lib()
        rates = self._call("copy_rates_from_pos", self.symbol, getattr(mt5, TF_MAP_NAMES[tf]), 0, int(count))
        return rates_to_df(rates, self._point, self._offset_s or 0)

    def get_tick(self) -> Tick:
        t = self._call("symbol_info_tick", self.symbol)
        ts = int(getattr(t, "time_msc", 0) // 1000 or t.time) - (self._offset_s or 0)
        if t.bid <= 0 or t.ask <= 0:
            raise DataUnavailable("invalid tick (bid/ask <= 0)")
        return Tick(ts, float(t.bid), float(t.ask))

    def symbol_info(self) -> dict:
        i = self._call("symbol_info", self.symbol)
        return {"point": i.point, "digits": i.digits, "contract_size": i.trade_contract_size,
                "volume_min": i.volume_min, "volume_step": i.volume_step, "volume_max": i.volume_max,
                "spread_points": i.spread}

    def shutdown(self) -> None:
        with self._lock:
            if self._mt5 is not None:
                try:
                    self._mt5.shutdown()
                except Exception:
                    pass
            self._connected = False
