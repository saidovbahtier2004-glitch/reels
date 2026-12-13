from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy import JSON, BigInteger, Boolean, DateTime, Float, Integer, String, Text
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class Base(DeclarativeBase):
    pass


class User(Base):
    __tablename__ = "users"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    tg_id: Mapped[int] = mapped_column(BigInteger, unique=True, index=True)
    username: Mapped[str | None] = mapped_column(String(64))
    first_name: Mapped[str | None] = mapped_column(String(128))
    is_premium: Mapped[bool] = mapped_column(Boolean, default=False)
    premium_until: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    notifications: Mapped[bool] = mapped_column(Boolean, default=True)
    is_blocked: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class Signal(Base):
    __tablename__ = "signals"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, index=True)
    candle_time: Mapped[int] = mapped_column(BigInteger)          # close time of the signal candle (unix)
    symbol: Mapped[str] = mapped_column(String(16), default="XAUUSD")
    timeframe: Mapped[str] = mapped_column(String(4))
    direction: Mapped[str] = mapped_column(String(4))             # BUY / SELL
    order_type: Mapped[str] = mapped_column(String(8))
    entry: Mapped[float] = mapped_column(Float)
    zone_lo: Mapped[float] = mapped_column(Float)
    zone_hi: Mapped[float] = mapped_column(Float)
    sl: Mapped[float] = mapped_column(Float)
    tp1: Mapped[float] = mapped_column(Float)
    tp2: Mapped[float] = mapped_column(Float)
    tp3: Mapped[float] = mapped_column(Float)
    sl_distance: Mapped[float] = mapped_column(Float)
    rr_tp1: Mapped[float] = mapped_column(Float)
    rr_tp2: Mapped[float] = mapped_column(Float)
    rr_tp3: Mapped[float] = mapped_column(Float)
    score: Mapped[float] = mapped_column(Float)
    strategies_confirmed: Mapped[int] = mapped_column(Integer)
    strategies_total: Mapped[int] = mapped_column(Integer)
    groups_confirmed: Mapped[list] = mapped_column(JSON, default=list)
    risk_pct: Mapped[float] = mapped_column(Float)
    lots: Mapped[float] = mapped_column(Float, default=0.0)        # paper lot size
    risk_amount: Mapped[float] = mapped_column(Float, default=0.0)
    status: Mapped[str] = mapped_column(String(12), default="PENDING", index=True)  # PENDING/OPEN/CLOSED/EXPIRED
    result: Mapped[str | None] = mapped_column(String(24))
    r_multiple: Mapped[float | None] = mapped_column(Float)
    pnl: Mapped[float | None] = mapped_column(Float)
    filled_at: Mapped[int | None] = mapped_column(BigInteger)
    closed_at: Mapped[int | None] = mapped_column(BigInteger)
    events: Mapped[list] = mapped_column(JSON, default=list)
    analysis: Mapped[dict] = mapped_column(JSON, default=dict)
    message: Mapped[str] = mapped_column(Text, default="")
    dedup_key: Mapped[str] = mapped_column(String(64), unique=True)
    is_replay: Mapped[bool] = mapped_column(Boolean, default=False)


class Setting(Base):
    __tablename__ = "settings"
    key: Mapped[str] = mapped_column(String(64), primary_key=True)
    value: Mapped[dict] = mapped_column(JSON)
