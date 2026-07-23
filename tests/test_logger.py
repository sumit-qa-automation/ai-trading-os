"""
test_logger.py
================
Sanity tests for the logging layer.
"""

from __future__ import annotations

from utils.logger import get_logger


def test_get_logger_returns_bound_logger() -> None:
    logger = get_logger(__name__)
    assert logger is not None


def test_logger_can_log_without_raising() -> None:
    logger = get_logger(__name__)
    # Should not raise regardless of sinks configured.
    logger.info("Test log message from test_logger.py")
    logger.debug("Debug level test message")
    logger.warning("Warning level test message")
