"""Admin panel: FastAPI JSON API + single-page dashboard (HTTP Basic auth)."""
from __future__ import annotations

import os
import secrets
import time
from datetime import datetime, timedelta, timezone

from fastapi import Depends, FastAPI, HTTPException
from fastapi.responses import HTMLResponse
from fastapi.security import HTTPBasic, HTTPBasicCredentials
from pydantic import BaseModel

from app.backtest.metrics import compute_metrics
from app.data.base import DataUnavailable

security = HTTPBasic()


class RuntimePatch(BaseModel):
    bot_enabled: bool | None = None
    risk_per_trade_pct: float | None = None
    max_daily_loss_pct: float | None = None
    max_consecutive_losses: int | None = None
    max_open_positions: int | None = None
    min_rr: float | None = None
    max_spread: float | None = None
    min_score: float | None = None
    min_groups: int | None = None
    timeframes: list[str] | None = None
    max_signals_per_day: int | None = None
    news_filter: bool | None = None
    news_block_before_min: int | None = None
    news_block_after_min: int | None = None
    require_htf_alignment: bool | None = None
    session_hours_utc: list[int] | None = None
    min_sl_atr: float | None = None
    max_sl_atr: float | None = None
    min_sl_usd: float | None = None
    max_sl_usd: float | None = None


class PremiumIn(BaseModel):
    tg_id: int
    days: int


def create_admin_app(svc, repo, settings) -> FastAPI:
    app = FastAPI(title="XAUUSD Bot Admin", docs_url="/api/docs")

    def auth(cred: HTTPBasicCredentials = Depends(security)):
        ok_u = secrets.compare_digest(cred.username, settings.admin_username)
        ok_p = secrets.compare_digest(cred.password, settings.admin_password)
        if not (ok_u and ok_p):
            raise HTTPException(401, "unauthorized", headers={"WWW-Authenticate": "Basic"})
        return cred.username

    @app.get("/", response_class=HTMLResponse)
    def dashboard(_: str = Depends(auth)):
        with open(os.path.join(os.path.dirname(__file__), "templates", "dashboard.html"), encoding="utf-8") as f:
            return f.read()

    @app.get("/api/status")
    async def status(_: str = Depends(auth)):
        rt = await repo.get_runtime()
        price = None
        err = None
        try:
            t = await svc.mds.tick()
            price = {"bid": t.bid, "ask": t.ask, "spread": round(t.spread, 3), "time": t.time,
                     "age_s": svc.mds.p.now() - t.time}
        except DataUnavailable as e:
            err = str(e)
        except Exception as e:
            err = f"{type(e).__name__}: {e}"
        counts = await repo.user_counts()
        news_blocked, news_reason = svc.news.check(svc.mds.p.now())
        return {
            "bot_enabled": rt["bot_enabled"], "mode": settings.mode, "provider": svc.mds.p.name,
            "provider_live": svc.mds.p.is_live, "connected": svc.mds.p.is_connected(), "price": price,
            "data_error": err or svc.mds.last_error, "uptime_s": int(time.time() - svc.started),
            "cycles": svc.cycles, "users": counts["users"], "premium": counts["premium"],
            "news": {"blocked": news_blocked, "reason": news_reason, "calendar_ok": svc.news.calendar_ok},
            "stats_meta": svc.stats.meta,
        }

    @app.get("/api/strategies")
    async def strategies(_: str = Depends(auth)):
        out = {}
        for tf, a in svc.last_analysis.items():
            if a.consensus is None:
                out[tf] = {"error": a.error}
                continue
            out[tf] = {
                "time": a.snapshot.ctx.now if a.snapshot else None,
                "decision": a.consensus.decision, "direction": a.consensus.direction.label,
                "score": a.consensus.score, "components": a.consensus.components,
                "reasons": a.consensus.reasons + a.blocked,
                "results": [{"name": r.name, "group": r.group, "valid": r.valid, "dir": r.direction.label,
                             "strength": round(r.strength, 2), "reason": r.reason,
                             "hist": r.reliability} for r in a.consensus.results],
            }
        return out

    @app.post("/api/analyze/{tf}")
    async def analyze(tf: str, _: str = Depends(auth)):
        if tf not in ("M5", "M15"):
            raise HTTPException(400, "tf must be M5 or M15")
        a = await svc.analyze(tf)
        return {"error": a.error, "decision": a.consensus.decision if a.consensus else None}

    @app.get("/api/signals")
    async def signals(limit: int = 50, _: str = Depends(auth)):
        rows = await repo.recent_signals(limit)
        return [{"id": s.id, "created_at": s.created_at.isoformat(), "tf": s.timeframe, "dir": s.direction,
                 "type": s.order_type, "entry": s.entry, "sl": s.sl, "tp1": s.tp1, "tp2": s.tp2, "tp3": s.tp3,
                 "score": s.score, "status": s.status, "result": s.result, "r": s.r_multiple, "pnl": s.pnl,
                 "replay": s.is_replay} for s in rows]

    @app.get("/api/stats")
    async def stats(_: str = Depends(auth)):
        closed = await repo.closed_signals()
        today0 = datetime.now(timezone.utc).replace(hour=0, minute=0, second=0, microsecond=0)
        today = await repo.signals_since(today0)
        week = await repo.signals_since(today0 - timedelta(days=7))
        all_m = compute_metrics([s.r_multiple or 0 for s in closed], [s.pnl or 0 for s in closed],
                                settings.paper_balance)
        return {
            "all": all_m,
            "buy": compute_metrics([s.r_multiple or 0 for s in closed if s.direction == "BUY"]),
            "sell": compute_metrics([s.r_multiple or 0 for s in closed if s.direction == "SELL"]),
            "today_signals": len(today), "week_signals": len(week),
            "buy_count": len([s for s in week if s.direction == "BUY"]),
            "sell_count": len([s for s in week if s.direction == "SELL"]),
            "backtest_strategy_stats": {k: v.to_dict() for k, v in svc.stats.stats.items()},
        }

    @app.get("/api/settings")
    async def get_settings(_: str = Depends(auth)):
        return await repo.get_runtime()

    @app.put("/api/settings")
    async def put_settings(p: RuntimePatch, _: str = Depends(auth)):
        patch = {k: v for k, v in p.model_dump().items() if v is not None}
        if "timeframes" in patch and not set(patch["timeframes"]) <= {"M5", "M15"}:
            raise HTTPException(400, "timeframes must be subset of [M5, M15]")
        return await repo.update_runtime(patch)

    @app.get("/api/users")
    async def users(_: str = Depends(auth)):
        return [{"tg_id": u.tg_id, "username": u.username, "name": u.first_name, "premium": u.is_premium,
                 "premium_until": u.premium_until.isoformat() if u.premium_until else None,
                 "notifications": u.notifications, "created_at": u.created_at.isoformat()}
                for u in await repo.list_users()]

    @app.post("/api/premium")
    async def premium(p: PremiumIn, _: str = Depends(auth)):
        u = await repo.set_premium(p.tg_id, p.days)
        if u is None:
            raise HTTPException(404, "user not found")
        return {"ok": True}

    return app
