"""Telegram message formatting (HTML parse mode)."""
from __future__ import annotations

from datetime import datetime, timezone
from html import escape

GROUP_UZ = {"trend": "Trend", "momentum": "Momentum", "structure": "Market structure", "zones": "Zones/levels",
            "volatility": "Volatility/VWAP", "price_action": "Price action"}


def _p(x: float) -> str:
    return f"{x:,.2f}"


def history_line(a) -> str:
    """Real historical reliability of the WHOLE system (walk-forward out-of-sample backtest)."""
    meta = getattr(a, "stats_meta", None) or {}
    wf = meta.get("system_walk_forward")
    if not wf or not wf.get("total_trades"):
        return "<i>Tarixiy ishonchlilik: backtest statistikasi yo'q.</i>\n"
    pf = wf.get("profit_factor")
    warn = " ⚠️ ustunlik tasdiqlanmagan" if (wf.get("expectancy_r") or 0) <= 0 else ""
    return (f"<i>Tarixiy (walk-forward OOS, {escape(str(meta.get('period')))}): {wf['total_trades']} trades, "
            f"win {wf['win_rate']:.0%}, PF {pf}, {wf['expectancy_r']:+.2f}R/trade{warn}</i>\n")


def format_signal(sig, a) -> str:
    """Signal message in the exact layout requested by the spec. All numbers are real values
    taken from the live analysis (entry = live ask/bid or zone limit price)."""
    c = a.consensus
    p = a.plan
    from app.engine.signal_service import structure_summary
    agreeing = sorted([r for r in c.results if r.valid and r.direction == c.direction],
                      key=lambda r: -r.strength)
    reasons = "\n".join(f"• {escape(r.name)}: {escape(r.reason)}" for r in agreeing[:5])
    groups = ", ".join(GROUP_UZ.get(g, g) for g in c.groups_confirmed)
    sign = "🟢" if sig.direction == "BUY" else "🔴"
    tf_min = {"M5": 5, "M15": 15}.get(sig.timeframe, 15)
    if p.order_type == "LIMIT":
        inval = (f"Limit order {4 * tf_min} daqiqa ichida to'lmasa bekor. "
                 f"To'lishdan oldin narx SL ({_p(p.stop_loss)}) ga yetsa — bekor.\n")
    else:
        inval = ""
    beyond = "below" if sig.direction == "BUY" else "above"
    inval += (f"{sig.timeframe} candle close {beyond} {_p(p.stop_loss)} / structure "
              f"({escape(p.sl_basis.split(' + ')[0])}) broken → setup invalid.")
    replay = "\n⚠️ <b>REPLAY (tarixiy ma'lumot) — real signal emas</b>\n" if sig.is_replay else ""
    rr_mid = p.rr_tp2
    return (
        f"{replay}<b>🥇 GOLD / XAUUSD</b>\n\n"
        f"<b>SIGNAL: {sign} {sig.direction}</b>  <i>({p.order_type})</i>\n\n"
        f"<b>ENTRY:</b> {_p(p.entry)}  <i>(zone {_p(p.entry_zone[0])} – {_p(p.entry_zone[1])})</i>\n"
        f"<b>STOP LOSS:</b> {_p(p.stop_loss)}  <i>({p.sl_distance:.2f} $)</i>\n"
        f"<b>TAKE PROFIT 1:</b> {_p(p.tp1)}  <i>(1:{p.rr_tp1:.1f}, 50% close → SL to BE)</i>\n"
        f"<b>TAKE PROFIT 2:</b> {_p(p.tp2)}  <i>(1:{p.rr_tp2:.1f})</i>\n"
        f"<b>TAKE PROFIT 3:</b> {_p(p.tp3)}  <i>(1:{p.rr_tp3:.1f})</i>\n\n"
        f"<b>TIMEFRAME:</b> {sig.timeframe}\n\n"
        f"<b>CONFIRMATION:</b> {c.score:.0f}/100\n"
        f"<b>RISK:</b> {sig.risk_pct:.2f}%  <i>(paper lot {sig.lots:.2f})</i>\n"
        f"<b>RISK/REWARD:</b> 1:{p.rr_tp1:.1f} (TP1) … 1:{rr_mid:.1f} (TP2)\n\n"
        f"<b>STRATEGIES CONFIRMED:</b> {c.strategies_confirmed}/{c.strategies_total}\n"
        f"<b>GROUPS:</b> {len(c.groups_confirmed)}/6 — {groups}\n\n"
        f"<b>MARKET STRUCTURE:</b>\n{escape(structure_summary(a))}\n\n"
        f"<b>ENTRY REASON:</b>\n{reasons}\n<i>Entry: {escape(p.confirmation_needed)}</i>\n\n"
        f"<b>INVALIDATION:</b>\n{inval}\n\n"
        f"<i>SL basis: {escape(p.sl_basis)}</i>\n"
        f"{history_line(a)}"
        f"<i>Score 0–100 = signal sifati, foyda ehtimoli EMAS. Tarixiy natijalar: 📊 Performance.</i>"
    )


