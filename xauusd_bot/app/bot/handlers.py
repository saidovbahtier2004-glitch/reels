"""Telegram bot handlers (aiogram 3)."""
from __future__ import annotations

import logging
import time
from datetime import datetime, timezone
from html import escape

from aiogram import F, Router
from aiogram.filters import Command, CommandObject, CommandStart
from aiogram.types import CallbackQuery, Message

from app.backtest.metrics import compute_metrics
from app.strategies.s20_mtf_confirmation import tf_bias

from . import keyboards as kb
from .formatting import format_ai, format_analysis, format_signal_row, format_stats

log = logging.getLogger(__name__)


def build_router(svc, repo, settings) -> Router:
    r = Router()
    admins = set(settings.admin_id_list)
    cache: dict[str, tuple[float, object]] = {}

    async def analysis(tf: str, fresh: bool = False):
        hit = cache.get(tf)
        if not fresh and hit and time.time() - hit[0] < 45:
            return hit[1]
        a = await svc.analyze(tf)
        cache[tf] = (time.time(), a)
        return a

    async def touch(m: Message):
        u = m.from_user
        await repo.upsert_user(u.id, u.username, u.first_name)

    @r.message(CommandStart())
    async def start(m: Message):
        await touch(m)
        await m.answer(
            "🥇 <b>XAUUSD AI Signal Bot</b>\n\n"
            "Real MT5 ma'lumotlari asosida 20 ta strategiya + AI consensus engine.\n"
            "Rejim: <b>signal + paper trading</b> (real hisobda avtomatik savdo YO'Q).\n\n"
            "⚠️ Signal — moliyaviy maslahat emas. Score 0–100 sifat ko'rsatkichi, foyda ehtimoli emas.",
            reply_markup=kb.main_menu())

    @r.message(F.text == kb.B_ANALYSIS)
    async def h_analysis(m: Message):
        await touch(m)
        a = await analysis("M15")
        await m.answer(format_analysis(a), reply_markup=kb.tf_choice("an"))

    @r.callback_query(F.data.startswith("an:") | F.data.startswith("ai:"))
    async def cb_tf(c: CallbackQuery):
        kind, tf = c.data.split(":")
        fresh = tf == "refresh"
        if fresh:
            tf = "M15"
        a = await analysis(tf, fresh)
        text = format_analysis(a) if kind == "an" else format_ai(a)
        try:
            await c.message.edit_text(text, reply_markup=kb.tf_choice(kind))
        except Exception:
            await c.message.answer(text, reply_markup=kb.tf_choice(kind))
        await c.answer()

    @r.message(F.text == kb.B_AI)
    async def h_ai(m: Message):
        await touch(m)
        a = await analysis("M15")
        await m.answer(format_ai(a), reply_markup=kb.tf_choice("ai"))

    async def list_dir(m: Message, d: str):
        await touch(m)
        rows = await repo.recent_signals(10, d)
        if not rows:
            await m.answer(f"Hali {d} signal yo'q. Bot faqat barcha filtrlar bajarilganda signal beradi.")
            return
        act = [s for s in rows if s.status in ("PENDING", "OPEN")]
        txt = f"<b>{'🟢' if d == 'BUY' else '🔴'} {d} signals</b>\n\n" + "\n".join(format_signal_row(s) for s in rows)
        await m.answer(txt)
        for s in act[:2]:
            await m.answer(s.message)

    @r.message(F.text == kb.B_BUY)
    async def h_buy(m: Message):
        await list_dir(m, "BUY")

    @r.message(F.text == kb.B_SELL)
    async def h_sell(m: Message):
        await list_dir(m, "SELL")

    @r.message(F.text == kb.B_TREND)
    async def h_trend(m: Message):
        await touch(m)
        a = await analysis("M15")
        if a.error:
            await m.answer(f"⚠️ {escape(a.error)}")
            return
        ctx = a.snapshot.ctx
        lab = {1: "🟢 BULLISH", -1: "🔴 BEARISH", 0: "⚪️ RANGE"}
        lines = ["<b>📈 Market Trend (EMA50 slope + structure)</b>", ""]
        for tf in ("D1", "H4", "H1", "M30", "M15", "M5"):
            b = ctx.tf(tf)
            if b is None:
                continue
            e = b.ema(200)
            pos = ("above" if b.close[-1] > e[-1] else "below") if len(b) > 200 else "n/a"
            lines.append(f"{tf:>3}: {lab[tf_bias(b)]} · close {b.close[-1]:.2f} · {pos} EMA200")
        await m.answer("\n".join(lines))

    @r.message(F.text == kb.B_LIVE)
    async def h_live(m: Message):
        await touch(m)
        try:
            snap = await svc.mds.snapshot("M15")
        except Exception as e:
            await m.answer(f"⚠️ Real ma'lumot olinmadi: {escape(str(e))}")
            return
        ctx, t = snap.ctx, snap.tick
        d1, h1 = ctx.tf("D1"), ctx.tf("H1")
        ts = datetime.fromtimestamp(t.time, timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")
        txt = (f"<b>📉 XAUUSD Live</b>  <i>({snap.provider}{', REPLAY' if not snap.is_live else ''})</i>\n\n"
               f"Bid: <b>{t.bid:.2f}</b>\nAsk: <b>{t.ask:.2f}</b>\nSpread: {t.spread:.2f}\n"
               f"Tick time: {ts}\n\n"
               f"Prev D1: O {d1.open[-1]:.2f} H {d1.high[-1]:.2f} L {d1.low[-1]:.2f} C {d1.close[-1]:.2f}\n"
               f"ATR H1: {h1.last_atr(14):.2f} · ATR M15: {ctx.primary.last_atr(14):.2f}")
        up = svc.news.upcoming(ctx.now, 24)
        if up:
            txt += "\n\n<b>📰 Upcoming USD news (24h)</b>\n" + "\n".join(
                f"• {datetime.fromtimestamp(e.time, timezone.utc):%m-%d %H:%M} UTC {escape(e.title)}" for e in up[:6])
        await m.answer(txt)

    @r.message(F.text == kb.B_HISTORY)
    async def h_hist(m: Message):
        await touch(m)
        rows = await repo.recent_signals(15)
        if not rows:
            await m.answer("📋 Signal tarixi bo'sh.")
            return
        await m.answer("<b>📋 Signal History</b>\n\n" + "\n".join(format_signal_row(s) for s in rows))

    @r.message(F.text == kb.B_STATS)
    async def h_stats(m: Message):
        await touch(m)
        closed = await repo.closed_signals()
        met = compute_metrics([s.r_multiple or 0 for s in closed], [s.pnl or 0 for s in closed],
                              settings.paper_balance)
        txt = format_stats(met, "📊 Live paper-trading statistics")
        meta = svc.stats.meta
        if meta:
            txt += (f"\n\n<i>Strategy weights from backtest {escape(str(meta.get('period')))} "
                    f"({escape(str(meta.get('timeframe')))}). Batafsil: reports/backtest_*.md</i>")
        await m.answer(txt)

    @r.message(F.text == kb.B_SETTINGS)
    async def h_settings(m: Message):
        await touch(m)
        u = await repo.get_user(m.from_user.id)
        rt = await repo.get_runtime()
        await m.answer(
            f"<b>⚙️ Settings</b>\n\nRisk/trade: {rt['risk_per_trade_pct']}% · daily max loss {rt['max_daily_loss_pct']}%\n"
            f"Min R:R 1:{rt['min_rr']} · max open {rt['max_open_positions']} · max loss streak "
            f"{rt['max_consecutive_losses']}\nTimeframes: {', '.join(rt['timeframes'])} · min score "
            f"{rt['min_score']} · min groups {rt['min_groups']}\n\n<i>Risk sozlamalari admin panelda.</i>",
            reply_markup=kb.settings_kb(u.notifications if u else True))

    @r.callback_query(F.data == "set:notif")
    async def cb_notif(c: CallbackQuery):
        u = await repo.get_user(c.from_user.id)
        if u is None:
            u = await repo.upsert_user(c.from_user.id, c.from_user.username, c.from_user.first_name)
        u = await repo.set_user(c.from_user.id, notifications=not u.notifications)
        await c.message.edit_reply_markup(reply_markup=kb.settings_kb(u.notifications))
        await c.answer("Saqlandi")

    @r.message(F.text == kb.B_PREMIUM)
    async def h_premium(m: Message):
        await touch(m)
        u = await repo.get_user(m.from_user.id)
        status = "✅ Faol" if u and u.is_premium else "❌ Yo'q"
        until = f" ({u.premium_until:%Y-%m-%d})" if u and u.is_premium and u.premium_until else ""
        free = settings.signals_free_for_all
        await m.answer(
            f"<b>👑 Premium</b>\n\nHolat: {status}{until}\n\n"
            f"Premium: real-time signal xabarnomalari, TP/SL kuzatuvi.\n"
            f"{'Hozir test davri: signallar hammaga bepul.' if free else 'Signallar faqat Premium uchun.'}\n\n"
            f"Faollashtirish uchun admin bilan bog'laning. Sizning ID: <code>{m.from_user.id}</code>")

    # ------------------------------------------------------------------ admin commands
    @r.message(Command("grant"))
    async def grant(m: Message, command: CommandObject):
        if m.from_user.id not in admins:
            return
        try:
            uid, days = (command.args or "").split()
            u = await repo.set_premium(int(uid), int(days))
            await m.answer("OK" if u else "user not found (user must /start first)")
        except ValueError:
            await m.answer("usage: /grant <tg_id> <days>  (0 = revoke)")

    @r.message(Command("bot"))
    async def toggle(m: Message, command: CommandObject):
        if m.from_user.id not in admins:
            return
        on = (command.args or "").strip().lower() in ("on", "1", "true")
        rt = await repo.update_runtime({"bot_enabled": on})
        await m.answer(f"bot_enabled = {rt['bot_enabled']}")

    @r.message(Command("status"))
    async def status(m: Message):
        if m.from_user.id not in admins:
            return
        e = svc.mds.last_error
        await m.answer(f"provider: {svc.mds.p.name}, connected: {svc.mds.p.is_connected()}, "
                       f"last error: {escape(str(e))}, cycles: {svc.cycles}")

    @r.message()
    async def fallback(m: Message):
        await m.answer("Menyudan tanlang 👇", reply_markup=kb.main_menu())

    return r
