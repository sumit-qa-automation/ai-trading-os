"""Support & resistance based signal generators.

Converts pre-computed support/resistance indicator outputs (Donchian
Channels, Pivot Points, Fibonacci levels) into standardized Signal objects.
Contains no indicator math.
"""

import pandas as pd

from signals.enums import SignalDirection
from signals.models import Signal
from signals.utils import clamp, last_valid, validate_numeric, validate_series


def donchian_breakout_signal(
    price: pd.Series, upper_channel: pd.Series, lower_channel: pd.Series
) -> Signal:
    """Generate a signal from a Donchian Channel breakout.

    Price closing above the upper channel produces BUY. Price closing below
    the lower channel produces SELL. Otherwise, HOLD.

    Args:
        price: Series of closing prices.
        upper_channel: Series of Donchian upper channel values.
        lower_channel: Series of Donchian lower channel values.

    Returns:
        A Signal describing the current Donchian breakout state.

    Raises:
        TypeError: If inputs are not pandas Series.
        ValueError: If series are empty/mismatched, or channel is inverted.
    """
    validate_series(price, "price")
    validate_series(upper_channel, "upper_channel")
    validate_series(lower_channel, "lower_channel")
    if not (len(price) == len(upper_channel) == len(lower_channel)):
        raise ValueError("price, upper_channel, and lower_channel must be the same length")

    price_value = last_valid(price, "price")
    upper_value = last_valid(upper_channel, "upper_channel")
    lower_value = last_valid(lower_channel, "lower_channel")

    if lower_value > upper_value:
        raise ValueError("lower_channel must not exceed upper_channel")

    channel_width = upper_value - lower_value

    if price_value >= upper_value:
        direction = SignalDirection.BUY
        reason = f"Price ({price_value:.4f}) broke out at/above upper channel ({upper_value:.4f})"
        strength = clamp(0.5 + (price_value - upper_value) / channel_width) if channel_width > 0 else 0.5
    elif price_value <= lower_value:
        direction = SignalDirection.SELL
        reason = f"Price ({price_value:.4f}) broke out at/below lower channel ({lower_value:.4f})"
        strength = clamp(0.5 + (lower_value - price_value) / channel_width) if channel_width > 0 else 0.5
    else:
        direction = SignalDirection.HOLD
        reason = f"Price ({price_value:.4f}) remains within Donchian channel"
        strength = 0.0

    return Signal(
        direction=direction,
        indicator_name="DONCHIAN_BREAKOUT",
        signal_strength=strength,
        value={"price": price_value, "upper_channel": upper_value, "lower_channel": lower_value},
        reason=reason,
    )


def pivot_reversal_signal(
    price: pd.Series, pivot: float, support1: float, resistance1: float
) -> Signal:
    """Generate a signal from price's reaction near classic pivot levels.

    Price at or below support1 produces BUY (expected bounce). Price at or
    above resistance1 produces SELL (expected rejection). Otherwise, HOLD.

    Args:
        price: Series of closing prices.
        pivot: The central pivot point level.
        support1: The first support level (S1). Must be below pivot.
        resistance1: The first resistance level (R1). Must be above pivot.

    Returns:
        A Signal describing price's reaction to the pivot levels.

    Raises:
        TypeError: If price is not a pandas Series, or levels are not numeric.
        ValueError: If price is empty, or levels are not ordered
            support1 < pivot < resistance1.
    """
    validate_series(price, "price")
    pivot = validate_numeric(pivot, "pivot")
    support1 = validate_numeric(support1, "support1")
    resistance1 = validate_numeric(resistance1, "resistance1")
    if not (support1 < pivot < resistance1):
        raise ValueError("levels must satisfy support1 < pivot < resistance1")

    price_value = last_valid(price, "price")
    support_distance = pivot - support1
    resistance_distance = resistance1 - pivot

    if price_value <= support1:
        direction = SignalDirection.BUY
        reason = f"Price ({price_value:.4f}) at or below S1 ({support1:.4f}); bounce expected"
        strength = clamp(0.5 + (support1 - price_value) / support_distance) if support_distance > 0 else 0.5
    elif price_value >= resistance1:
        direction = SignalDirection.SELL
        reason = f"Price ({price_value:.4f}) at or above R1 ({resistance1:.4f}); rejection expected"
        strength = (
            clamp(0.5 + (price_value - resistance1) / resistance_distance)
            if resistance_distance > 0
            else 0.5
        )
    else:
        direction = SignalDirection.HOLD
        reason = f"Price ({price_value:.4f}) trading between S1 and R1"
        strength = 0.0

    return Signal(
        direction=direction,
        indicator_name="PIVOT_REVERSAL",
        signal_strength=strength,
        value={
            "price": price_value,
            "pivot": pivot,
            "support1": support1,
            "resistance1": resistance1,
        },
        reason=reason,
    )


