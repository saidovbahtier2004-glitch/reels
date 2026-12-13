"""CLI: full backtest report (strategy comparison, in-sample / out-of-sample, walk-forward).

    python -m app.backtest.run --data data/XAUUSD_M1.csv.gz --tf M15 --split 2026-01-01
"""
from __future__ import annotations

import argparse
import json
import logging
import os

import numpy as np
import pandas as pd

from app.backtest.engine import Backtester, BTConfig
from app.backtest.metrics import compute_metrics
from app.config import get_settings
from app.data.history import build_roots, load_m1_csv
from app.engine.consensus import ConsensusConfig
from app.engine.stats import StatsStore

log = logging.getLogger("backtest")


def fmt(v):
    if v is None:
        return "-"
    if isinstance(v, float):
        return f"{v:.3f}" if abs(v) < 10 else f"{v:.1f}"
    return str(v)


def metrics_table(rows: list[tuple[str, dict]]) -> str:
    cols = ["total_trades", "win_rate", "profit_factor", "expectancy_r", "avg_rr_realised", "net_r",
            "max_consecutive_losses", "net_profit", "return_pct", "max_drawdown_pct"]
    out = "| period | " + " | ".join(cols) + " |\n|" + "---|" * (len(cols) + 1) + "\n"
    for name, m in rows:
        out += f"| {name} | " + " | ".join(fmt(m.get(c)) for c in cols) + " |\n"
    return out


