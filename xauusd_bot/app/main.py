"""Entry point: Telegram bot + scheduler (analysis / tracker / news) + admin panel in one process.

    python -m app.main
"""
from __future__ import annotations

import asyncio
import logging
import signal as _signal

import uvicorn
from apscheduler.schedulers.asyncio import AsyncIOScheduler

from app.admin.api import create_admin_app
from app.config import get_settings
from app.data.market_data import MarketDataService, make_provider
from app.db.database import Database
from app.db.repository import Repo
from app.engine.news_filter import NewsFilter
from app.engine.signal_service import SignalService
from app.engine.stats import StatsStore
from app.logging_setup import setup_logging

log = logging.getLogger("main")


class Notifier:
    """Broadcasts signals / trade events to Telegram users (rate limited, failure tolerant)."""

    def __init__(self, bot, repo: Repo, settings):
        self.bot = bot
        self.repo = repo
        self.s = settings

    async def __call__(self, kind: str, sig, text: str) -> None:
        if self.bot is None:
            log.info("[notify:%s] %s", kind, text.replace("\n", " | ")[:300])
            return
        ids = set(await self.repo.recipients(premium_only=not self.s.signals_free_for_all))
        ids |= set(self.s.admin_id_list)
        if getattr(sig, "is_replay", False):
            ids = set(self.s.admin_id_list)  # replay output never goes to users
        from aiogram.exceptions import TelegramForbiddenError, TelegramRetryAfter
        for uid in ids:
            for _ in range(3):
                try:
                    await self.bot.send_message(uid, text)
                    break
                except TelegramRetryAfter as e:
                    await asyncio.sleep(e.retry_after + 1)
                except TelegramForbiddenError:
                    await self.repo.set_user(uid, is_blocked=True)
                    break
                except Exception as e:
                    log.warning("send to %s failed: %s", uid, e)
                    break
            await asyncio.sleep(0.05)


async def connect_with_retry(provider, attempts: int = 0) -> bool:
    delay, n = 2.0, 0
    while True:
        n += 1
        try:
            if await asyncio.to_thread(provider.connect):
                return True
        except Exception as e:
            log.error("provider connect error: %s", e)
        if attempts and n >= attempts:
            return False
        log.warning("data provider not connected, retry in %.0fs", delay)
        await asyncio.sleep(delay)
        delay = min(delay * 2, 60)


async def amain() -> None:
    s = get_settings()
    setup_logging(s.log_level, s.log_dir)
    if s.mode not in ("paper", "signal"):
        raise SystemExit("MODE must be 'paper' or 'signal' - live auto trading is not implemented by design")
    db = Database(s.database_url)
    await db.create_all()
    repo = Repo(db)
    provider = make_provider(s)
    await connect_with_retry(provider, attempts=3)
    mds = MarketDataService(provider, s.symbol, s.max_data_age_seconds)
    news = NewsFilter(s.news_calendar_url, s.news_manual_file, s.news_block_before_min, s.news_block_after_min,
                      s.news_fail_closed)
    await news.refresh()
    stats = StatsStore.load(s.strategy_stats_path)
    if not stats.stats:
        log.warning("no strategy statistics at %s - run the backtest first (all weights = 1.0)",
                    s.strategy_stats_path)

    bot = dp = None
    if s.telegram_bot_token:
        from aiogram import Bot, Dispatcher
        from aiogram.client.default import DefaultBotProperties
        from aiogram.enums import ParseMode
        bot = Bot(s.telegram_bot_token, default=DefaultBotProperties(parse_mode=ParseMode.HTML))
    else:
        log.warning("TELEGRAM_BOT_TOKEN not set - running without Telegram (signals only logged)")
    notifier = Notifier(bot, repo, s)
    svc = SignalService(s, mds, repo, news, stats, notifier)
    m5_path = s.strategy_stats_path.replace(".json", "_M5.json")
    m5 = StatsStore.load(m5_path)
    if m5.stats:
        svc.stats_by_tf["M5"] = m5

    async def guarded(name, coro_fn):
        try:
            await coro_fn()
        except Exception:
            log.exception("job %s failed", name)

    async def reconnect():
        if not provider.is_connected():
            log.warning("provider disconnected - reconnecting")
            await connect_with_retry(provider, attempts=1)

    sched = AsyncIOScheduler(timezone="UTC")
    sched.add_job(guarded, "cron", second=5, args=["cycle", svc.run_cycle], max_instances=1, coalesce=True)
    sched.add_job(guarded, "interval", seconds=30, args=["track", svc.track], max_instances=1, coalesce=True)
    sched.add_job(guarded, "interval", minutes=60, args=["news", news.refresh], max_instances=1)
    sched.add_job(guarded, "interval", seconds=60, args=["reconnect", reconnect], max_instances=1)
    sched.start()

    admin = create_admin_app(svc, repo, s)
    server = uvicorn.Server(uvicorn.Config(admin, host=s.admin_host, port=s.admin_port, log_level="warning"))
    tasks = [asyncio.create_task(server.serve(), name="admin")]
    if bot:
        from aiogram import Dispatcher

        from app.bot.handlers import build_router
        dp = Dispatcher()
        dp.include_router(build_router(svc, repo, s))
        tasks.append(asyncio.create_task(dp.start_polling(bot, handle_signals=False), name="telegram"))
    log.info("started: provider=%s mode=%s admin=http://%s:%s", provider.name, s.mode, s.admin_host, s.admin_port)

    stop = asyncio.Event()
    loop = asyncio.get_running_loop()
    for sg in (_signal.SIGINT, _signal.SIGTERM):
        try:
            loop.add_signal_handler(sg, stop.set)
        except NotImplementedError:  # Windows
            pass
    waiter = asyncio.create_task(stop.wait())
    await asyncio.wait(tasks + [waiter], return_when=asyncio.FIRST_COMPLETED)
    log.info("shutting down")
    sched.shutdown(wait=False)
    server.should_exit = True
    if dp:
        try:
            await dp.stop_polling()
        except RuntimeError:
            pass
    done, pending = await asyncio.wait(tasks, timeout=10)
    for t in pending:
        t.cancel()
    if bot:
        await bot.session.close()
    provider.shutdown()
    await db.close()


def main() -> None:
    try:
        asyncio.run(amain())
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
