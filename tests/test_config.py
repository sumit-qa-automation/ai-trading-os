"""
test_config.py
===============
Sanity tests for the configuration layer.

These tests confirm that:
- Settings load without error using defaults (no .env required).
- Nested settings groups expose the expected fields.
- Invalid values are rejected by validators.
"""

from __future__ import annotations

import pytest

from config.config import get_settings


def test_settings_load_successfully() -> None:
    settings = get_settings()
    assert settings is not None


def test_trading_scope_defaults() -> None:
    settings = get_settings()
    assert settings.trading_scope.symbol == "BTCUSD"
    assert settings.trading_scope.base_currency == "USD"


def test_trading_window_parses_time() -> None:
    settings = get_settings()
    start = settings.trading_window.start_time
    end = settings.trading_window.end_time
    assert 0 <= start.hour <= 23
    assert 0 <= end.hour <= 23


def test_risk_settings_within_bounds() -> None:
    settings = get_settings()
    assert 0 < settings.risk.max_risk_per_trade_percent <= 100
    assert 0 < settings.risk.max_daily_loss_percent <= 100
    assert settings.risk.max_open_positions >= 1


def test_invalid_app_env_raises() -> None:
    from config.config import AppSettings

    with pytest.raises(ValueError):
        AppSettings(APP_ENV="not_a_real_env")


def test_invalid_log_level_raises() -> None:
    from config.config import LoggingSettings

    with pytest.raises(ValueError):
        LoggingSettings(LOG_LEVEL="NOT_A_LEVEL")
