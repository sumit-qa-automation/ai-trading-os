"""
config.py
==========
Centralized, type-safe configuration for AI Trading OS.

Design goals:
- Single Source of Truth: every tunable value comes from environment
  variables (.env), never hard-coded inside business logic.
- Type Safety: pydantic validates and coerces values at startup, so a
  bad config fails fast instead of causing a silent bug at 8:55 PM
  during a live trading window.
- Immutability: once loaded, settings should be treated as read-only
  for the lifetime of the process.
- Extensibility: new phases (multi-coin, AI agents, dashboard) can add
  new settings classes here without touching existing ones.

Usage:
    from config.config import get_settings

    settings = get_settings()
    print(settings.trading.symbol)
"""

from __future__ import annotations

from datetime import time
from functools import lru_cache
from pathlib import Path

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

# ----------------------------------------------------------------------
# Project root resolution (used to build absolute paths for logs/data)
# ----------------------------------------------------------------------
PROJECT_ROOT: Path = Path(__file__).resolve().parent.parent


class AppSettings(BaseSettings):
    """General application-level settings."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_env: str = Field(default="development", alias="APP_ENV")

    @field_validator("app_env")
    @classmethod
    def validate_app_env(cls, value: str) -> str:
        allowed = {"development", "staging", "production"}
        if value not in allowed:
            raise ValueError(f"APP_ENV must be one of {allowed}, got '{value}'")
        return value


class ExchangeSettings(BaseSettings):
    """
    Delta Exchange connection settings.

    NOTE (Phase 1): These fields are declared now so the config
    contract is stable, but no exchange client is instantiated or
    connected to in this phase. Values may be blank in development.
    """

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    delta_api_key: str = Field(default="", alias="DELTA_API_KEY")
    delta_api_secret: str = Field(default="", alias="DELTA_API_SECRET")
    delta_base_url: str = Field(
        default="https://cdn-ind.testnet.deltaex.org", alias="DELTA_BASE_URL"
    )


class TradingWindowSettings(BaseSettings):
    """Defines WHEN the system is allowed to trade."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    start_time_str: str = Field(default="18:00", alias="TRADING_START_TIME")
    end_time_str: str = Field(default="21:00", alias="TRADING_END_TIME")
    timezone: str = Field(default="Asia/Kolkata", alias="TRADING_TIMEZONE")

    @property
    def start_time(self) -> time:
        hour, minute = map(int, self.start_time_str.split(":"))
        return time(hour=hour, minute=minute)

    @property
    def end_time(self) -> time:
        hour, minute = map(int, self.end_time_str.split(":"))
        return time(hour=hour, minute=minute)


class TradingScopeSettings(BaseSettings):
    """Defines WHAT the system is allowed to trade."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    symbol: str = Field(default="BTCUSD", alias="TRADING_SYMBOL")
    base_currency: str = Field(default="USD", alias="BASE_CURRENCY")


class RiskSettings(BaseSettings):
    """
    Defines HOW MUCH the system is allowed to risk.

    These values are consumed by the risk/ module (future phase) and
    must never be bypassed by strategy or execution code.
    """

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    max_risk_per_trade_percent: float = Field(
        default=1.0, alias="MAX_RISK_PER_TRADE_PERCENT", gt=0, le=100
    )
    max_daily_loss_percent: float = Field(
        default=3.0, alias="MAX_DAILY_LOSS_PERCENT", gt=0, le=100
    )
    max_open_positions: int = Field(default=1, alias="MAX_OPEN_POSITIONS", ge=1)
    max_exposure_percent: float = Field(default=50.0, alias="MAX_EXPOSURE_PERCENT", gt=0, le=100)
    default_stop_loss_percent: float = Field(
        default=1.5, alias="DEFAULT_STOP_LOSS_PERCENT", gt=0, le=100
    )
    default_take_profit_percent: float = Field(
        default=3.0, alias="DEFAULT_TAKE_PROFIT_PERCENT", gt=0, le=100
    )


class LoggingSettings(BaseSettings):
    """Controls logging verbosity and output destinations."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    log_level: str = Field(default="INFO", alias="LOG_LEVEL")
    log_to_file: bool = Field(default=True, alias="LOG_TO_FILE")
    log_dir: str = Field(default="logs", alias="LOG_DIR")

    @field_validator("log_level")
    @classmethod
    def validate_log_level(cls, value: str) -> str:
        allowed = {"DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"}
        upper_value = value.upper()
        if upper_value not in allowed:
            raise ValueError(f"LOG_LEVEL must be one of {allowed}, got '{value}'")
        return upper_value

    @property
    def log_dir_path(self) -> Path:
        return PROJECT_ROOT / self.log_dir


class JournalSettings(BaseSettings):
    """Controls where trade journal and reports are persisted."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    journal_storage_path: str = Field(
        default="data/journal.db", alias="JOURNAL_STORAGE_PATH"
    )
    reports_dir: str = Field(default="reports", alias="REPORTS_DIR")

    @property
    def journal_storage_path_abs(self) -> Path:
        return PROJECT_ROOT / self.journal_storage_path

    @property
    def reports_dir_abs(self) -> Path:
        return PROJECT_ROOT / self.reports_dir


class Settings:
    """
    Aggregate root for all settings groups.

    This is the single object the rest of the codebase imports.
    Keeping each concern (app/exchange/trading/risk/logging/journal)
    in its own BaseSettings class keeps things SOLID (Single
    Responsibility) while this class composes them for convenience.
    """

    def __init__(self) -> None:
        self.app = AppSettings()
        self.exchange = ExchangeSettings()
        self.trading_window = TradingWindowSettings()
        self.trading_scope = TradingScopeSettings()
        self.risk = RiskSettings()
        self.logging = LoggingSettings()
        self.journal = JournalSettings()

    def ensure_directories(self) -> None:
        """Create runtime directories if they don't already exist."""
        self.logging.log_dir_path.mkdir(parents=True, exist_ok=True)
        self.journal.reports_dir_abs.mkdir(parents=True, exist_ok=True)
        self.journal.journal_storage_path_abs.parent.mkdir(
            parents=True, exist_ok=True
        )


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """
    Return a cached singleton Settings instance.

    lru_cache ensures the .env file is parsed once per process,
    and every module gets the exact same settings object.
    """
    settings = Settings()
    settings.ensure_directories()
    return settings
