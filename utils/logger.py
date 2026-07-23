"""
logger.py
=========
Centralized logging setup for AI Trading OS.

Design goals:
- Single configuration point: every module gets a logger via
  `get_logger(__name__)` and inherits the same format, level, and
  output destinations.
- Structured & readable: console output is colorized for humans,
  file output is plain text for grep/parsing and long-term audit.
- Trading-safe: for a system that places real orders, every log line
  is timestamped and, when file logging is enabled, persisted to disk
  so any auto buy/sell/stop-loss/take-profit action is auditable
  after the fact.
- Rotation: log files rotate daily and are retained for a bounded
  period so disk usage doesn't grow unbounded.

Usage:
    from utils.logger import get_logger

    logger = get_logger(__name__)
    logger.info("Engine started")
    logger.warning("Risk limit approaching")
    logger.error("Order placement failed", exc_info=True)
"""

from __future__ import annotations

import sys
from pathlib import Path

from loguru import logger as _loguru_logger

from config.config import get_settings

_CONFIGURED = False


def _configure_logger() -> None:
    """
    Configure the shared loguru logger exactly once per process.

    Idempotent by design: multiple calls to get_logger() must not
    keep adding duplicate sinks.
    """
    global _CONFIGURED
    if _CONFIGURED:
        return

    settings = get_settings()

    # Remove the default loguru sink so we control formatting fully.
    _loguru_logger.remove()

    console_format = (
        "<green>{time:YYYY-MM-DD HH:mm:ss}</green> | "
        "<level>{level: <8}</level> | "
        "<cyan>{name}</cyan>:<cyan>{function}</cyan>:<cyan>{line}</cyan> - "
        "<level>{message}</level>"
    )

    _loguru_logger.add(
        sys.stdout,
        level=settings.logging.log_level,
        format=console_format,
        colorize=True,
        backtrace=False,
        diagnose=False,
    )

    if settings.logging.log_to_file:
        log_dir: Path = settings.logging.log_dir_path
        log_dir.mkdir(parents=True, exist_ok=True)

        file_format = (
            "{time:YYYY-MM-DD HH:mm:ss} | {level: <8} | "
            "{name}:{function}:{line} - {message}"
        )

        _loguru_logger.add(
            log_dir / "trading_os_{time:YYYY-MM-DD}.log",
            level=settings.logging.log_level,
            format=file_format,
            rotation="00:00",       # new file at midnight
            retention="30 days",    # keep 30 days of history
            compression="zip",      # compress rotated files
            enqueue=True,           # thread/process-safe writes
            backtrace=False,
            diagnose=False,
        )

    _CONFIGURED = True


def get_logger(name: str):
    """
    Return a logger bound with the calling module's name.

    Args:
        name: typically `__name__` of the calling module.

    Returns:
        A loguru logger instance bound with contextual `name`.
    """
    _configure_logger()
    return _loguru_logger.bind(name=name)