def format_analysis(a, title: str = "📊 XAUUSD Analysis") -> str:
    if a.error:
        return f"<b>{title}</b>\n\n⚠️ Real ma'lumot yo'q: {escape(a.error)}\nSignal berilmaydi."
    c = a.consensus
    ctx = a.snapshot.ctx
    from app.engine.signal_service import structure_summary
    ts = datetime.fromtimestamp(ctx.now, timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    head = (f"<b>{title} ({a.tf})</b>\n<i>{ts} · source: {a.snapshot.provider}"
            f"{' (REPLAY)' if not a.snapshot.is_live else ''}</i>\n\n"
            f"Bid {_p(ctx.bid)} / Ask {_p(ctx.ask)}\n\n"
            f"<b>MARKET STRUCTURE</b>\n{escape(structure_summary(a))}\n\n")
    dirn = c.direction.label
    body = (f"<b>CONSENSUS:</b> {dirn} · score {c.score:.0f}/100\n"
            f"Groups confirming: {len(c.groups_confirmed)}/6 ({', '.join(c.groups_confirmed) or '-'})\n"
            f"Groups opposing: {', '.join(c.groups_opposed) or '-'}\n"
            f"Strategies: {c.strategies_confirmed} for / {c.strategies_opposed} against / "
            f"{c.strategies_valid}/{c.strategies_total} valid\n")
    if a.actionable:
        body += "\n✅ <b>Signal shartlari bajarildi</b> — signal yuborildi / yuboriladi."
    else:
        why = c.reasons + a.blocked
        body += "\n⛔️ <b>NO TRADE</b>\n" + "\n".join(f"• {escape(x)}" for x in why[:8])
    return head + body


def format_ai(a) -> str:
    if a.error:
        return f"🧠 <b>AI Analysis</b>\n\n⚠️ {escape(a.error)}"
    c = a.consensus
    lines = [f"🧠 <b>AI Analysis — {a.tf}</b>", ""]
    icon = {"BUY": "🟢", "SELL": "🔴", "NEUTRAL": "⚪️"}
    for g in ("trend", "momentum", "structure", "zones", "volatility", "price_action"):
        lines.append(f"<b>{GROUP_UZ[g]}</b>")
        for r in c.results:
            if r.group != g:
                continue
            if not r.valid:
                lines.append(f"  ⚠️ {escape(r.name)}: {escape(r.reason)}")
                continue
            rel = r.reliability or {}
            stat = f" · hist WR {rel.get('win_rate', 0):.0%} n={rel.get('trades', 0)}" if rel.get("trades") else ""
            st = f" {r.strength:.2f}" if r.direction != 0 else ""
            lines.append(f"  {icon[r.direction.label]} {escape(r.name)}{st}{stat}\n     <i>{escape(r.reason)}</i>")
    comp = " · ".join(f"{k} {v:.0f}" for k, v in c.components.items())
    lines += ["", f"<b>Score:</b> {c.score:.0f}/100 ({comp or '-'})", f"<b>Decision:</b> {c.decision}"]
    if c.reasons or a.blocked:
        lines += [f"• {escape(x)}" for x in (c.reasons + a.blocked)[:8]]
    return "\n".join(lines)


def format_signal_row(s) -> str:
    when = s.created_at.strftime("%m-%d %H:%M") if s.created_at else ""
    res = s.result or s.status
    r = f" {s.r_multiple:+.2f}R" if s.r_multiple is not None else ""
    icon = "🟢" if s.direction == "BUY" else "🔴"
    return (f"{icon} #{s.id} {when} {s.timeframe} {s.direction} @ {_p(s.entry)} SL {_p(s.sl)} "
            f"TP1 {_p(s.tp1)} — <b>{res}</b>{r}{' (replay)' if s.is_replay else ''}")


def format_stats(m: dict, title: str) -> str:
    if not m or not m.get("total_trades"):
        return f"<b>{title}</b>\nHali yopilgan savdo yo'q."
    pf = m.get("profit_factor")
    return (f"<b>{title}</b>\n"
            f"Trades: {m['total_trades']} (W {m['wins']} / L {m['losses']} / BE {m['breakeven']})\n"
            f"Win rate: {m['win_rate']:.1%}\n"
            f"Profit factor: {pf if pf is not None else '∞'}\n"
            f"Expectancy: {m['expectancy_r']:+.3f} R\n"
            f"Net: {m['net_r']:+.2f} R"
            + (f" · {m.get('net_profit', 0):+.2f} $ · max DD {m.get('max_drawdown_pct', 0):.2f}%" if 'net_profit' in m else "")
            + f"\nMax consecutive losses: {m['max_consecutive_losses']}")
