"""Backtesting engine.

Pipeline
  1. precompute(): walk through every CLOSED primary candle, build a look-ahead-free
     MarketContext (only candles closed at that moment, on every timeframe) and store the
     20 strategy outputs in a compact matrix. Expensive, done once and cached.
  2. strategy_stats(): evaluate each strategy ON ITS OWN (market entry, its structural SL,
     fixed 2R target, real spread + commission + slippage) -> win rate / PF / expectancy.
  3. run_system(): the full bot logic (consensus -> SL/TP planner -> risk manager) with
     weights coming ONLY from a training period, trades simulated on M1 candles.
  4. walk_forward(): rolling train/test folds; every test fold uses weights learned only on
     the preceding training window (no future information).
Parameters of strategies/consensus are fixed a-priori, nothing is optimised on the test
data - the only things learned are the shrunk per-strategy weights.
"""
from __future__ import annotations

import hashlib
import re
import logging
import os
import time as _time
from dataclasses import asdict, dataclass

import numpy as np
import pandas as pd

from app.core.bars import Bars
from app.core.context import build_context
from app.core.models import Direction, StrategyResult
from app.engine.consensus import ConsensusConfig, ConsensusEngine
from app.engine.risk import RiskConfig, RiskManager, RiskState
from app.engine.sl_tp import SLTPConfig, SLTPPlanner
from app.engine.stats import StatsStore, StrategyStats
from app.engine.trade_sim import SimTrade, simulate
from app.strategies import build_strategies
from app.strategies.s20_mtf_confirmation import tf_bias

from .metrics import compute_metrics

log = logging.getLogger(__name__)


