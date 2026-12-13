"""End-to-end: real historical data replay -> SignalService -> DB -> tracker -> Telegram bot -> admin API."""
import asyncio
from datetime import datetime, timezone

import httpx
import numpy as np
import pytest
from aiogram import Bot, Dispatcher
from aiogram.client.session.base import BaseSession
from aiogram.methods import SendMessage
from aiogram.types import Chat, Message, Update, User

from app.backtest.engine import Backtester, BTConfig
from app.config import Settings
from app.data.csv_provider import CSVReplayProvider
from app.data.market_data import MarketDataService
from app.db.database import Database
from app.db.repository import Repo
from app.engine.consensus import ConsensusConfig, ConsensusEngine
from app.engine.news_filter import NewsFilter
from app.engine.signal_service import SignalService
from app.engine.stats import StatsStore
from tests.conftest import DATA

MIN_SCORE = 70.0   # test-only threshold so a 3-month window surely contains a signal
MIN_GROUPS = 3


@pytest.fixture(scope="module")
def signal_time(real_roots):
    """Find a real moment where the full pipeline would emit a signal."""
    bt = Backtester(real_roots, BTConfig(primary_tf="M15"))
    m = bt.precompute(None, progress=False)
    eng = ConsensusEngine(StatsStore(), ConsensusConfig(min_score=MIN_SCORE, min_groups=MIN_GROUPS))
    from app.core.context import build_context
    from app.engine.sl_tp import SLTPPlanner
    for a in range(len(m.t)):
        res = m.results_at(a)
        c = eng.evaluate(None, res, m.keys, htf={"H4": int(m.htf[a, 0]), "H1": int(m.htf[a, 1])})
        if c.decision != "SIGNAL" or m.ask[a] - m.bid[a] > 0.5:
            continue
        ctx = build_context("XAUUSD", int(m.t[a]), real_roots, float(m.bid[a]), float(m.ask[a]), "M15")
        p = SLTPPlanner().plan(ctx, c.direction, [r for r in res if r.direction == c.direction])
        if p.plan is not None:
            return int(m.t[a])
    pytest.skip("no signal found in sample")


class MockSession(BaseSession):
    def __init__(self):
        super().__init__()
        self.sent: list[SendMessage] = []

    async def make_request(self, bot, method, timeout=None):
        if isinstance(method, SendMessage):
            self.sent.append(method)
            return Message(message_id=len(self.sent), date=datetime.now(timezone.utc),
                           chat=Chat(id=method.chat_id, type="private"), text=method.text)
        return True

    async def stream_content(self, *a, **k):  # pragma: no cover
        yield b""

    async def close(self):
        pass


def upd(i, text, uid=42):
    return Update(update_id=i, message=Message(
        message_id=i, date=datetime.now(timezone.utc), chat=Chat(id=uid, type="private"),
        from_user=User(id=uid, is_bot=False, first_name="Test"), text=text))


def test_full_pipeline(tmp_path, signal_time):
    asyncio.run(_pipeline(tmp_path, signal_time))


