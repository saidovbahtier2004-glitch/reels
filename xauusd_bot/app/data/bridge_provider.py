"""Provider that reads MT5 data over HTTP from mt5_bridge/server.py (running on Windows)."""
from __future__ import annotations

import logging
import time

import httpx
import pandas as pd

from .base import DataProvider, DataUnavailable, Tick

log = logging.getLogger(__name__)


class MT5BridgeProvider(DataProvider):
    name = "mt5_bridge"

    def __init__(self, url: str, token: str | None = None, timeout: float = 10.0, retries: int = 4,
                 client: httpx.Client | None = None):
        self.url = url.rstrip("/")
        self.retries = retries
        headers = {"X-Bridge-Token": token} if token else {}
        self.client = client or httpx.Client(timeout=timeout, headers=headers)
        self._ok = False

    def _get(self, path: str, **params):
        delay = 1.0
        err = None
        for attempt in range(1, self.retries + 1):
            try:
                r = self.client.get(f"{self.url}{path}", params=params)
                if r.status_code == 200:
                    self._ok = True
                    return r.json()
                err = f"HTTP {r.status_code}: {r.text[:200]}"
            except httpx.HTTPError as e:
                err = str(e)
            self._ok = False
            log.warning("bridge %s failed (%d/%d): %s", path, attempt, self.retries, err)
            if attempt < self.retries:
                time.sleep(delay)
                delay = min(delay * 2, 20)
        raise DataUnavailable(f"MT5 bridge unavailable: {err}")

    def connect(self) -> bool:
        try:
            return bool(self._get("/health").get("connected"))
        except DataUnavailable:
            return False

    def is_connected(self) -> bool:
        return self._ok

    def get_bars(self, tf: str, count: int) -> pd.DataFrame:
        js = self._get("/bars", tf=tf, count=count)
        if not js.get("bars"):
            raise DataUnavailable("bridge returned no bars")
        df = pd.DataFrame(js["bars"])
        df.index = pd.to_datetime(df.pop("time"), unit="s", utc=True)
        df.index.name = "time"
        return df[["open", "high", "low", "close", "tick_volume", "spread"]].astype(float)

    def get_tick(self) -> Tick:
        js = self._get("/tick")
        return Tick(int(js["time"]), float(js["bid"]), float(js["ask"]))

    def symbol_info(self) -> dict:
        return self._get("/symbol")
