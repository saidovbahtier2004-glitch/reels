"""Entry / Stop-Loss / Take-Profit planner.

Stop loss is NEVER an arbitrary small number. It is placed:
  1. behind market structure (confirmed swing points) or behind the liquidity sweep extreme,
  2. with an ATR-scaled buffer (volatility adaptive),
  3. with the broker spread added on the side where the stop is triggered (SELL stops
     trigger on ASK), and commission + slippage included in the risk used for R:R.
The TIGHTEST structural level that is still outside market noise (>= min distance) is
used -> small SL, but not one that random noise would hit. Too wide -> signal rejected.
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from app.core.context import MarketContext
from app.core.models import Direction, StrategyResult, TradePlan


@dataclass
class SLTPConfig:
    min_sl_atr: float = 0.6        # SL closer than 0.6 x ATR(M15) = noise -> not allowed
    max_sl_atr: float = 2.5        # SL wider than 2.5 x ATR -> reject signal
    min_sl_usd: float = 1.5        # absolute floor ($ per oz)
    max_sl_usd: float = 15.0       # absolute cap ($ per oz)
    min_spread_multiple: float = 4.0  # SL must be >= 4 x spread
    atr_buffer: float = 0.10       # buffer behind structure, in ATR
    min_rr: float = 2.0
    tp_r: tuple[float, float, float] = (2.0, 3.0, 4.5)
    blocking_level_r: float = 1.0  # opposing untaken liquidity closer than this (in R) -> reject
    limit_entry: bool = True
    limit_expiry_bars: int = 4
    commission_per_lot: float = 7.0
    contract_size: float = 100.0
    slippage: float = 0.05


@dataclass
class PlanResult:
    plan: TradePlan | None
    reason: str


def _zone(agreeing: list[StrategyResult]) -> tuple[float, float] | None:
    zs = [r.entry_zone for r in agreeing if r.entry_zone]
    if not zs:
        return None
    return float(np.median([z[0] for z in zs])), float(np.median([z[1] for z in zs]))


class SLTPPlanner:
    def __init__(self, cfg: SLTPConfig | None = None):
        self.cfg = cfg or SLTPConfig()

    def cost_per_unit(self) -> float:
        """Commission + slippage expressed in price units ($/oz)."""
        c = self.cfg
        return c.commission_per_lot / c.contract_size + 2 * c.slippage

    def plan(self, ctx: MarketContext, d: Direction, agreeing: list[StrategyResult]) -> PlanResult:
        c = self.cfg
        b = ctx.primary
        atr = b.last_atr(14)
        if not np.isfinite(atr) or atr <= 0:
            return PlanResult(None, "ATR unavailable")
        spread = max(ctx.spread, 0.0)
        buf = c.atr_buffer * atr
        market_entry = ctx.ask if d == Direction.BUY else ctx.bid

        # ---- entry: limit inside the agreed zone if price already left it, else market
        order_type, entry = "MARKET", market_entry
        zone = _zone(agreeing)
        if c.limit_entry and zone is not None:
            z_lo, z_hi = zone
            if d == Direction.BUY and market_entry > z_hi + 0.25 * atr and z_hi - market_entry > -1.5 * atr:
                order_type, entry = "LIMIT", z_hi + spread  # buy limit fills when ASK reaches it
            elif d == Direction.SELL and market_entry < z_lo - 0.25 * atr and market_entry - z_lo > -1.5 * atr:
                order_type, entry = "LIMIT", z_lo
        if zone is None:
            zone = (entry - 0.15 * atr, entry + 0.15 * atr)

        # ---- stop-loss candidates from structure / liquidity / strategy suggestions
        cands: list[tuple[float, str]] = []
        n = len(b)
        for k in (2, 3, 5):
            sh, sl = b.swings(k)
            if d == Direction.BUY:
                cands += [(float(b.low[i]), f"swing low k{k}") for i in sl[-6:] if n - i <= 80]
            else:
                cands += [(float(b.high[i]), f"swing high k{k}") for i in sh[-6:] if n - i <= 80]
        if d == Direction.BUY:
            cands.append((float(b.low[-3:].min()), "liquidity sweep / recent low"))
            cands += [(r.stop_loss, f"{r.name} SL") for r in agreeing if r.stop_loss]
        else:
            cands.append((float(b.high[-3:].max()), "liquidity sweep / recent high"))
            cands += [(r.stop_loss, f"{r.name} SL") for r in agreeing if r.stop_loss]

        min_d = max(c.min_sl_atr * atr, c.min_sl_usd, c.min_spread_multiple * spread)
        max_d = min(c.max_sl_atr * atr, c.max_sl_usd)
        if min_d > max_d:
            return PlanResult(None, f"volatility/spread too high: min SL {min_d:.2f} > max SL {max_d:.2f}")
        options = []
        for lvl, why in cands:
            if d == Direction.BUY:
                sl_px = lvl - buf
                dist = entry - sl_px
            else:
                sl_px = lvl + buf + spread  # sell stop triggers on ASK
                dist = sl_px - entry
            if dist <= 0:
                continue
            options.append((dist, sl_px, why))
        valid = sorted([o for o in options if min_d <= o[0] <= max_d])
        if not valid:
            if options and min(o[0] for o in options) > max_d:
                return PlanResult(None, f"structural SL too wide (> {max_d:.2f}); signal cancelled")
            return PlanResult(None, f"no structural SL between {min_d:.2f} and {max_d:.2f}")
        dist, sl_px, why = valid[0]

        # ---- take profits (cost adjusted R multiples)
        cost = self.cost_per_unit()
        risk = dist + cost
        sgn = 1 if d == Direction.BUY else -1

        def tp_at(r_mult: float) -> float:
            # reward after costs must equal r_mult * risk
            return entry + sgn * (r_mult * risk + cost)

        tps = [tp_at(r) for r in c.tp_r]
        if (abs(tps[0] - entry) - cost) / risk + 1e-9 < c.min_rr:
            return PlanResult(None, "R:R below minimum")

        # ---- opposing liquidity directly in the way?
        h1 = ctx.tf("H1")
        blockers = []
        for bars in (b, h1):
            if bars is None or len(bars) < 20:
                continue
            sh, sl = bars.swings(3)
            if d == Direction.BUY:
                lv = [float(bars.high[i]) for i in sh[-8:] if bars.high[i] > entry
                      and bars.high[i + 1:].max(initial=-1e18) < bars.high[i]]
            else:
                lv = [float(bars.low[i]) for i in sl[-8:] if bars.low[i] < entry
                      and bars.low[i + 1:].min(initial=1e18) > bars.low[i]]
            blockers += lv
        if blockers:
            nearest = min(blockers, key=lambda x: abs(x - entry))
            if abs(nearest - entry) < c.blocking_level_r * risk:
                return PlanResult(None, f"opposing liquidity at {nearest:.2f} is closer than {c.blocking_level_r}R")

        rr = [round((abs(t - entry) - cost) / risk, 2) for t in tps]
        if d == Direction.BUY:
            conf = (f"{'Limit fill at ' + format(entry, '.2f') if order_type == 'LIMIT' else 'Market entry'}; "
                    f"stay valid while {b.tf} closes above {sl_px + buf:.2f}")
        else:
            conf = (f"{'Limit fill at ' + format(entry, '.2f') if order_type == 'LIMIT' else 'Market entry'}; "
                    f"stay valid while {b.tf} closes below {sl_px - buf - spread:.2f}")
        plan = TradePlan(d, order_type, round(entry, 2), (round(zone[0], 2), round(zone[1], 2)), round(sl_px, 2),
                         round(tps[0], 2), round(tps[1], 2), round(tps[2], 2), round(dist, 2),
                         rr[0], rr[1], rr[2],
                         f"{why} + {c.atr_buffer:.2f}xATR buffer{' + spread' if d == Direction.SELL else ''} "
                         f"(SL {dist:.2f} = {dist / atr:.2f}xATR, ATR {atr:.2f})", conf)
        return PlanResult(plan, "ok")
