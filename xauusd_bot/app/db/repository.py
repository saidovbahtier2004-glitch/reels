"""Data-access helpers."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone

from sqlalchemy import func, select

from .database import Database
from .models import Setting, Signal, User

DEFAULT_RUNTIME = {
    "bot_enabled": True,
    "risk_per_trade_pct": 0.5,
    "max_daily_loss_pct": 1.5,
    "max_consecutive_losses": 3,
    "max_open_positions": 2,
    "min_rr": 2.0,
    "max_spread": 0.60,
    "min_score": 80.0,
    "min_groups": 4,
    "timeframes": ["M15", "M5"],
    "max_signals_per_day": 6,
    "news_filter": True,
    "news_block_before_min": 30,
    "news_block_after_min": 30,
    "min_sl_atr": 0.6,
    "max_sl_atr": 2.5,
    "min_sl_usd": 1.5,
    "max_sl_usd": 15.0,
    "partial_tp1": 0.5,
    "move_sl_to_be": True,
    "require_htf_alignment": False,
    "session_hours_utc": None,          # e.g. [7, 17] -> only London + New York hours
}


class Repo:
    def __init__(self, db: Database):
        self.db = db

    # ------------------------------------------------------------- settings
    async def get_runtime(self) -> dict:
        async with self.db.session() as s:
            row = await s.get(Setting, "runtime")
            out = dict(DEFAULT_RUNTIME)
            if row:
                out.update(row.value)
            return out

    async def update_runtime(self, patch: dict) -> dict:
        async with self.db.session() as s:
            row = await s.get(Setting, "runtime")
            cur = dict(DEFAULT_RUNTIME)
            if row:
                cur.update(row.value)
            cur.update({k: v for k, v in patch.items() if k in DEFAULT_RUNTIME})
            cur["risk_per_trade_pct"] = min(0.5, max(0.25, float(cur["risk_per_trade_pct"])))
            cur["min_rr"] = max(2.0, float(cur["min_rr"]))
            if row:
                row.value = cur
            else:
                s.add(Setting(key="runtime", value=cur))
            await s.commit()
            return cur

    # ------------------------------------------------------------- users
    async def upsert_user(self, tg_id: int, username: str | None, first_name: str | None) -> User:
        async with self.db.session() as s:
            u = (await s.execute(select(User).where(User.tg_id == tg_id))).scalar_one_or_none()
            if u is None:
                u = User(tg_id=tg_id, username=username, first_name=first_name)
                s.add(u)
            else:
                u.username, u.first_name = username, first_name
            await s.commit()
            return u

    async def get_user(self, tg_id: int) -> User | None:
        async with self.db.session() as s:
            return (await s.execute(select(User).where(User.tg_id == tg_id))).scalar_one_or_none()

    async def set_user(self, tg_id: int, **fields) -> User | None:
        async with self.db.session() as s:
            u = (await s.execute(select(User).where(User.tg_id == tg_id))).scalar_one_or_none()
            if u is None:
                return None
            for k, v in fields.items():
                setattr(u, k, v)
            await s.commit()
            return u

    async def set_premium(self, tg_id: int, days: int) -> User | None:
        until = datetime.now(timezone.utc) + timedelta(days=days) if days > 0 else None
        return await self.set_user(tg_id, is_premium=days > 0, premium_until=until)

    async def recipients(self, premium_only: bool) -> list[int]:
        async with self.db.session() as s:
            q = select(User).where(User.notifications.is_(True), User.is_blocked.is_(False))
            users = (await s.execute(q)).scalars().all()
            now = datetime.now(timezone.utc)
            out = []
            for u in users:
                prem = u.is_premium and (u.premium_until is None or _aware(u.premium_until) > now)
                if not premium_only or prem:
                    out.append(u.tg_id)
            return out

    async def user_counts(self) -> dict:
        async with self.db.session() as s:
            total = (await s.execute(select(func.count(User.id)))).scalar_one()
            prem = (await s.execute(select(func.count(User.id)).where(User.is_premium.is_(True)))).scalar_one()
            return {"users": total, "premium": prem}

    async def list_users(self, limit: int = 200) -> list[User]:
        async with self.db.session() as s:
            return list((await s.execute(select(User).order_by(User.id.desc()).limit(limit))).scalars().all())

    # ------------------------------------------------------------- signals
    async def add_signal(self, sig: Signal) -> Signal | None:
        async with self.db.session() as s:
            exists = (await s.execute(select(Signal.id).where(Signal.dedup_key == sig.dedup_key))).first()
            if exists:
                return None
            s.add(sig)
            await s.commit()
            return sig

    async def active_signals(self) -> list[Signal]:
        async with self.db.session() as s:
            q = select(Signal).where(Signal.status.in_(["PENDING", "OPEN"])).order_by(Signal.id)
            return list((await s.execute(q)).scalars().all())

    async def save_signal(self, sig: Signal) -> None:
        async with self.db.session() as s:
            await s.merge(sig)
            await s.commit()

    async def recent_signals(self, limit: int = 10, direction: str | None = None) -> list[Signal]:
        async with self.db.session() as s:
            q = select(Signal).order_by(Signal.id.desc()).limit(limit)
            if direction:
                q = q.where(Signal.direction == direction)
            return list((await s.execute(q)).scalars().all())

    async def signals_since(self, since: datetime) -> list[Signal]:
        async with self.db.session() as s:
            q = select(Signal).where(Signal.created_at >= since).order_by(Signal.id)
            return list((await s.execute(q)).scalars().all())

    async def closed_signals(self, include_replay: bool = False) -> list[Signal]:
        async with self.db.session() as s:
            q = select(Signal).where(Signal.status == "CLOSED")
            if not include_replay:
                q = q.where(Signal.is_replay.is_(False))
            return list((await s.execute(q.order_by(Signal.closed_at))).scalars().all())


def _aware(d: datetime) -> datetime:
    return d if d.tzinfo else d.replace(tzinfo=timezone.utc)
