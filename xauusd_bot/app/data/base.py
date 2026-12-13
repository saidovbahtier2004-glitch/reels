"""Market data provider interface."""
from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass

import pandas as pd


class DataUnavailable(Exception):
    """Raised when real data cannot be obtained - callers must NOT fall back to guesses."""


@dataclass
class Tick:
    time: int        # unix seconds UTC
    bid: float
    ask: float

    @property
    def spread(self) -> float:
        return self.ask - self.bid


class DataProvider(ABC):
    name = "base"
    is_live = True   # False for historical replay

    @abstractmethod
    def connect(self) -> bool: ...

    @abstractmethod
    def is_connected(self) -> bool: ...

    @abstractmethod
    def get_bars(self, tf: str, count: int) -> pd.DataFrame:
        """DataFrame indexed by UTC bar OPEN time with open, high, low, close, tick_volume, spread.
        May include the currently forming candle - MarketDataService removes it."""

    @abstractmethod
    def get_tick(self) -> Tick: ...

    def symbol_info(self) -> dict:
        return {}

    def now(self) -> int:
        import time
        return int(time.time())

    def shutdown(self) -> None:
        pass
