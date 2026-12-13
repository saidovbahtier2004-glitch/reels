"""Historical reliability statistics per strategy (produced by the backtester).

weight      - how much a strategy's vote counts inside its group (0.3 .. 2.0)
reliability - 0..1 reliability score used in the consensus score
Both are SHRUNK toward neutral when the sample is small, so a strategy with 12 lucky
trades cannot dominate (overfitting protection).
"""
from __future__ import annotations

import json
import os
from dataclasses import dataclass

SHRINK_N = 60  # trades needed for ~50% trust in the measured expectancy


@dataclass
class StrategyStats:
    trades: int = 0
    wins: int = 0
    win_rate: float = 0.0
    profit_factor: float = 0.0
    expectancy_r: float = 0.0

    @property
    def shrunk_expectancy(self) -> float:
        return self.expectancy_r * self.trades / (self.trades + SHRINK_N)

    @property
    def weight(self) -> float:
        if self.trades == 0:
            return 1.0
        return float(min(2.0, max(0.3, 1.0 + 2.0 * self.shrunk_expectancy)))

    @property
    def reliability(self) -> float:
        if self.trades == 0:
            return 0.5
        return float(min(1.0, max(0.0, 0.5 + self.shrunk_expectancy)))

    def to_dict(self) -> dict:
        return {"trades": self.trades, "wins": self.wins, "win_rate": round(self.win_rate, 4),
                "profit_factor": round(self.profit_factor, 3), "expectancy_r": round(self.expectancy_r, 4),
                "weight": round(self.weight, 3), "reliability": round(self.reliability, 3)}


class StatsStore:
    def __init__(self, stats: dict[str, StrategyStats] | None = None, meta: dict | None = None):
        self.stats = stats or {}
        self.meta = meta or {}

    def get(self, key: str) -> StrategyStats:
        return self.stats.get(key, StrategyStats())

    @classmethod
    def load(cls, path: str) -> "StatsStore":
        if not os.path.exists(path):
            return cls()
        with open(path, encoding="utf-8") as f:
            raw = json.load(f)
        st = {k: StrategyStats(v["trades"], v["wins"], v["win_rate"], v["profit_factor"], v["expectancy_r"])
              for k, v in raw.get("strategies", {}).items()}
        return cls(st, raw.get("meta", {}))

    def save(self, path: str) -> None:
        os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
        with open(path, "w", encoding="utf-8") as f:
            json.dump({"meta": self.meta, "strategies": {k: v.to_dict() for k, v in self.stats.items()}}, f, indent=2)
