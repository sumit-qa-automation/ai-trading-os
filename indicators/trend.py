"""
indicators/trend.py
=====================
Trend-following indicators: SMA and EMA.
"""

from __future__ import annotations

from typing import Any

import numpy as np
import pandas as pd

from indicators.utils import to_series, validate_length, validate_period


def sma(closes: Any, period: int) -> pd.Series:
    """
    Simple Moving Average.

    Args:
        closes: Sequence of closing prices (oldest first).
        period: Number of periods to average over.

    Returns:
        A pandas Series the same length as `closes`, with NaN for the
        first `period - 1` positions (not enough data yet to compute).
    """
    validate_period(period)
    series = to_series(closes, "close")
    validate_length(series, period, "SMA")

    result = series.rolling(window=period, min_periods=period).mean()
    result.name = f"SMA_{period}"
    return result


def ema(closes: Any, period: int) -> pd.Series:
    """
    Exponential Moving Average, seeded with a Simple Moving Average.

    This matches the standard "textbook" EMA used by most charting
    platforms (e.g. StockCharts): the first EMA value (at index
    `period - 1`) is the SMA of the first `period` closes, and every
    value after that follows the recursive EMA formula:

        EMA_today = (Close_today - EMA_yesterday) * multiplier + EMA_yesterday
        multiplier = 2 / (period + 1)

    Note: this deliberately does NOT use pandas' `.ewm()` directly,
    since `.ewm(adjust=False)` seeds from the very first data point
    rather than an SMA of the first `period` points, which produces
    different (less standard) values for the early part of the series.

    Args:
        closes: Sequence of closing prices (oldest first).
        period: Number of periods for the EMA.

    Returns:
        A pandas Series the same length as `closes`, with NaN for the
        first `period - 1` positions.
    """
    validate_period(period)
    series = to_series(closes, "close")
    validate_length(series, period, "EMA")

    values = series.to_numpy(dtype=float)
    result = np.full(len(values), np.nan)

    multiplier = 2.0 / (period + 1)
    result[period - 1] = values[:period].mean()

    for i in range(period, len(values)):
        result[i] = (values[i] - result[i - 1]) * multiplier + result[i - 1]

    return pd.Series(result, index=series.index, name=f"EMA_{period}")