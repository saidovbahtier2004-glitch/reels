"""SignalService: the live pipeline.

  market data (closed candles only, freshness checked)
    -> 20 strategies -> consensus engine -> SL/TP planner -> news filter -> risk manager
    -> de-duplication -> store -> Telegram broadcast
plus the paper-trading tracker that follows every signal until TP/SL/expiry.
"""
from __future__ import annotations

import asyncio
import hashlib
import logging
import time
from dataclasses import dataclass, field
from datetime import datetime, timezone

import numpy as np

from app.core.models import ConsensusResult, Direction, TradePlan
from app.core.structure import structure_events
from app.data.base import DataUnavailable
from app.data.market_data import MarketDataService, Snapshot
from app.db.models import Signal
from app.db.repository import Repo
from app.engine.consensus import ConsensusConfig, ConsensusEngine
from app.engine.news_filter import NewsFilter
from app.engine.risk import RiskConfig, RiskDecision, RiskManager, RiskState
from app.engine.sl_tp import SLTPConfig, SLTPPlanner
from app.engine.stats import StatsStore
from app.engine.trade_sim import SimTrade, simulate
from app.strategies import build_strategies


def in_session(t: int, hours: tuple[int, int]) -> bool:
    h = (t // 3600) % 24
    a, b = hours
    return a <= h < b if a <= b else (h >= a or h < b)

log = logging.getLogger(__name__)


@dataclass
class Analysis:
    tf: str
    snapshot: Snapshot | None
    consensus: ConsensusResult | None
    plan: TradePlan | None = None
    risk: RiskDecision | None = None
    blocked: list[str] = field(default_factory=list)
    error: str | None = None
    created: float = field(default_factory=time.time)
    stats_meta: dict = field(default_factory=dict)

    @property
    def actionable(self) -> bool:
        return (self.error is None and self.consensus is not None and self.consensus.decision == "SIGNAL"
                and self.plan is not None and self.risk is not None and self.risk.allowed and not self.blocked)


class SignalService:
    def __init__(self, settings, mds: MarketDataService, repo: Repo, news: NewsFilter, stats: StatsStore,
                 notifier=None):
        self.s = settings
        self.mds = mds
        self.repo = repo
        self.news = news
        self.stats = stats                  # M15 / default statistics
        self.stats_by_tf: dict[str, StatsStore] = {}
        self.notifier = notifier            # async callable(kind, signal, text)
        self.strategies = build_strategies()
        self.keys = [x.key for x in self.strategies]
        self.last_candle: dict[str, int] = {}
        self.last_analysis: dict[str, Analysis] = {}
        self.started = time.time()
        self.cycles = 0
        self._lock = asyncio.Lock()

    # ------------------------------------------------------------------ configs from runtime settings
    def _configs(self, rt: dict):
        ccfg = ConsensusConfig(min_groups=int(rt["min_groups"]), min_score=float(rt["min_score"]),
                               require_htf_alignment=bool(rt.get("require_htf_alignment", False)))
        rcfg = RiskConfig(risk_per_trade_pct=float(rt["risk_per_trade_pct"]),
                          max_daily_loss_pct=float(rt["max_daily_loss_pct"]),
                          max_consecutive_losses=int(rt["max_consecutive_losses"]),
                          max_open_positions=int(rt["max_open_positions"]), min_rr=float(rt["min_rr"]),
                          max_spread=float(rt["max_spread"]), contract_size=self.s.contract_size,
                          lot_step=self.s.lot_step, min_lot=self.s.min_lot, max_lot=self.s.max_lot,
                          commission_per_lot=self.s.commission_per_lot)
        scfg = SLTPConfig(min_sl_atr=float(rt["min_sl_atr"]), max_sl_atr=float(rt["max_sl_atr"]),
                          min_sl_usd=float(rt["min_sl_usd"]), max_sl_usd=float(rt["max_sl_usd"]),
                          min_rr=float(rt["min_rr"]), commission_per_lot=self.s.commission_per_lot,
                          contract_size=self.s.contract_size, slippage=self.s.slippage)
        return ccfg, rcfg, scfg

    async def risk_state(self, rt: dict) -> RiskState:
        closed = await self.repo.closed_signals()
        active = await self.repo.active_signals()
        balance = self.s.paper_balance + sum(x.pnl or 0 for x in closed)
        day0 = int(time.time()) // 86400 * 86400
        today = [x for x in closed if (x.closed_at or 0) >= day0]
        day_pnl = sum(x.pnl or 0 for x in today)
        streak = 0
        for x in reversed(today):
            if (x.pnl or 0) < 0:
                streak += 1
            else:
                break
        return RiskState(balance=balance, open_positions=len([a for a in active if not a.is_replay]),
                         day_pnl=day_pnl, day_start_balance=balance - day_pnl, consecutive_losses=streak)

    # ------------------------------------------------------------------ analysis
    async def analyze(self, tf: str = "M15") -> Analysis:
        rt = await self.repo.get_runtime()
        try:
            snap = await self.mds.snapshot(tf)
        except DataUnavailable as e:
            a = Analysis(tf, None, None, error=str(e))
            self.last_analysis[tf] = a
            return a
        ctx = snap.ctx
        ccfg, rcfg, scfg = self._configs(rt)
        results = await asyncio.to_thread(lambda: [st.analyze(ctx) for st in self.strategies])
        cons = ConsensusEngine(self.stats_by_tf.get(tf, self.stats), ccfg).evaluate(ctx, results, self.keys)
        a = Analysis(tf, snap, cons, stats_meta=self.stats_by_tf.get(tf, self.stats).meta)
        if cons.decision == "SIGNAL":
            agreeing = [r for r in results if r.valid and r.direction == cons.direction]
            planner = SLTPPlanner(scfg)
            pr = planner.plan(ctx, cons.direction, agreeing)
            if pr.plan is None:
                a.blocked.append(f"SL/TP: {pr.reason}")
            else:
                a.plan = pr.plan
                st = await self.risk_state(rt)
                a.risk = RiskManager(rcfg).evaluate(st, ctx.spread, pr.plan.sl_distance, pr.plan.rr_tp1,
                                                    planner.cost_per_unit())
                a.blocked += [f"risk: {r}" for r in a.risk.reasons]
            if rt.get("news_filter", True):
                self.news.before = int(rt["news_block_before_min"]) * 60
                self.news.after = int(rt["news_block_after_min"]) * 60
                blocked, why = self.news.check(ctx.now)
                if blocked:
                    a.blocked.append(f"news: {why}")
            hours = rt.get("session_hours_utc")
            if hours and not in_session(ctx.now, tuple(hours)):
                a.blocked.append(f"outside trading session {hours[0]:02d}-{hours[1]:02d} UTC")
            if not snap.is_live:
                a.blocked.append("REPLAY data source - not a live market signal")
        self.last_analysis[tf] = a
        return a

    # ------------------------------------------------------------------ scheduled cycle
    async def run_cycle(self) -> list[Signal]:
        """Called every minute. Analyses each enabled timeframe once per newly closed candle."""
        async with self._lock:
            self.cycles += 1
            rt = await self.repo.get_runtime()
            if not rt.get("bot_enabled", True):
                return []
            created = []
            for tf in rt.get("timeframes", ["M15", "M5"]):
                tf_s = {"M5": 300, "M15": 900}[tf]
                now = self.mds.p.now()
                candle_close = now // tf_s * tf_s
                if self.last_candle.get(tf) == candle_close:
                    continue
                a = await self.analyze(tf)
                if a.error:
                    log.info("[%s] no analysis: %s", tf, a.error)
                    continue  # retry next minute
                self.last_candle[tf] = candle_close
                c = a.consensus
                log.info("[%s] %s score=%.1f groups=%d reasons=%s blocked=%s", tf, c.direction.label, c.score,
                         len(c.groups_confirmed), c.reasons, a.blocked)
                if not a.actionable:
                    continue
                sig = await self._create_signal(a, rt)
                if sig:
                    created.append(sig)
            return created

    async def _create_signal(self, a: Analysis, rt: dict) -> Signal | None:
        ctx, c, p, r = a.snapshot.ctx, a.consensus, a.plan, a.risk
        d = c.direction.label
        # duplicates: same direction already active (any timeframe) -> skip
        active = await self.repo.active_signals()
        if any(x.direction == d for x in active):
            log.info("skip duplicate %s: an active %s signal exists", d, d)
            return None
        today = await self.repo.signals_since(datetime.now(timezone.utc).replace(hour=0, minute=0, second=0))
        if len(today) >= int(rt["max_signals_per_day"]):
            log.info("max signals per day reached")
            return None
        candle_time = ctx.primary.close_time(-1)
        key = hashlib.sha1(f"{ctx.symbol}:{a.tf}:{candle_time}:{d}".encode()).hexdigest()[:40]
        from app.bot.formatting import format_signal
        sig = Signal(candle_time=candle_time, symbol=ctx.symbol, timeframe=a.tf, direction=d,
                     order_type=p.order_type, entry=p.entry, zone_lo=p.entry_zone[0], zone_hi=p.entry_zone[1],
                     sl=p.stop_loss, tp1=p.tp1, tp2=p.tp2, tp3=p.tp3, sl_distance=p.sl_distance,
                     rr_tp1=p.rr_tp1, rr_tp2=p.rr_tp2, rr_tp3=p.rr_tp3, score=c.score,
                     strategies_confirmed=c.strategies_confirmed, strategies_total=c.strategies_total,
                     groups_confirmed=c.groups_confirmed, risk_pct=float(rt["risk_per_trade_pct"]),
                     lots=r.lots, risk_amount=r.risk_amount, status="PENDING", dedup_key=key,
                     is_replay=not a.snapshot.is_live, analysis=analysis_dict(a))
        sig.message = format_signal(sig, a)
        saved = await self.repo.add_signal(sig)
        if saved and self.notifier:
            await self.notifier("signal", saved, saved.message)
        return saved

    # ------------------------------------------------------------------ paper tracker
    async def track(self) -> None:
        active = await self.repo.active_signals()
        if not active:
            return
        try:
            now = self.mds.p.now()
            oldest = min(s.candle_time for s in active)
            need = int((now - oldest) / 60) + 10
            df = await asyncio.to_thread(self.mds.p.get_bars, "M1", min(max(need, 10), 20000))
        except DataUnavailable as e:
            log.warning("tracker: no data (%s)", e)
            return
        from app.core.bars import Bars
        m1 = Bars.from_df("M1", df)
        n = m1.closed_count(now)
        t, h, l, o, cl, sp = (m1.time[:n], m1.high[:n], m1.low[:n], m1.open[:n], m1.close[:n],
                              np.nan_to_num(m1.spread[:n], nan=0.3))
        cost = self.s.commission_per_lot / self.s.contract_size + 2 * self.s.slippage
        for sg in active:
            start = int(np.searchsorted(t, sg.candle_time, side="left"))
            if start >= n:
                continue
            tf_s = {"M5": 300, "M15": 900}.get(sg.timeframe, 900)
            sim = simulate(SimTrade(1 if sg.direction == "BUY" else -1, sg.order_type, sg.entry, sg.sl,
                                    (sg.tp1, sg.tp2, sg.tp3), cost, expiry_s=4 * tf_s,
                                    market_fill="entry"),
                           t, h, l, o, cl, sp, start, now_limit=now)
            old_events = {(e[1]) for e in (sg.events or [])}
            new_events = [e for e in sim.events if e[1] not in old_events]
            sg.events = [list(e) for e in sim.events]
            if sim.status == "EXPIRED":
                sg.status, sg.result, sg.closed_at = "EXPIRED", "NOT_FILLED", now
            elif sim.filled_at is not None:
                sg.filled_at = sim.filled_at
                if sim.status == "CLOSED":
                    sg.status, sg.result, sg.closed_at = "CLOSED", sim.hit, sim.exit_at
                    sg.r_multiple = round(sim.r_multiple, 3)
                    sg.pnl = round(sim.pnl_per_unit * sg.lots * self.s.contract_size, 2)
                else:
                    sg.status = "OPEN"
            await self.repo.save_signal(sg)
            if self.notifier:
                for e in new_events:
                    await self.notifier("event", sg, event_text(sg, e))
                if sim.status == "EXPIRED":
                    await self.notifier("event", sg, f"⌛️ #{sg.id} {sg.direction} limit order was not filled "
                                                     f"in time - signal cancelled.")


def event_text(sg: Signal, e) -> str:
    _, kind, px = e
    head = f"#{sg.id} GOLD {sg.direction} ({sg.timeframe})"
    if kind == "FILLED":
        return f"✅ {head}: entry filled at {px:.2f}"
    if kind == "TP1":
        return f"🎯 {head}: TP1 {px:.2f} hit - partial profit taken, move SL to break-even ({sg.entry:.2f})"
    if kind in ("TP2", "TP3"):
        return f"🎯 {head}: {kind} {px:.2f} hit"
    if kind == "SL":
        return f"🛑 {head}: Stop Loss {px:.2f} hit"
    if kind == "BE":
        return f"⚖️ {head}: closed at break-even after TP1"
    if kind == "TIMEOUT":
        return f"⏱ {head}: closed by max holding time at {px:.2f}"
    return f"{head}: {kind} {px:.2f}"


def analysis_dict(a: Analysis) -> dict:
    c = a.consensus
    return {
        "score": c.score, "components": c.components, "groups_confirmed": c.groups_confirmed,
        "groups_opposed": c.groups_opposed, "htf": c.htf_trend,
        "strategies": [{"name": r.name, "group": r.group, "dir": r.direction.label, "strength": round(r.strength, 2),
                        "reason": r.reason, "valid": r.valid} for r in c.results],
        "sl_basis": a.plan.sl_basis if a.plan else None,
    }


def structure_summary(a: Analysis) -> str:
    ctx = a.snapshot.ctx
    b = ctx.primary
    ev = structure_events(b, 3)
    last = "none"
    if len(ev.idx):
        kind = "BOS" if ev.kind[-1] == 0 else "CHoCH"
        last = f"{'bullish' if ev.direction[-1] > 0 else 'bearish'} {kind} @ {ev.level[-1]:.2f} " \
               f"({len(b) - 1 - int(ev.idx[-1])} bars ago)"
    h = a.consensus.htf_trend if a.consensus else {}
    return (f"H4: {h.get('H4', '?')} | H1: {h.get('H1', '?')}\n"
            f"{a.tf} last structure: {last}\n"
            f"ATR({a.tf}): {b.last_atr(14):.2f} | Spread: {ctx.spread:.2f}")
