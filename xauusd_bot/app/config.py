"""Application settings (read from environment / .env)."""
from __future__ import annotations

from functools import lru_cache

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    # --- general ---
    app_env: str = "dev"
    log_level: str = "INFO"
    log_dir: str = "logs"
    symbol: str = "XAUUSD"
    mode: str = Field("paper", description="paper | signal  (live auto-trading is intentionally not implemented)")

    # --- data provider ---
    data_provider: str = Field("mt5", description="mt5 | mt5_bridge | csv")
    mt5_login: int | None = None
    mt5_password: str | None = None
    mt5_server: str | None = None
    mt5_path: str | None = None
    mt5_symbol: str = "XAUUSD"            # broker symbol name, e.g. XAUUSD, XAUUSDm, GOLD
    mt5_server_utc_offset_hours: float | None = None  # None = auto detect from last tick
    mt5_bridge_url: str = "http://127.0.0.1:8765"
    mt5_bridge_token: str | None = None
    csv_m1_path: str = "data/XAUUSD_M1.csv.gz"
    csv_replay_start: str | None = None   # e.g. 2026-03-10 13:00 (UTC) - REPLAY only
    csv_replay_speed: float = 1.0
    max_data_age_seconds: int = 180       # last tick older than this -> no signals (stale)

    # --- instrument ---
    contract_size: float = 100.0          # 1 lot XAUUSD = 100 oz
    lot_step: float = 0.01
    min_lot: float = 0.01
    max_lot: float = 50.0
    commission_per_lot: float = 7.0       # USD round turn per 1 lot
    slippage: float = 0.05                # price units ($) assumed per fill in paper/backtest

    # --- telegram ---
    telegram_bot_token: str | None = None
    admin_ids: str = ""                   # comma separated telegram user ids
    signals_free_for_all: bool = True     # if False only premium users receive signals

    # --- database ---
    database_url: str = "sqlite+aiosqlite:///./data/bot.db"

    # --- admin panel ---
    admin_host: str = "0.0.0.0"
    admin_port: int = 8000
    admin_username: str = "admin"
    admin_password: str = "change-me"

    # --- news ---
    news_calendar_url: str = "https://nfs.faireconomy.media/ff_calendar_thisweek.json"
    news_manual_file: str = "data/manual_news.json"
    news_block_before_min: int = 30
    news_block_after_min: int = 30
    news_fail_closed: bool = True         # calendar unavailable -> block new signals

    # --- strategy statistics (produced by backtest) ---
    strategy_stats_path: str = "data/strategy_stats.json"

    # --- account (paper) ---
    paper_balance: float = 10000.0

    @property
    def admin_id_list(self) -> list[int]:
        return [int(x) for x in self.admin_ids.replace(" ", "").split(",") if x]


@lru_cache
def get_settings() -> Settings:
    return Settings()
