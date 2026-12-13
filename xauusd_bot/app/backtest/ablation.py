"""Pre-declared robustness variants, all evaluated with the same walk-forward procedure.

The list below was fixed BEFORE looking at its results. Every variant is reported, good
or bad - picking the best of N variants on the same data is itself a form of overfitting,
so a variant only counts as an improvement if it is positive in most walk-forward folds.

    python -m app.backtest.ablation --tf M15
"""
from __future__ import annotations

import argparse
import json
import logging
import os

import numpy as np

from app.backtest.engine import Backtester, BTConfig
from app.backtest.run import metrics_table
from app.config import get_settings
from app.data.history import build_roots, load_m1_csv
from app.engine.consensus import ConsensusConfig
from app.engine.risk import RiskConfig
from app.engine.sl_tp import SLTPConfig

VARIANTS = {
    "A baseline (defaults)": {},
    "B HTF-aligned only": {"ccfg": {"require_htf_alignment": True}},
    "C London+NY session 07-17 UTC": {"session": (7, 17)},
    "D = B + C": {"ccfg": {"require_htf_alignment": True}, "session": (7, 17)},
    "E min SL 1.0xATR": {"scfg": {"min_sl_atr": 1.0}},
    "F max spread 0.80": {"rcfg": {"max_spread": 0.80}},
    "G = B + C + E + F": {"ccfg": {"require_htf_alignment": True}, "session": (7, 17),
                          "scfg": {"min_sl_atr": 1.0}, "rcfg": {"max_spread": 0.80}},
}


def main() -> int:
    s = get_settings()
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", default=s.csv_m1_path)
    ap.add_argument("--tf", default="M15")
    ap.add_argument("--out", default="reports")
    a = ap.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    roots = build_roots(load_m1_csv(a.data))
    base = dict(primary_tf=a.tf, commission_per_lot=s.commission_per_lot, contract_size=s.contract_size,
                slippage=s.slippage, start_balance=s.paper_balance)
    bt = Backtester(roots, BTConfig(**base))
    m = bt.precompute("data/cache")
    rows = np.arange(len(m.t))
    rnd = bt.random_baseline(m, rows, 3000)
    res = {}
    for name, v in VARIANTS.items():
        bt.cfg = BTConfig(**base, session_hours=v.get("session"))
        kw = {"ccfg": ConsensusConfig(**v.get("ccfg", {})), "rcfg": RiskConfig(**v.get("rcfg", {}))}
        sc = v.get("scfg", {})
        kw["scfg"] = SLTPConfig(commission_per_lot=s.commission_per_lot, contract_size=s.contract_size,
                                slippage=s.slippage, **sc)
        wf = bt.walk_forward(m, 6, 2, **kw)
        pos = sum(1 for f in wf["folds"] if (f["metrics"].get("expectancy_r") or 0) > 0)
        wf["oos_metrics"]["positive_folds"] = f"{pos}/{len(wf['folds'])}"
        res[name] = wf["oos_metrics"]
        logging.info("%s: %s", name, wf["oos_metrics"])
    md = (f"# Walk-forward robustness variants ({a.tf})\n\n"
          f"Random-entry baseline (random side, SL 1.5xATR, 2R, same costs): "
          f"{rnd['total_trades']} trades, win {rnd['win_rate']:.1%}, PF {rnd['profit_factor']}, "
          f"exp {rnd['expectancy_r']:+.3f} R\n\n" + metrics_table(list(res.items())) +
          "\n| variant | positive folds |\n|---|---|\n" +
          "".join(f"| {k} | {v['positive_folds']} |\n" for k, v in res.items()))
    os.makedirs(a.out, exist_ok=True)
    with open(os.path.join(a.out, f"ablation_{a.tf}.md"), "w", encoding="utf-8") as f:
        f.write(md)
    with open(os.path.join(a.out, f"ablation_{a.tf}.json"), "w", encoding="utf-8") as f:
        json.dump({"random_baseline": rnd, "variants": res}, f, indent=2)
    print(md)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
