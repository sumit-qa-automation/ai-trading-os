"""Trend-based signal generators.

Converts pre-computed moving-average indicator outputs into standardized
Signal objects. This module contains no indicator math — it assumes the
caller has already computed the moving averages (e.g. via the Indicators
layer) and hands in the resulting series.
"""

import pandas as pd

from signals.enums import SignalDirection
from signals.models import Signal
from signals.utils import clamp, detect_crossover, detect_crossunder, last_valid, validate_series_pair


def ema_crossover_signal(fast_ema: pd.Series, slow_ema: pd.Series) -> Signal:
    """Generate a signal from a fast/slow EMA crossover.

    A bullish crossover (fast crosses above slow) produces BUY.
    A bearish crossunder (fast crosses below slow) produces SELL.
    Otherwise, HOLD.

    Args:
        fast_ema: Series of the shorter-period EMA.
        slow_ema: Series of the longer-period EMA.

    Returns:
        A Signal describing the current EMA crossover state.

    Raises:
        TypeError: If inputs are not pandas Series.
        ValueError: If series are empty, mismatched in length, or too short.
    """
    validate_series_pair(fast_ema, slow_ema, "fast_ema", "slow_ema")

    fast_value = last_valid(fast_ema, "fast_ema")
    slow_value = last_valid(slow_ema, "slow_ema")
    spread_pct = abs(fast_value - slow_value) / slow_value if slow_value != 0 else 0.0

    if detect_crossover(fast_ema, slow_ema):
        direction = SignalDirection.BUY
        reason = "Fast EMA crossed above slow EMA"
        strength = clamp(0.5 + spread_pct * 10)
    elif detect_crossunder(fast_ema, slow_ema):
        direction = SignalDirection.SELL
        reason = "Fast EMA crossed below slow EMA"
        strength = clamp(0.5 + spread_pct * 10)
    else:
        direction = SignalDirection.HOLD
        reason = "No EMA crossover detected"
        strength = 0.0

    return Signal(
        direction=direction,
        indicator_name="EMA_CROSSOVER",
        signal_strength=strength,
        value={"fast_ema": fast_value, "slow_ema": slow_value},
        reason=reason,
    )


def sma_crossover_signal(fast_sma: pd.Series, slow_sma: pd.Series) -> Signal:
    """Generate a signal from a fast/slow SMA crossover.

    A bullish crossover (fast crosses above slow) produces BUY.
    A bearish crossunder (fast crosses below slow) produces SELL.
    Otherwise, HOLD.

    Args:
        fast_sma: Series of the shorter-period SMA.
        slow_sma: Series of the longer-period SMA.

    Returns:
        A Signal describing the current SMA crossover state.

    Raises:
        TypeError: If inputs are not pandas Series.
        ValueError: If series are empty, mismatched in length, or too short.
    """
    validate_series_pair(fast_sma, slow_sma, "fast_sma", "slow_sma")

    fast_value = last_valid(fast_sma, "fast_sma")
    slow_value = last_valid(slow_sma, "slow_sma")
    spread_pct = abs(fast_value - slow_value) / slow_value if slow_value != 0 else 0.0

    if detect_crossover(fast_sma, slow_sma):
        direction = SignalDirection.BUY
        reason = "Fast SMA crossed above slow SMA"
        strength = clamp(0.5 + spread_pct * 10)
    elif detect_crossunder(fast_sma, slow_sma):
        direction = SignalDirection.SELL
        reason = "Fast SMA crossed below slow SMA"
        strength = clamp(0.5 + spread_pct * 10)
    else:
        direction = SignalDirection.HOLD
        reason = "No SMA crossover detected"
        strength = 0.0

    return Signal(
        direction=direction,
        indicator_name="SMA_CROSSOVER",
        signal_strength=strength,
        value={"fast_sma": fast_value, "slow_sma": slow_value},
        reason=reason,
    )