"""Core data structures shared by strategies, engine, backtest and bot."""
from __future__ import annotations

from dataclasses import asdict, dataclass, field
from enum import IntEnum
from typing import Any


class Direction(IntEnum):
    SELL = -1
    NEUTRAL = 0
    BUY = 1

    @property
    def label(self) -> str:
        return {1: "BUY", -1: "SELL", 0: "NEUTRAL"}[int(self)]


# Independent analysis groups. Correlated strategies live in the same group so the
# consensus engine counts each group once instead of counting every strategy as an
# independent vote.
GROUPS = ("trend", "momentum", "structure", "zones", "volatility", "price_action")


@dataclass
class StrategyResult:
    name: str
    group: str
    direction: Direction = Direction.NEUTRAL
    strength: float = 0.0                      # 0..1
    entry: float | None = None                 # suggested entry price
    entry_zone: tuple[float, float] | None = None
    stop_loss: float | None = None
    take_profit: float | None = None
    reason: str = ""
    valid: bool = True                         # False -> not enough data / failed; excluded from consensus
    reliability: dict[str, Any] = field(default_factory=dict)  # historical stats (filled by engine)
    timeframe: str = ""

    @staticmethod
    def invalid(name: str, group: str, reason: str) -> "StrategyResult":
        return StrategyResult(name=name, group=group, valid=False, reason=reason)

    def to_dict(self) -> dict[str, Any]:
        d = asdict(self)
        d["direction"] = self.direction.label
        return d


@dataclass
class TradePlan:
    direction: Direction
    order_type: str              # MARKET | LIMIT
    entry: float
    entry_zone: tuple[float, float]
    stop_loss: float
    tp1: float
    tp2: float
    tp3: float
    sl_distance: float
    rr_tp1: float
    rr_tp2: float
    rr_tp3: float
    sl_basis: str                # explanation of where SL comes from
    confirmation_needed: str


@dataclass
class ConsensusResult:
    direction: Direction
    score: float                          # 0..100 composite quality score (NOT a probability)
    groups_confirmed: list[str]
    groups_opposed: list[str]
    strategies_confirmed: int
    strategies_opposed: int
    strategies_valid: int
    strategies_total: int
    components: dict[str, float]
    decision: str                         # SIGNAL | NO_TRADE
    reasons: list[str]                    # why NO_TRADE (or notes)
    results: list[StrategyResult]
    htf_trend: dict[str, str]