def main() -> int:
    s = get_settings()
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", default=s.csv_m1_path)
    ap.add_argument("--tf", default="M15", choices=["M5", "M15"])
    ap.add_argument("--start", default=None)
    ap.add_argument("--end", default=None)
    ap.add_argument("--split", default="2026-01-01", help="in-sample / out-of-sample boundary")
    ap.add_argument("--train-months", type=int, default=6)
    ap.add_argument("--test-months", type=int, default=2)
    ap.add_argument("--min-score", type=float, default=80.0)
    ap.add_argument("--min-groups", type=int, default=4)
    ap.add_argument("--out", default="reports")
    ap.add_argument("--save-stats", default=s.strategy_stats_path)
    ap.add_argument("--cache", default="data/cache")
    a = ap.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")

    m1 = load_m1_csv(a.data, a.start, a.end)
    log.info("M1 bars: %d  %s -> %s", len(m1), m1.index[0], m1.index[-1])
    roots = build_roots(m1)
    bt = Backtester(roots, BTConfig(primary_tf=a.tf, commission_per_lot=s.commission_per_lot,
                                    contract_size=s.contract_size, slippage=s.slippage,
                                    start_balance=s.paper_balance))
    m = bt.precompute(a.cache)
    ccfg = ConsensusConfig(min_score=a.min_score, min_groups=a.min_groups)
    first = pd.Timestamp(int(m.t[0]), unit="s", tz="UTC")
    last = pd.Timestamp(int(m.t[-1]), unit="s", tz="UTC")
    all_rows = np.arange(len(m.t))
    is_rows = bt.rows_between(m, str(first.date()), a.split)
    oos_rows = bt.rows_between(m, a.split, str((last + pd.Timedelta(days=1)).date()))

    # ---- strategy comparison (each strategy alone, real costs)
    log.info("evaluating strategies standalone (IS / OOS)...")
    tr_is = bt.strategy_trades(m, is_rows)
    tr_oos = bt.strategy_trades(m, oos_rows)
    comp = []
    for j, k in enumerate(m.keys):
        mi, mo = compute_metrics(tr_is[k]), compute_metrics(tr_oos[k])
        comp.append({"key": k, "name": m.names[j], "group": m.groups[j], "in_sample": mi, "out_of_sample": mo})

    # ---- system: in-sample (weights from IS) and out-of-sample (weights from IS only)
    log.info("running system IS / OOS ...")
    is_stats = bt.strategy_stats(m, is_rows)
    sys_is = bt.run_system(m, is_rows, is_stats, ccfg)
    sys_oos = bt.run_system(m, oos_rows, is_stats, ccfg)
    log.info("walk-forward ...")
    wf = bt.walk_forward(m, a.train_months, a.test_months, ccfg=ccfg)
    rnd = bt.random_baseline(m, all_rows, 3000)

    # sensitivity (NOT the production settings): how many trades with looser thresholds
    sens = {}
    for sc, g in ((70, 3), (75, 4), (80, 4), (85, 5)):
        r = bt.run_system(m, oos_rows, is_stats, ConsensusConfig(min_score=sc, min_groups=g))
        sens[f"score>={sc},groups>={g}"] = r["metrics"]

    # ---- stats for the live bot: all available history
    full_stats = bt.strategy_stats(m, all_rows)
    wfm = wf["oos_metrics"]
    full_stats.meta = {"period": f"{first.date()}..{last.date()}", "timeframe": a.tf,
                       "decision_points": int(len(m.t)), "source": os.path.basename(a.data),
                       "system_walk_forward": {k: wfm.get(k) for k in (
                           "total_trades", "win_rate", "profit_factor", "expectancy_r", "max_drawdown_pct",
                           "max_consecutive_losses")}}
    full_stats.save(a.save_stats)

    os.makedirs(a.out, exist_ok=True)
    rep = {
        "data": {"bars_m1": len(m1), "from": str(m1.index[0]), "to": str(m1.index[-1]), "timeframe": a.tf,
                 "split": a.split, "spread_mean": round(float(m1["spread"].mean()), 4),
                 "spread_median": round(float(m1["spread"].median()), 4)},
        "costs": {"commission_per_lot": s.commission_per_lot, "slippage_per_fill": s.slippage,
                  "spread": "real per-minute spread from tick data"},
        "consensus": {"min_score": a.min_score, "min_groups": a.min_groups},
        "strategies": comp,
        "system_in_sample": {k: v for k, v in sys_is.items() if k != "trades"},
        "system_out_of_sample": {k: v for k, v in sys_oos.items() if k != "trades"},
        "walk_forward": {"folds": wf["folds"], "oos_metrics": wf["oos_metrics"]},
        "sensitivity_oos": sens,
        "random_baseline": rnd,
        "trades_out_of_sample": sys_oos["trades"],
        "trades_walk_forward": wf["trades"],
    }
    jp = os.path.join(a.out, f"backtest_{a.tf}.json")
    with open(jp, "w", encoding="utf-8") as f:
        json.dump(rep, f, indent=2, default=str)

    md = [f"# XAUUSD backtest - {a.tf}\n",
          f"Data: {len(m1):,} real M1 bars (Dukascopy ticks -> bid candles), {m1.index[0]} -> {m1.index[-1]}. "
          f"Mean spread {rep['data']['spread_mean']}. Commission ${s.commission_per_lot}/lot, slippage {s.slippage}/fill.\n",
          f"Consensus: score >= {a.min_score}, groups >= {a.min_groups}. Split IS/OOS at {a.split}.\n",
          "## Full system\n",
          metrics_table([("in-sample", sys_is["metrics"]), ("out-of-sample", sys_oos["metrics"]),
                         ("walk-forward OOS", wf["oos_metrics"])]),
          f"\nConsensus candidates (OOS): {sys_oos['consensus_signals']}; rejected (OOS): {sys_oos['rejected']}\n",
          f"\nRandom-entry baseline (same costs, SL 1.5xATR, 2R): {rnd['total_trades']} trades, "
          f"win {rnd['win_rate']:.1%}, PF {rnd['profit_factor']}, expectancy {rnd['expectancy_r']:+.3f} R\n",
          "\n## Walk-forward folds\n",
          metrics_table([(f["test"], f["metrics"]) for f in wf["folds"]]),
          "\n## Sensitivity (OOS, IS weights)\n",
          metrics_table(list(sens.items())),
          "\n## Strategies standalone (market entry, structural SL, 2R target, real costs)\n",
          "| strategy | group | IS trades | IS win% | IS PF | IS exp R | OOS trades | OOS win% | OOS PF | OOS exp R |\n"
          "|---|---|---|---|---|---|---|---|---|---|\n"]
    for c in sorted(comp, key=lambda x: -(x["out_of_sample"].get("expectancy_r") or -9)):
        mi, mo = c["in_sample"], c["out_of_sample"]
        md.append(f"| {c['name']} | {c['group']} | {mi.get('total_trades', 0)} | {fmt(mi.get('win_rate'))} | "
                  f"{fmt(mi.get('profit_factor'))} | {fmt(mi.get('expectancy_r'))} | {mo.get('total_trades', 0)} | "
                  f"{fmt(mo.get('win_rate'))} | {fmt(mo.get('profit_factor'))} | {fmt(mo.get('expectancy_r'))} |\n")
    mp = os.path.join(a.out, f"backtest_{a.tf}.md")
    with open(mp, "w", encoding="utf-8") as f:
        f.write("".join(md))
    print("".join(md))
    print(f"\nsaved {jp}, {mp}, stats -> {a.save_stats}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
