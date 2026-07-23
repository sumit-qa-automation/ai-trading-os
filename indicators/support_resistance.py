"""
indicators/support_resistance.py
================================

Support & Resistance indicators.

Contains:
    - Pivot Points
    - Donchian Channel
    - Fibonacci Retracement Levels
"""

from __future__ import annotations

from typing import Any

import pandas as pd

from indicators.utils import (
    to_series,
    validate_equal_length,
    validate_length,
)


def pivot_points(
    highs: Any,
    lows: Any,
    closes: Any,
) -> pd.DataFrame:
    """
    Classic Pivot Points.

    Formula
    -------

    PP = (High + Low + Close) / 3

    R1 = 2 * PP - Low
    S1 = 2 * PP - High

    R2 = PP + (High - Low)
    S2 = PP - (High - Low)

    R3 = High + 2 * (PP - Low)
    S3 = Low - 2 * (High - PP)

    Parameters
    ----------
    highs
        High prices.

    lows
        Low prices.

    closes
        Closing prices.

    Returns
    -------
    pandas.DataFrame

        Columns:
            pivot
            r1
            r2
            r3
            s1
            s2
            s3
    """

    high = to_series(highs, "high")
    low = to_series(lows, "low")
    close = to_series(closes, "close")

    validate_equal_length(
        high,
        low,
        close,
        indicator_name="Pivot Points",
    )

    validate_length(close, 1, "Pivot Points")

    pivot = (high + low + close) / 3.0

    r1 = (2 * pivot) - low
    s1 = (2 * pivot) - high

    r2 = pivot + (high - low)
    s2 = pivot - (high - low)

    r3 = high + 2 * (pivot - low)
    s3 = low - 2 * (high - pivot)

    return pd.DataFrame(
        {
            "pivot": pivot,
            "r1": r1,
            "r2": r2,
            "r3": r3,
            "s1": s1,
            "s2": s2,
            "s3": s3,
        }
    )

def donchian_channel(
    highs: Any,
    lows: Any,
    period: int = 20,
) -> pd.DataFrame:
    """
    Donchian Channel.

    The Donchian Channel is a volatility indicator that consists of:

        Upper Band  = Highest High over N periods
        Lower Band  = Lowest Low over N periods
        Middle Band = (Upper Band + Lower Band) / 2

    Parameters
    ----------
    highs
        High prices.

    lows
        Low prices.

    period
        Rolling lookback period.
        Default is 20.

    Returns
    -------
    pandas.DataFrame

        Columns:
            upper
            middle
            lower
    """

    from indicators.utils import validate_period

    validate_period(period)

    high = to_series(highs, "high")
    low = to_series(lows, "low")

    validate_equal_length(
        high,
        low,
        indicator_name="Donchian Channel",
    )

    validate_length(high, period, "Donchian Channel")

    upper = high.rolling(
        window=period,
        min_periods=period,
    ).max()

    lower = low.rolling(
        window=period,
        min_periods=period,
    ).min()

    middle = (upper + lower) / 2.0

    return pd.DataFrame(
        {
            "upper": upper,
            "middle": middle,
            "lower": lower,
        }
    )

def fibonacci_levels(
    high: float,
    low: float,
) -> pd.Series:
    """
    Fibonacci Retracement Levels.

    Calculates the standard Fibonacci retracement levels between
    a swing high and a swing low.

    Levels
    ------
    0.0%
    23.6%
    38.2%
    50.0%
    61.8%
    78.6%
    100.0%

    Parameters
    ----------
    high
        Swing high price.

    low
        Swing low price.

    Returns
    -------
    pandas.Series
        Fibonacci retracement levels.
    """

    if high <= low:
        raise ValueError(
            "Fibonacci Levels: 'high' must be greater than 'low'."
        )

    diff = high - low

    levels = {
        "0.0%": high,
        "23.6%": high - (0.236 * diff),
        "38.2%": high - (0.382 * diff),
        "50.0%": high - (0.500 * diff),
        "61.8%": high - (0.618 * diff),
        "78.6%": high - (0.786 * diff),
        "100.0%": low,
    }

    return pd.Series(
        levels,
        name="FibonacciLevels",
    )        