async def _pipeline(tmp_path, t_sig):
    s = Settings(database_url=f"sqlite+aiosqlite:///{tmp_path}/t.db", data_provider="csv", csv_m1_path=DATA,
                 telegram_bot_token=None, admin_ids="1", admin_password="pw", paper_balance=10000,
                 _env_file=None)
    db = Database(s.database_url)
    await db.create_all()
    repo = Repo(db)
    await repo.update_runtime({"min_score": MIN_SCORE, "min_groups": MIN_GROUPS, "timeframes": ["M15"],
                               "max_spread": 0.6})
    prov = CSVReplayProvider(DATA, speed=0.0)
    prov.connect()
    prov.set_now(t_sig + 5)
    mds = MarketDataService(prov, "XAUUSD", 180)
    news = NewsFilter(None, None, fail_closed=False)
    sent = []

    async def notifier(kind, sig, text):
        sent.append((kind, text))

    svc = SignalService(s, mds, repo, news, StatsStore(), notifier)
    created = await svc.run_cycle()
    a = svc.last_analysis["M15"]
    assert a.error is None
    assert a.consensus.decision == "SIGNAL", (a.consensus.reasons, a.blocked)
    # replay data is never treated as a live signal
    assert any("REPLAY" in b for b in a.blocked)
    assert created == []

    # pretend the source is live to exercise signal creation + tracking on real prices
    prov.is_live = True
    svc.last_candle.clear()
    created = await svc.run_cycle()
    assert len(created) == 1, svc.last_analysis["M15"].blocked
    sig = created[0]
    assert sig.rr_tp1 >= 2.0
    assert (sig.sl < sig.entry < sig.tp1) if sig.direction == "BUY" else (sig.sl > sig.entry > sig.tp1)
    for key in ("GOLD / XAUUSD", "SIGNAL:", "ENTRY:", "STOP LOSS:", "TAKE PROFIT 1:", "TAKE PROFIT 2:",
                "TAKE PROFIT 3:", "TIMEFRAME:", "CONFIRMATION:", "RISK:", "RISK/REWARD:", "STRATEGIES CONFIRMED:",
                "MARKET STRUCTURE:", "ENTRY REASON:", "INVALIDATION:"):
        assert key in sig.message, key
    assert sent and sent[0][0] == "signal"
    # the entry is a real price from the data (ask/bid at that moment or the zone limit)
    m1 = prov.m1
    import pandas as pd
    window = m1[(m1.index >= pd.Timestamp(t_sig - 3600, unit="s", tz="UTC"))
                & (m1.index < pd.Timestamp(t_sig, unit="s", tz="UTC"))]
    assert len(window) > 30
    assert window["low"].min() - 5 <= sig.entry <= window["high"].max() + 5

    # same candle again -> no duplicate
    svc.last_candle.clear()
    assert await svc.run_cycle() == []

    # advance 3 days: tracker must resolve the trade from real M1 candles
    prov.set_now(t_sig + 3 * 86400 + 3600)
    await svc.track()
    st = (await repo.recent_signals(1))[0]
    assert st.status in ("CLOSED", "EXPIRED")
    if st.status == "CLOSED":
        assert st.result and st.r_multiple is not None and st.pnl is not None
        assert any(k == "event" for k, _ in sent)

    # ---- Telegram bot (mocked transport, real handlers)
    from app.bot.handlers import build_router
    session = MockSession()
    bot = Bot("42:TEST", session=session)
    dp = Dispatcher()
    dp.include_router(build_router(svc, repo, s))
    texts = ["/start", "📊 XAUUSD Analysis", "🟢 BUY Signals", "🔴 SELL Signals", "📈 Market Trend",
             "🧠 AI Analysis", "📉 Live Market Data", "📋 Signal History", "📊 Performance Statistics",
             "⚙️ Settings", "👑 Premium"]
    for i, t in enumerate(texts, 1):
        n0 = len(session.sent)
        await dp.feed_update(bot, upd(i, t))
        assert len(session.sent) > n0, f"no reply to {t}"
        assert "Traceback" not in session.sent[-1].text
    assert "XAUUSD AI Signal Bot" in session.sent[0].text
    assert (await repo.user_counts())["users"] == 1

    # ---- admin API
    from app.admin.api import create_admin_app
    app = create_admin_app(svc, repo, s)
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://t") as c:
        assert (await c.get("/api/status")).status_code == 401
        auth = ("admin", "pw")
        js = (await c.get("/api/status", auth=auth)).json()
        assert js["price"]["bid"] > 0 and js["users"] == 1
        assert len((await c.get("/api/signals", auth=auth)).json()) == 1
        assert "M15" in (await c.get("/api/strategies", auth=auth)).json()
        r = await c.put("/api/settings", auth=auth, json={"risk_per_trade_pct": 0.9, "bot_enabled": False})
        assert r.json()["risk_per_trade_pct"] == 0.5 and r.json()["bot_enabled"] is False   # clamped
        assert (await c.post("/api/premium", auth=auth, json={"tg_id": 42, "days": 30})).json()["ok"]
        assert (await c.get("/api/stats", auth=auth)).status_code == 200
        assert "<html" in (await c.get("/", auth=auth)).text
    assert await svc.run_cycle() == []          # bot disabled from admin
    await db.close()
