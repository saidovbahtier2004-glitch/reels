"""Performance metrics computed from a list of closed trades."""
from __future__ import annotations

import math

import numpy as np


def compute_metrics(r_list: list[float], pnl_list: list[float] | None = None, start_balance: float = 10000.0) -> dict:
    n = len(r_list)
    if n == 0:
        return {"total_trades": 0}
    r = np.asarray(r_list, float)
    wins = r[r > 0]
    losses = r[r < 0]
    gross_w = float(wins.sum())
    gross_l = float(-losses.sum())
    pf = gross_w / gross_l if gross_l > 0 else math.inf
    # consecutive losses
    max_cl = cl = 0
    for x in r:
        cl = cl + 1 if x < 0 else 0
        max_cl = max(max_cl, cl)
    out = {
        "total_trades": n,
        "wins": int((r > 0).sum()),
        "losses": int((r < 0).sum()),
        "breakeven": int((r == 0).sum()),
        "win_rate": round(float((r > 0).mean()), 4),
        "profit_factor": round(pf, 3) if math.isfinite(pf) else None,
        "expectancy_r": round(float(r.mean()), 4),
        "avg_win_r": round(float(wins.mean()), 3) if len(wins) else 0.0,
        "avg_loss_r": round(float(losses.mean()), 3) if len(losses) else 0.0,
        "avg_rr_realised": round(float(wins.mean() / -losses.mean()), 3) if len(wins) and len(losses) else None,
        "net_r": round(float(r.sum()), 3),
        "max_consecutive_losses": max_cl,
    }
    if pnl_list is not None:
        p = np.asarray(pnl_list, float)
        eq = start_balance + np.cumsum(p)
        peak = np.maximum.accumulate(np.concatenate(([start_balance], eq)))[1:]
        dd = (eq - peak) / peak
        out.update({
            "net_profit": round(float(p.sum()), 2),
            "return_pct": round(float(p.sum()) / start_balance * 100, 2),
            "max_drawdown_pct": round(float(-dd.min()) * 100, 2),
            "final_balance": round(float(eq[-1]), 2),
        })
    return out
