"""
indicators/momentum.py
========================
Momentum indicators: RSI and MACD.
"""

from __future__ import annotations

from typing import Any

import numpy as np
import pandas as pd

from indicators.trend import ema
from indicators.utils import to_series, validate_length, validate_period


def rsi(closes: Any, period: int = 14) -> pd.Series:
    """
    Relative Strength Index, using Wilder's original smoothing method
    (the industry-standard implementation used by StockCharts,
    TradingView's "RSI" default, and most trading platforms).

    Method (per J. Welles Wilder, "New Concepts in Technical Trading
    Systems", 1978):
        1. First Average Gain = sum of gains over first `period` bars / period
           First Average Loss  = sum of losses over first `period` bars / period
        2. Subsequent averages are smoothed:
           Avg Gain = (previous Avg Gain * (period - 1) + current Gain) / period
           Avg Loss = (previous Avg Loss * (period - 1) + current Loss) / period
        3. RS = Avg Gain / Avg Loss
           RSI = 100 - (100 / (1 + RS))

    Edge cases (per Wilder's original definition):
        - If Avg Loss == 0 and Avg Gain > 0: RSI = 100 (all gains, no losses)
        - If Avg Gain == 0 and Avg Loss == 0: RSI = 50 (no price movement at all)

    Args:
        closes: Sequence of closing prices (oldest first).
        period: Lookback period (Wilder's default is 14).

    Returns:
        A pandas Series the same length as `closes`. The first `period`
        positions are NaN (a delta requires 2 points, and the seed
        average requires `period` deltas).
    """
    validate_period(period)
    series = to_series(closes, "close")
    validate_length(series, period + 1, "RSI")

    deltas = series.diff().to_numpy()
    gains = np.where(deltas > 0, deltas, 0.0)
    losses = np.where(deltas < 0, -deltas, 0.0)

    n = len(series)
    avg_gain = np.full(n, np.nan)
    avg_loss = np.full(n, np.nan)

    # Seed: simple average of the first `period` gains/losses.
    # deltas[0] is always NaN (no previous close to compare to), so the
    # first real delta is at index 1 and the seed covers indices 1..period.
    avg_gain[period] = gains[1 : period + 1].mean()
    avg_loss[period] = losses[1 : period + 1].mean()

    for i in range(period + 1, n):
        avg_gain[i] = (avg_gain[i - 1] * (period - 1) + gains[i]) / period
        avg_loss[i] = (avg_loss[i - 1] * (period - 1) + losses[i]) / period

    result = np.full(n, np.nan)
    for i in range(period, n):
        if avg_loss[i] == 0 and avg_gain[i] == 0:
            result[i] = 50.0  # no price movement at all - neutral by convention
        elif avg_loss[i] == 0:
            result[i] = 100.0  # all gains, zero losses
        else:
            rs = avg_gain[i] / avg_loss[i]
            result[i] = 100 - (100 / (1 + rs))

    return pd.Series(result, index=series.index, name=f"RSI_{period}")


def macd(
    closes: Any,
    fast_period: int = 12,
    slow_period: int = 26,
    signal_period: int = 9,
) -> pd.DataFrame:
    """
    Moving Average Convergence Divergence.

        MACD Line   = EMA(fast_period) - EMA(slow_period)
        Signal Line = EMA(signal_period) of the MACD Line
        Histogram   = MACD Line - Signal Line

    Args:
        closes: Sequence of closing prices (oldest first).
        fast_period: Fast EMA period (standard default: 12).
        slow_period: Slow EMA period (standard default: 26).
        signal_period: Signal line EMA period (standard default: 9).

    Returns:
        A DataFrame with columns "macd", "signal", "histogram", indexed
        the same as the input.
    """
    validate_period(fast_period, "fast_period")
    validate_period(slow_period, "slow_period")
    validate_period(signal_period, "signal_period")
    if fast_period >= slow_period:
        raise ValueError(
            f"fast_period ({fast_period}) must be less than "
            f"slow_period ({slow_period})"
        )

    series = to_series(closes, "close")
    validate_length(series, slow_period, "MACD")

    ema_fast = ema(series, fast_period)
    ema_slow = ema(series, slow_period)
    macd_line = ema_fast - ema_slow

    # The signal line is an EMA of the MACD line, but the MACD line
    # itself starts with NaNs (until slow_period), so we compute the
    # signal EMA only over the valid (non-NaN) portion and then
    # re-align it back onto the full index.
    valid_macd = macd_line.dropna()
    if len(valid_macd) >= signal_period:
        signal_line_valid = ema(valid_macd.reset_index(drop=True), signal_period)
        signal_line = pd.Series(np.nan, index=macd_line.index)
        signal_line.loc[valid_macd.index] = signal_line_valid.to_numpy()
    else:
        signal_line = pd.Series(np.nan, index=macd_line.index)

    histogram = macd_line - signal_line

    return pd.DataFrame(
        {
            "macd": macd_line,
            "signal": signal_line,
            "histogram": histogram,
        }
    )