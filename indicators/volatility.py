"""
indicators/volatility.py
==========================
Volatility indicators: ATR and Bollinger Bands.
"""

from __future__ import annotations

from typing import Any

import numpy as np
import pandas as pd

from indicators.utils import (
    to_series,
    validate_equal_length,
    validate_length,
    validate_period,
)


def atr(highs: Any, lows: Any, closes: Any, period: int = 14) -> pd.Series:
    """
    Average True Range, using Wilder's original smoothing method.

    True Range (per bar) is the greatest of:
        - high - low
        - abs(high - previous close)
        - abs(low - previous close)

    ATR seeds with a simple average of the first `period` True Range
    values, then smooths with the same recursive method as RSI:
        ATR_today = (ATR_yesterday * (period - 1) + TR_today) / period

    Args:
        highs: Sequence of high prices (oldest first).
        lows: Sequence of low prices (oldest first).
        closes: Sequence of closing prices (oldest first).
        period: Lookback period (Wilder's default is 14).

    Returns:
        A pandas Series the same length as the inputs. The first
        `period` positions are NaN.
    """
    validate_period(period)
    high = to_series(highs, "high")
    low = to_series(lows, "low")
    close = to_series(closes, "close")
    validate_equal_length(high, low, close, indicator_name="ATR")
    validate_length(close, period + 1, "ATR")

    prev_close = close.shift(1)
    tr1 = high - low
    tr2 = (high - prev_close).abs()
    tr3 = (low - prev_close).abs()
    true_range = pd.concat([tr1, tr2, tr3], axis=1).max(axis=1).to_numpy()

    n = len(close)
    result = np.full(n, np.nan)

    # true_range[0] is NaN (no previous close); seed covers indices 1..period
    result[period] = np.nanmean(true_range[1 : period + 1])

    for i in range(period + 1, n):
        result[i] = (result[i - 1] * (period - 1) + true_range[i]) / period

    return pd.Series(result, index=close.index, name=f"ATR_{period}")


def bollinger_bands(
    closes: Any, period: int = 20, num_std: float = 2.0
) -> pd.DataFrame:
    """
    Bollinger Bands.

        Middle Band = SMA(period)
        Upper Band  = Middle Band + num_std * rolling standard deviation
        Lower Band  = Middle Band - num_std * rolling standard deviation

    The rolling standard deviation uses the POPULATION formula (ddof=0),
    matching the standard Bollinger Bands definition (and most charting
    platforms), not the sample standard deviation.

    Args:
        closes: Sequence of closing prices (oldest first).
        period: Lookback period (standard default: 20).
        num_std: Number of standard deviations for the bands
            (standard default: 2.0).

    Returns:
        A DataFrame with columns "middle", "upper", "lower".
    """
    validate_period(period)
    if num_std <= 0:
        raise ValueError(f"num_std must be positive, got {num_std}")

    series = to_series(closes, "close")
    validate_length(series, period, "Bollinger Bands")

    middle = series.rolling(window=period, min_periods=period).mean()
    std = series.rolling(window=period, min_periods=period).std(ddof=0)

    upper = middle + num_std * std
    lower = middle - num_std * std

    return pd.DataFrame({"middle": middle, "upper": upper, "lower": lower})