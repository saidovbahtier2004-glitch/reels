"""Risk management: per-trade risk, daily loss limit, loss streak, open positions, lot size."""
from __future__ import annotations

import math
from dataclasses import dataclass, field


@dataclass
class RiskConfig:
    risk_per_trade_pct: float = 0.5       # allowed 0.25 .. 0.5
    max_daily_loss_pct: float = 1.5
    max_consecutive_losses: int = 3
    max_open_positions: int = 2
    min_rr: float = 2.0
    max_spread: float = 0.60              # $ ; XAUUSD spread above this -> no signal
    max_spread_to_sl: float = 0.15        # spread may be at most 15% of SL distance
    contract_size: float = 100.0
    lot_step: float = 0.01
    min_lot: float = 0.01
    max_lot: float = 50.0
    commission_per_lot: float = 7.0

    def clamp(self) -> "RiskConfig":
        self.risk_per_trade_pct = min(0.5, max(0.25, self.risk_per_trade_pct))
        return self


@dataclass
class RiskState:
    balance: float
    open_positions: int = 0
    day_pnl: float = 0.0                  # realised P/L today (account currency)
    day_start_balance: float | None = None
    consecutive_losses: int = 0
    notes: list[str] = field(default_factory=list)


@dataclass
class RiskDecision:
    allowed: bool
    lots: float
    risk_amount: float
    reasons: list[str]


class RiskManager:
    def __init__(self, cfg: RiskConfig | None = None):
        self.cfg = (cfg or RiskConfig()).clamp()

    def can_open(self, st: RiskState, spread: float, sl_distance: float, rr: float) -> list[str]:
        c = self.cfg
        reasons = []
        start = st.day_start_balance or st.balance
        if st.day_pnl <= -c.max_daily_loss_pct / 100.0 * start:
            reasons.append(f"daily loss limit {c.max_daily_loss_pct}% reached")
        if st.consecutive_losses >= c.max_consecutive_losses:
            reasons.append(f"{st.consecutive_losses} consecutive losses - paused")
        if st.open_positions >= c.max_open_positions:
            reasons.append(f"{st.open_positions} positions already open (max {c.max_open_positions})")
        if rr + 1e-9 < c.min_rr:
            reasons.append(f"R:R {rr:.2f} < {c.min_rr}")
        if spread > c.max_spread:
            reasons.append(f"spread {spread:.2f} > max {c.max_spread:.2f}")
        if sl_distance > 0 and spread / sl_distance > c.max_spread_to_sl:
            reasons.append(f"spread is {spread / sl_distance:.0%} of SL (max {c.max_spread_to_sl:.0%})")
        return reasons

    def lot_size(self, balance: float, sl_distance: float, cost_per_unit: float = 0.0) -> tuple[float, float]:
        """Lots so that a stop-out (incl. commission/slippage) loses <= risk %. Rounded DOWN."""
        c = self.cfg
        risk_amount = balance * c.risk_per_trade_pct / 100.0
        loss_per_lot = (sl_distance + cost_per_unit) * c.contract_size
        if loss_per_lot <= 0:
            return 0.0, risk_amount
        raw = risk_amount / loss_per_lot
        lots = math.floor(raw / c.lot_step + 1e-9) * c.lot_step
        lots = min(lots, c.max_lot)
        return round(lots, 2), risk_amount

    def evaluate(self, st: RiskState, spread: float, sl_distance: float, rr: float,
                 cost_per_unit: float = 0.0) -> RiskDecision:
        reasons = self.can_open(st, spread, sl_distance, rr)
        lots, amount = self.lot_size(st.balance, sl_distance, cost_per_unit)
        if lots < self.cfg.min_lot:
            reasons.append(f"balance too small: min lot {self.cfg.min_lot} would risk more than "
                           f"{self.cfg.risk_per_trade_pct}%")
        return RiskDecision(not reasons, lots, amount, reasons)
