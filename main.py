"""
main.py
=======
Entry point for AI Trading OS.

PHASE 1 SCOPE:
This file only wires together configuration and logging, and prints a
startup banner confirming the system boots cleanly. It intentionally
does NOT:
    - Connect to Delta Exchange
    - Run any trading strategy
    - Place any orders
    - Contain any AI/agent logic

Those responsibilities belong to later phases (exchange/, strategies/,
execution/, agents/) and will be wired in here only once each module
is production-ready on its own.

Run:
    python main.py
"""

from __future__ import annotations

from config.config import get_settings
from utils.logger import get_logger

logger = get_logger(__name__)


def print_startup_banner() -> None:
    """Print a human-friendly startup summary of the active config."""
    settings = get_settings()

    banner_lines = [
        "=" * 60,
        "  AI TRADING OS - Phase 1 (Scaffolding)",
        "=" * 60,
        f"  Environment       : {settings.app.app_env}",
        f"  Symbol            : {settings.trading_scope.symbol}",
        f"  Base Currency     : {settings.trading_scope.base_currency}",
        f"  Trading Window    : {settings.trading_window.start_time_str} "
        f"- {settings.trading_window.end_time_str} "
        f"({settings.trading_window.timezone})",
        f"  Max Risk / Trade  : {settings.risk.max_risk_per_trade_percent}%",
        f"  Max Daily Loss    : {settings.risk.max_daily_loss_percent}%",
        f"  Max Open Positions: {settings.risk.max_open_positions}",
        f"  Log Level         : {settings.logging.log_level}",
        f"  Log Directory     : {settings.logging.log_dir_path}",
        "=" * 60,
    ]
    print("\n".join(banner_lines))


def bootstrap() -> None:
    """
    Bootstrap the application.

    Loads configuration, initializes logging, and validates that the
    runtime environment is sane. Later phases will extend this
    function to initialize the exchange client, risk manager,
    strategy engine, and execution engine - each as an explicit,
    testable step.
    """
    logger.info("Booting AI Trading OS (Phase 1: scaffolding only)")

    settings = get_settings()
    logger.debug(f"Loaded settings for environment: {settings.app.app_env}")

    print_startup_banner()

    logger.info(
        "Phase 1 complete: configuration and logging verified. "
        "No exchange connection, strategy, or AI logic is active yet."
    )


def main() -> None:
    """Application entry point."""
    try:
        bootstrap()
    except Exception:
        logger.exception("Fatal error during startup")
        raise


if __name__ == "__main__":
    main()