def in_session(t: int, hours: tuple[int, int]) -> bool:
    h = (t // 3600) % 24
    a, b = hours
    return a <= h < b if a <= b else (h >= a or h < b)


@dataclass
class StrategyMatrix:
    keys: list[str]
    groups: list[str]
    names: list[str]
    bar_idx: np.ndarray      # index into primary root
    t: np.ndarray            # decision time (primary candle close), unix s
    bid: np.ndarray
    ask: np.ndarray
    atr: np.ndarray
    htf: np.ndarray          # (N, 2) H4, H1 bias
    dir: np.ndarray          # (N, S) int8
    strength: np.ndarray     # (N, S) float32
    entry: np.ndarray        # (N, S)
    zlo: np.ndarray
    zhi: np.ndarray
    sl: np.ndarray
    tp: np.ndarray
    valid: np.ndarray        # (N, S) bool

    def results_at(self, i: int) -> list[StrategyResult]:
        out = []
        for j, k in enumerate(self.keys):
            if not self.valid[i, j]:
                out.append(StrategyResult.invalid(self.names[j], self.groups[j], "insufficient data"))
                continue
            z = None if np.isnan(self.zlo[i, j]) else (float(self.zlo[i, j]), float(self.zhi[i, j]))
            out.append(StrategyResult(
                self.names[j], self.groups[j], Direction(int(self.dir[i, j])), float(self.strength[i, j]),
                None if np.isnan(self.entry[i, j]) else float(self.entry[i, j]), z,
                None if np.isnan(self.sl[i, j]) else float(self.sl[i, j]),
                None if np.isnan(self.tp[i, j]) else float(self.tp[i, j]), ""))
        return out

    def save(self, path: str) -> None:
        d = {k: v for k, v in asdict(self).items() if isinstance(v, np.ndarray)}
        np.savez_compressed(path, keys=np.array(self.keys), groups=np.array(self.groups),
                            names=np.array(self.names), **d)

    @classmethod
    def load(cls, path: str) -> "StrategyMatrix":
        z = np.load(path, allow_pickle=False)
        kw = {k: z[k] for k in z.files if k not in ("keys", "groups", "names")}
        return cls(keys=list(map(str, z["keys"])), groups=list(map(str, z["groups"])),
                   names=list(map(str, z["names"])), **kw)


@dataclass
class BTConfig:
    primary_tf: str = "M15"
    warmup_bars: int = 400
    start_balance: float = 10000.0
    stale_seconds: int = 180
    cooldown_bars: int = 4
    reset_loss_streak_daily: bool = True
    commission_per_lot: float = 7.0
    contract_size: float = 100.0
    slippage: float = 0.05
    standalone_tp_r: float = 2.0
    session_hours: tuple[int, int] | None = None   # only open trades between these UTC hours


class Backtester:
    def __init__(self, roots: dict[str, Bars], cfg: BTConfig | None = None, symbol: str = "XAUUSD"):
        self.roots = roots
        self.cfg = cfg or BTConfig()
        self.symbol = symbol
        self.strategies = build_strategies()
        self.m1 = roots["M1"]
        self.primary = roots[self.cfg.primary_tf]

    # ------------------------------------------------------------------ helpers
    def _quote(self, t: int) -> tuple[float, float, bool]:
        k = self.m1.closed_count(t)
        if k == 0:
            return np.nan, np.nan, False
        bid = float(self.m1.close[k - 1])
        spr = float(self.m1.spread[k - 1]) if np.isfinite(self.m1.spread[k - 1]) else 0.3
        fresh = t - (int(self.m1.time[k - 1]) + 60) <= self.cfg.stale_seconds
        return bid, bid + spr, fresh

    def m1_index_at(self, t: int) -> int:
        return int(np.searchsorted(self.m1.time, t, side="left"))

    def cost_per_unit(self) -> float:
        c = self.cfg
        return c.commission_per_lot / c.contract_size + 2 * c.slippage

    # ------------------------------------------------------------------ 1. precompute
    def precompute(self, cache_dir: str | None = None, progress: bool = True) -> StrategyMatrix:
        p = self.primary
        key = hashlib.md5(f"{self.cfg.primary_tf}{len(p)}{p.time[0]}{p.time[-1]}{len(self.m1)}v3".encode()).hexdigest()[:12]
        path = os.path.join(cache_dir, f"matrix_{self.cfg.primary_tf}_{key}.npz") if cache_dir else None
        if path and os.path.exists(path):
            log.info("loading cached strategy matrix %s", path)
            return StrategyMatrix.load(path)
        S = len(self.strategies)
        rows = []
        t0 = _time.time()
        idxs = range(self.cfg.warmup_bars, len(p))
        for n_done, i in enumerate(idxs):
            t = int(p.time[i]) + p.tf_seconds
            bid, ask, fresh = self._quote(t)
            if not fresh:
                continue  # data gap / market closed: live bot would refuse stale data too
            ctx = build_context(self.symbol, t, self.roots, bid, ask, self.cfg.primary_tf)
            if len(ctx.primary) != i + 1:
                continue
            res = [s.analyze(ctx) for s in self.strategies]
            htf = (tf_bias(ctx.tf("H4")), tf_bias(ctx.tf("H1")))
            rows.append((i, t, bid, ask, ctx.primary.last_atr(14), htf, res))
            if progress and n_done % 5000 == 0:
                log.info("precompute %d/%d (%.0fs)", n_done, len(idxs), _time.time() - t0)
        N = len(rows)
        f = lambda: np.full((N, S), np.nan)
        m = StrategyMatrix(
            keys=[s.key for s in self.strategies], groups=[s.group for s in self.strategies],
            names=[s.name for s in self.strategies],
            bar_idx=np.array([r[0] for r in rows], np.int64), t=np.array([r[1] for r in rows], np.int64),
            bid=np.array([r[2] for r in rows]), ask=np.array([r[3] for r in rows]),
            atr=np.array([r[4] for r in rows]), htf=np.array([r[5] for r in rows], np.int8).reshape(N, 2),
            dir=np.zeros((N, S), np.int8), strength=np.zeros((N, S), np.float32), entry=f(), zlo=f(), zhi=f(),
            sl=f(), tp=f(), valid=np.zeros((N, S), bool))
        for a, r in enumerate(rows):
            for j, x in enumerate(r[6]):
                m.valid[a, j] = x.valid
                if not x.valid:
                    continue
                m.dir[a, j] = int(x.direction)
                m.strength[a, j] = x.strength
                if x.entry is not None:
                    m.entry[a, j] = x.entry
                if x.entry_zone:
                    m.zlo[a, j], m.zhi[a, j] = x.entry_zone
                if x.stop_loss is not None:
                    m.sl[a, j] = x.stop_loss
                if x.take_profit is not None:
                    m.tp[a, j] = x.take_profit
        log.info("precompute done: %d decision points in %.0fs", N, _time.time() - t0)
        if path:
            os.makedirs(cache_dir, exist_ok=True)
            m.save(path)
        return m

    # ------------------------------------------------------------------ 2. per-strategy stats
    def strategy_trades(self, m: StrategyMatrix, rows: np.ndarray) -> dict[str, list[float]]:
        """Standalone R outcomes per strategy for signals that occur in decision rows `rows`.
        Outcomes are computed once for the whole matrix and then filtered (a trade's outcome
        only depends on prices AFTER its own decision time, so filtering is exact)."""
        key = id(m)
        if getattr(self, "_st_key", None) != key:
            self._st_cache = self._strategy_trades_all(m)
            self._st_key = key
        sel = np.zeros(len(m.t), bool)
        sel[np.asarray(rows, dtype=np.int64)] = True
        return {k: [r for a, r in lst if sel[a]] for k, lst in self._st_cache.items()}

    def _strategy_trades_all(self, m: StrategyMatrix) -> dict[str, list[tuple[int, float]]]:
        rows = np.arange(len(m.t))
        c = self.cfg
        cost = self.cost_per_unit()
        m1 = self.m1
        out: dict[str, list[tuple[int, float]]] = {k: [] for k in m.keys}
        for j, k in enumerate(m.keys):
            prev_dir = 0
            last_row_bar = -10**9
            for a in rows:
                d = int(m.dir[a, j])
                new = d != 0 and (d != prev_dir or m.bar_idx[a] - last_row_bar > 1)
                if d != 0:
                    last_row_bar = m.bar_idx[a]
                prev_dir = d
                if not new:
                    continue
                atr = m.atr[a]
                if not np.isfinite(atr) or atr <= 0:
                    continue
                entry = m.ask[a] if d == 1 else m.bid[a]
                sl = m.sl[a, j]
                dist = (entry - sl) * d if np.isfinite(sl) else np.nan
                if not (np.isfinite(dist) and 0.5 * atr <= dist <= 3.0 * atr):
                    dist = 1.5 * atr
                sl = entry - d * dist
                risk = dist + cost
                tp = entry + d * (c.standalone_tp_r * risk + cost)
                st = self.m1_index_at(int(m.t[a]))
                r = simulate(SimTrade(d, "MARKET", entry, sl, (tp, tp, tp), cost, move_be=False),
                             m1.time, m1.high, m1.low, m1.open, m1.close, m1.spread, st)
                if r.status == "CLOSED":
                    out[k].append((int(a), r.r_multiple))
        return out

    def strategy_stats(self, m: StrategyMatrix, rows: np.ndarray) -> StatsStore:
        tr = self.strategy_trades(m, rows)
        st = {}
        for k, rs in tr.items():
            mt = compute_metrics(rs)
            if mt["total_trades"] == 0:
                st[k] = StrategyStats()
                continue
            st[k] = StrategyStats(mt["total_trades"], mt["wins"], mt["win_rate"], mt["profit_factor"] or 99.0,
                                  mt["expectancy_r"])
        return StatsStore(st)

    # ------------------------------------------------------------------ 3. full system
    def run_system(self, m: StrategyMatrix, rows: np.ndarray, stats: StatsStore,
                   ccfg: ConsensusConfig | None = None, rcfg: RiskConfig | None = None,
                   scfg: SLTPConfig | None = None, balance: float | None = None) -> dict:
        c = self.cfg
        engine = ConsensusEngine(stats, ccfg or ConsensusConfig())
        rcfg = rcfg or RiskConfig()
        risk = RiskManager(rcfg)
        scfg = scfg or SLTPConfig(commission_per_lot=c.commission_per_lot, contract_size=c.contract_size,
                                  slippage=c.slippage, min_rr=rcfg.min_rr)
        planner = SLTPPlanner(scfg)
        cost = planner.cost_per_unit()
        m1 = self.m1
        bal = balance if balance is not None else c.start_balance
        start_bal = bal
        state = RiskState(balance=bal)
        open_trades: list[dict] = []
        closed: list[dict] = []
        rejected: dict[str, int] = {}
        cur_day = None
        last_signal_bar = {1: -10**9, -1: -10**9}
        n_consensus_signal = 0
        for a in rows:
            t = int(m.t[a])
            # settle trades that finished before this decision
            for tr in sorted([x for x in open_trades if x["exit_at"] is not None and x["exit_at"] <= t],
                             key=lambda x: x["exit_at"]):
                open_trades.remove(tr)
                state.balance += tr["pnl"]
                if cur_day is not None and tr["exit_at"] // 86400 == cur_day:
                    state.day_pnl += tr["pnl"]
                state.consecutive_losses = state.consecutive_losses + 1 if tr["pnl"] < 0 else 0
                closed.append(tr)
            day = t // 86400
            if day != cur_day:
                cur_day = day
                state.day_pnl = 0.0
                state.day_start_balance = state.balance
                if c.reset_loss_streak_daily:
                    state.consecutive_losses = 0
            if c.session_hours is not None and not in_session(t, c.session_hours):
                continue
            results = m.results_at(a)
            htf = {"H4": int(m.htf[a, 0]), "H1": int(m.htf[a, 1])}
            cons = engine.evaluate(None, results, m.keys, htf=htf)
            if cons.decision != "SIGNAL":
                continue
            n_consensus_signal += 1
            d = int(cons.direction)
            if m.bar_idx[a] - last_signal_bar[d] < c.cooldown_bars:
                rejected["cooldown/duplicate"] = rejected.get("cooldown/duplicate", 0) + 1
                continue
            ctx = build_context(self.symbol, t, self.roots, float(m.bid[a]), float(m.ask[a]), c.primary_tf)
            agreeing = [r for r in results if r.valid and int(r.direction) == d]
            pr = planner.plan(ctx, cons.direction, agreeing)
            if pr.plan is None:
                key = "sl/tp: " + re.sub(r"\d+(\.\d+)?", "#", pr.reason)[:60]
                rejected[key] = rejected.get(key, 0) + 1
                continue
            plan = pr.plan
            state.open_positions = len([x for x in open_trades if x["exit_at"] is None or x["exit_at"] > t])
            dec = risk.evaluate(state, ctx.spread, plan.sl_distance, plan.rr_tp1, cost)
            if not dec.allowed:
                key = "risk: " + re.sub(r"\d+(\.\d+)?", "#", dec.reasons[0])[:60]
                rejected[key] = rejected.get(key, 0) + 1
                continue
            last_signal_bar[d] = int(m.bar_idx[a])
            st = self.m1_index_at(t)
            sim = simulate(SimTrade(d, plan.order_type, plan.entry, plan.stop_loss, (plan.tp1, plan.tp2, plan.tp3),
                                    cost, expiry_s=scfg.limit_expiry_bars * self.primary.tf_seconds),
                           m1.time, m1.high, m1.low, m1.open, m1.close, m1.spread, st)
            if sim.status == "EXPIRED":
                rejected["limit expired (not filled)"] = rejected.get("limit expired (not filled)", 0) + 1
                continue
            if sim.status != "CLOSED":
                continue  # unresolved at end of data
            pnl = sim.pnl_per_unit * dec.lots * c.contract_size
            open_trades.append({
                "time": pd.Timestamp(t, unit="s", tz="UTC").isoformat(), "dir": "BUY" if d == 1 else "SELL",
                "type": plan.order_type, "entry": plan.entry, "sl": plan.stop_loss, "tp1": plan.tp1,
                "tp2": plan.tp2, "tp3": plan.tp3, "sl_dist": plan.sl_distance, "lots": dec.lots,
                "score": cons.score, "groups": len(cons.groups_confirmed), "strategies": cons.strategies_confirmed,
                "result": sim.hit, "r": round(sim.r_multiple, 3), "pnl": round(pnl, 2),
                "exit_at": sim.exit_at, "rr_tp1": plan.rr_tp1})
        for tr in sorted(open_trades, key=lambda x: x["exit_at"] or 0):
            state.balance += tr["pnl"]
            closed.append(tr)
        closed.sort(key=lambda x: x["time"])
        met = compute_metrics([x["r"] for x in closed], [x["pnl"] for x in closed], start_bal)
        met["avg_planned_rr_tp1"] = round(float(np.mean([x["rr_tp1"] for x in closed])), 2) if closed else None
        met["avg_sl_distance"] = round(float(np.mean([x["sl_dist"] for x in closed])), 2) if closed else None
        return {"metrics": met, "trades": closed, "rejected": rejected, "consensus_signals": n_consensus_signal,
                "decision_points": int(len(rows))}

    def random_baseline(self, m: StrategyMatrix, rows: np.ndarray, n: int = 2000, seed: int = 0) -> dict:
        """Sanity check: random direction at random decision times, SL 1.5xATR, 2R target,
        identical costs. A strategy must beat this to have any edge."""
        rng = np.random.default_rng(seed)
        cost = self.cost_per_unit()
        out = []
        for a in rng.choice(rows, size=min(n, len(rows)), replace=False):
            d = int(rng.choice([-1, 1]))
            atr = m.atr[a]
            if not np.isfinite(atr):
                continue
            entry = m.ask[a] if d == 1 else m.bid[a]
            dist = 1.5 * atr
            tp = entry + d * (self.cfg.standalone_tp_r * (dist + cost) + cost)
            r = simulate(SimTrade(d, "MARKET", entry, entry - d * dist, (tp, tp, tp), cost, move_be=False),
                         self.m1.time, self.m1.high, self.m1.low, self.m1.open, self.m1.close, self.m1.spread,
                         self.m1_index_at(int(m.t[a])))
            if r.status == "CLOSED":
                out.append(r.r_multiple)
        return compute_metrics(out)

    # ------------------------------------------------------------------ 4. splits
    def rows_between(self, m: StrategyMatrix, start: str, end: str) -> np.ndarray:
        a = pd.Timestamp(start, tz="UTC").value // 10**9
        b = pd.Timestamp(end, tz="UTC").value // 10**9
        return np.nonzero((m.t >= a) & (m.t < b))[0]

    def walk_forward(self, m: StrategyMatrix, train_months: int = 6, test_months: int = 2, **kw) -> dict:
        t0 = pd.Timestamp(int(m.t[0]), unit="s", tz="UTC").normalize().replace(day=1)
        t_end = pd.Timestamp(int(m.t[-1]), unit="s", tz="UTC")
        folds = []
        all_trades = []
        bal = self.cfg.start_balance
        s = t0
        while True:
            tr_a, tr_b = s, s + pd.DateOffset(months=train_months)
            te_b = tr_b + pd.DateOffset(months=test_months)
            if tr_b >= t_end:
                break
            train = self.rows_between(m, str(tr_a.date()), str(tr_b.date()))
            test = self.rows_between(m, str(tr_b.date()), str(min(te_b, t_end + pd.Timedelta(days=1)).date()))
            if len(test) == 0:
                break
            stats = self.strategy_stats(m, train)
            res = self.run_system(m, test, stats, balance=bal, **kw)
            bal = res["metrics"].get("final_balance", bal)
            folds.append({"train": f"{tr_a.date()}..{tr_b.date()}", "test": f"{tr_b.date()}..{te_b.date()}",
                          "metrics": res["metrics"], "rejected": res["rejected"]})
            all_trades += res["trades"]
            s = s + pd.DateOffset(months=test_months)
        met = compute_metrics([x["r"] for x in all_trades], [x["pnl"] for x in all_trades], self.cfg.start_balance)
        return {"folds": folds, "oos_metrics": met, "trades": all_trades}
