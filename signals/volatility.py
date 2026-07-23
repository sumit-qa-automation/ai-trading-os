"""Volatility-based signal generators.

Converts pre-computed volatility band/channel indicator outputs (Bollinger
Bands, Keltner Channels) into standardized Signal objects. Contains no
indicator math.
"""

import pandas as pd

from signals.enums import SignalDirection
from signals.models import Signal
from signals.utils import clamp, last_valid, validate_series


def _band_breakout(
    price: pd.Series,
    upper_band: pd.Series,
    lower_band: pd.Series,
    indicator_name: str,
) -> Signal:
    """Shared breakout logic for band/channel-style volatility indicators.

    Price closing above the upper band produces BUY (bullish breakout).
    Price closing below the lower band produces SELL (bearish breakout).
    Otherwise, HOLD.
    """
    validate_series(price, "price")
    validate_series(upper_band, "upper_band")
    validate_series(lower_band, "lower_band")
    if not (len(price) == len(upper_band) == len(lower_band)):
        raise ValueError("price, upper_band, and lower_band must be the same length")

    price_value = last_valid(price, "price")
    upper_value = last_valid(upper_band, "upper_band")
    lower_value = last_valid(lower_band, "lower_band")

    if lower_value > upper_value:
        raise ValueError("lower_band must not exceed upper_band")

    band_width = upper_value - lower_value

    if price_value > upper_value:
        direction = SignalDirection.BUY
        reason = f"Price ({price_value:.4f}) broke above upper band ({upper_value:.4f})"
        strength = clamp((price_value - upper_value) / band_width + 0.3) if band_width > 0 else 0.5
    elif price_value < lower_value:
        direction = SignalDirection.SELL
        reason = f"Price ({price_value:.4f}) broke below lower band ({lower_value:.4f})"
        strength = clamp((lower_value - price_value) / band_width + 0.3) if band_width > 0 else 0.5
    else:
        direction = SignalDirection.HOLD
        reason = f"Price ({price_value:.4f}) remains within band"
        strength = 0.0

    return Signal(
        direction=direction,
        indicator_name=indicator_name,
        signal_strength=strength,
        value={"price": price_value, "upper_band": upper_value, "lower_band": lower_value},
        reason=reason,
    )


def bollinger_breakout_signal(
    price: pd.Series, upper_band: pd.Series, lower_band: pd.Series
) -> Signal:
    """Generate a signal from a Bollinger Band breakout.

    Args:
        price: Series of closing prices.
        upper_band: Series of Bollinger upper band values.
        lower_band: Series of Bollinger lower band values.

    Returns:
        A Signal describing the current Bollinger breakout state.

    Raises:
        TypeError: If inputs are not pandas Series.
        ValueError: If series are empty/mismatched, or bands are inverted.
    """
    return _band_breakout(price, upper_band, lower_band, "BOLLINGER_BREAKOUT")


def keltner_breakout_signal(
    price: pd.Series, upper_channel: pd.Series, lower_channel: pd.Series
) -> Signal:
    """Generate a signal from a Keltner Channel breakout.

    Args:
        price: Series of closing prices.
        upper_channel: Series of Keltner upper channel values.
        lower_channel: Series of Keltner lower channel values.

    Returns:
        A Signal describing the current Keltner breakout state.

    Raises:
        TypeError: If inputs are not pandas Series.
        ValueError: If series are empty/mismatched, or channel is inverted.
    """
    return _band_breakout(price, upper_channel, lower_channel, "KELTNER_BREAKOUT")