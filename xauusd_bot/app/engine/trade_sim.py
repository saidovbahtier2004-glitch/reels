"""Trade outcome simulation on M1 bid candles + real spread (used by backtest AND the
paper-trading tracker so both apply identical rules).

Rules (conservative):
* BUY fills at ASK, its SL/TP trigger on BID. SELL fills at BID, SL/TP trigger on ASK
  (ASK = bid + spread of that minute).
* If one M1 candle touches both SL and a TP, the SL is assumed to have been hit first.
* Partial exits: TP1 closes `p1` of the position and moves SL to break-even (+costs),
  TP2 closes `p2`, TP3 closes the rest. Limit orders expire if not filled in time.
"""
from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np


@dataclass
class SimTrade:
    direction: int                 # +1 buy / -1 sell
    order_type: str                # MARKET | LIMIT
    entry: float
    sl: float
    tps: tuple[float, float, float]
    cost: float                    # commission + slippage per unit ($/oz) for the full position
    splits: tuple[float, float, float] = (0.5, 0.3, 0.2)
    move_be: bool = True
    expiry_s: int = 3600
    max_hold_s: int = 3 * 86400
    market_fill: str = "next_open"   # next_open (backtest) | entry (live tracker: published price)


@dataclass
class SimResult:
    status: str                    # EXPIRED | OPEN | CLOSED
    filled_at: int | None = None
    fill_price: float | None = None
    exit_at: int | None = None
    r_multiple: float = 0.0
    pnl_per_unit: float = 0.0      # $/oz on full position, after costs
    events: list[tuple[int, str, float]] = field(default_factory=list)  # (time, event, price)
    hit: str = ""                  # SL | BE | TP1 | TP2 | TP3 | TIMEOUT


def simulate(t: SimTrade, time: np.ndarray, high: np.ndarray, low: np.ndarray, open_: np.ndarray,
             close: np.ndarray, spread: np.ndarray, start: int, now_limit: int | None = None) -> SimResult:
    """Simulate from M1 index `start` (first minute AFTER the decision). `now_limit` stops the
    simulation at that unix time (for live tracking) and returns OPEN if unresolved."""
    d = t.direction
    n = len(time)
    spr = np.nan_to_num(spread, nan=0.3)
    i = start
    res = SimResult("EXPIRED")
    # -------- fill
    if t.order_type == "MARKET":
        if i >= n:
            return SimResult("OPEN")
        fill = t.entry if t.market_fill == "entry" else open_[i] + (spr[i] if d == 1 else 0.0)
        res.filled_at, res.fill_price = int(time[i]), float(fill)
    else:
        end_t = time[i] + t.expiry_s if i < n else 0
        while i < n and time[i] < end_t:
            if now_limit is not None and time[i] >= now_limit:
                return SimResult("OPEN")
            if (d == 1 and low[i] + spr[i] <= t.entry) or (d == -1 and high[i] >= t.entry):
                res.filled_at, res.fill_price = int(time[i]), float(t.entry)
                break
            i += 1
        if res.filled_at is None:
            # loop left because the expiry passed -> EXPIRED; because data ended -> still pending
            return SimResult("EXPIRED") if i < n else SimResult("OPEN")
    entry = res.fill_price
    res.events.append((res.filled_at, "FILLED", entry))
    sl = t.sl
    risk = abs(entry - sl) + t.cost
    remaining = 1.0
    realised = 0.0
    next_tp = 0
    deadline = res.filled_at + t.max_hold_s
    first = True
    while i < n:
        if now_limit is not None and time[i] >= now_limit:
            res.status = "OPEN"
            res.r_multiple = realised / risk
            return res
        ask_hi, ask_lo = high[i] + spr[i], low[i] + spr[i]
        if d == 1:
            sl_hit = low[i] <= sl
            tp_hit = high[i] >= t.tps[next_tp]
        else:
            sl_hit = ask_hi >= sl
            tp_hit = ask_lo <= t.tps[next_tp]
        if first and t.order_type == "LIMIT":
            # in the fill candle we cannot know the order of events: SL only
            tp_hit = False
        first = False
        if sl_hit:
            px = sl
            realised += remaining * d * (px - entry)
            remaining = 0.0
            res.hit = "SL" if next_tp == 0 else "BE"
            res.events.append((int(time[i]), res.hit, float(px)))
            res.exit_at = int(time[i])
            break
        while tp_hit and next_tp < 3:
            px = t.tps[next_tp]
            part = t.splits[next_tp] if next_tp < 2 else remaining
            realised += part * d * (px - entry)
            remaining -= part
            res.events.append((int(time[i]), f"TP{next_tp + 1}", float(px)))
            res.hit = f"TP{next_tp + 1}"
            if next_tp == 0 and t.move_be:
                sl = entry + d * t.cost  # break-even including costs
            next_tp += 1
            if next_tp < 3:
                tp_hit = (high[i] >= t.tps[next_tp]) if d == 1 else (ask_lo <= t.tps[next_tp])
        if remaining <= 1e-9:
            res.exit_at = int(time[i])
            break
        if time[i] >= deadline:
            px = close[i] if d == 1 else close[i] + spr[i]
            realised += remaining * d * (px - entry)
            remaining = 0.0
            res.hit = res.hit + "+TIMEOUT" if res.hit else "TIMEOUT"
            res.events.append((int(time[i]), "TIMEOUT", float(px)))
            res.exit_at = int(time[i])
            break
        i += 1
    if remaining > 1e-9:  # ran out of data
        res.status = "OPEN"
        res.r_multiple = realised / risk
        return res
    res.status = "CLOSED"
    res.pnl_per_unit = realised - t.cost
    res.r_multiple = res.pnl_per_unit / risk
    return res