def fibonacci_reaction_signal(
    price: pd.Series, fib_levels: dict, tolerance_pct: float = 0.003
) -> Signal:
    """Generate a signal from price's reaction near a Fibonacci retracement level.

    Fibonacci levels are conventionally interpreted as follows: shallow
    retracement levels (closer to 0.0) sit nearer the recent high, and deep
    retracement levels (closer to 1.0) sit nearer the recent low. When price
    is trading within `tolerance_pct` of a level at or below the 0.5 level,
    that is treated as a potential support reaction (BUY). When price is
    within tolerance of a level at or above the 0.5 level, that is treated
    as a potential resistance reaction (SELL). If price isn't near any
    level, HOLD.

    Args:
        price: Series of closing prices.
        fib_levels: Mapping of retracement ratio (e.g. 0.236, 0.382, 0.5,
            0.618, 0.786) to its corresponding price level. Must be
            non-empty.
        tolerance_pct: How close (as a fraction of price) counts as "at"
            a level. Must be positive.

    Returns:
        A Signal describing price's reaction to the nearest Fibonacci level.

    Raises:
        TypeError: If price is not a pandas Series, or fib_levels is not a
            dict.
        ValueError: If price is empty, fib_levels is empty, or contains
            non-numeric entries.
    """
    validate_series(price, "price")
    if not isinstance(fib_levels, dict):
        raise TypeError("fib_levels must be a dict")
    if not fib_levels:
        raise ValueError("fib_levels must not be empty")
    tolerance_pct = validate_numeric(tolerance_pct, "tolerance_pct")
    if tolerance_pct <= 0:
        raise ValueError("tolerance_pct must be positive")

    validated_levels = {
        validate_numeric(ratio, "fib ratio"): validate_numeric(level, "fib level")
        for ratio, level in fib_levels.items()
    }

    price_value = last_valid(price, "price")

    nearest_ratio, nearest_level = min(
        validated_levels.items(), key=lambda item: abs(item[1] - price_value)
    )
    distance_pct = (
        abs(price_value - nearest_level) / nearest_level if nearest_level != 0 else float("inf")
    )

    if distance_pct > tolerance_pct:
        direction = SignalDirection.HOLD
        reason = (
            f"Price ({price_value:.4f}) is not within tolerance of any Fibonacci level "
            f"(nearest: {nearest_ratio} at {nearest_level:.4f})"
        )
        strength = 0.0
    elif nearest_ratio <= 0.5:
        direction = SignalDirection.BUY
        reason = f"Price ({price_value:.4f}) reacting near Fib {nearest_ratio} support ({nearest_level:.4f})"
        strength = clamp(0.5 + (tolerance_pct - distance_pct) / tolerance_pct * 0.5)
    else:
        direction = SignalDirection.SELL
        reason = f"Price ({price_value:.4f}) reacting near Fib {nearest_ratio} resistance ({nearest_level:.4f})"
        strength = clamp(0.5 + (tolerance_pct - distance_pct) / tolerance_pct * 0.5)

    return Signal(
        direction=direction,
        indicator_name="FIBONACCI_REACTION",
        signal_strength=strength,
        value={"price": price_value, "nearest_ratio": nearest_ratio, "nearest_level": nearest_level},
        reason=reason,
    )