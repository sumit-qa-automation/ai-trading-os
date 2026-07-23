"""Volume-based signal generators.

Converts pre-computed volume indicator outputs (VWAP, OBV, CMF) into
standardized Signal objects. Contains no indicator math.
"""

import pandas as pd

from signals.enums import SignalDirection
from signals.models import Signal
from signals.utils import clamp, last_valid, validate_numeric, validate_series


def vwap_signal(price: pd.Series, vwap: pd.Series) -> Signal:
    """Generate a signal from price's position relative to VWAP.

    Price above VWAP produces BUY (bullish, buyers in control relative to
    the volume-weighted average). Price below VWAP produces SELL. Price
    equal to VWAP produces HOLD.

    Args:
        price: Series of closing prices.
        vwap: Series of VWAP values.

    Returns:
        A Signal describing price's relationship to VWAP.

    Raises:
        TypeError: If inputs are not pandas Series.
        ValueError: If series are empty or mismatched in length.
    """
    validate_series(price, "price")
    validate_series(vwap, "vwap")
    if len(price) != len(vwap):
        raise ValueError("price and vwap must be the same length")

    price_value = last_valid(price, "price")
    vwap_value = last_valid(vwap, "vwap")
    deviation_pct = (price_value - vwap_value) / vwap_value if vwap_value != 0 else 0.0

    if price_value > vwap_value:
        direction = SignalDirection.BUY
        reason = f"Price ({price_value:.4f}) trading above VWAP ({vwap_value:.4f})"
        strength = clamp(0.4 + abs(deviation_pct) * 10)
    elif price_value < vwap_value:
        direction = SignalDirection.SELL
        reason = f"Price ({price_value:.4f}) trading below VWAP ({vwap_value:.4f})"
        strength = clamp(0.4 + abs(deviation_pct) * 10)
    else:
        direction = SignalDirection.HOLD
        reason = "Price trading exactly at VWAP"
        strength = 0.0

    return Signal(
        direction=direction,
        indicator_name="VWAP",
        signal_strength=strength,
        value={"price": price_value, "vwap": vwap_value},
        reason=reason,
    )


def obv_trend_signal(obv: pd.Series, lookback: int = 5) -> Signal:
    """Generate a signal from the recent trend of On-Balance Volume.

    Compares the current OBV value to its value `lookback` bars ago. A
    rising OBV suggests accumulation (BUY); a falling OBV suggests
    distribution (SELL). A flat OBV produces HOLD.

    Args:
        obv: Series of OBV values.
        lookback: Number of bars to look back for the trend comparison.
            Must be a positive integer smaller than the length of obv.

    Returns:
        A Signal describing the current OBV trend.

    Raises:
        TypeError: If obv is not a pandas Series, or lookback is not an int.
        ValueError: If obv is too short for the requested lookback.
    """
    validate_series(obv, "obv")
    if not isinstance(lookback, int) or isinstance(lookback, bool):
        raise TypeError("lookback must be an int")
    if lookback < 1:
        raise ValueError("lookback must be a positive integer")

    clean_obv = obv.dropna()
    if len(clean_obv) <= lookback:
        raise ValueError(
            f"obv must contain more than {lookback} non-NaN values to compute a trend"
        )

    current_value = float(clean_obv.iloc[-1])
    past_value = float(clean_obv.iloc[-1 - lookback])
    change = current_value - past_value
    reference = abs(past_value) if past_value != 0 else 1.0

    if change > 0:
        direction = SignalDirection.BUY
        reason = f"OBV rising over the last {lookback} bars (accumulation)"
        strength = clamp(abs(change) / reference)
    elif change < 0:
        direction = SignalDirection.SELL
        reason = f"OBV falling over the last {lookback} bars (distribution)"
        strength = clamp(abs(change) / reference)
    else:
        direction = SignalDirection.HOLD
        reason = f"OBV unchanged over the last {lookback} bars"
        strength = 0.0

    return Signal(
        direction=direction,
        indicator_name="OBV_TREND",
        signal_strength=strength,
        value={"current": current_value, "past": past_value, "change": change},
        reason=reason,
    )


def cmf_signal(cmf: pd.Series, threshold: float = 0.05) -> Signal:
    """Generate a signal from a Chaikin Money Flow reading.

    CMF above `threshold` produces BUY (net buying pressure). CMF below
    `-threshold` produces SELL (net selling pressure). Otherwise, HOLD.

    Args:
        cmf: Series of CMF values (typically in range -1.0 to 1.0).
        threshold: Absolute magnitude required to consider CMF actionable.
            Must be positive.

    Returns:
        A Signal describing the current CMF state.

    Raises:
        TypeError: If cmf is not a pandas Series.
        ValueError: If cmf is empty, or threshold is not positive.
    """
    validate_series(cmf, "cmf")
    threshold = validate_numeric(threshold, "threshold")
    if threshold <= 0:
        raise ValueError("threshold must be positive")

    value = last_valid(cmf, "cmf")

    if value >= threshold:
        direction = SignalDirection.BUY
        reason = f"CMF ({value:.4f}) indicates net buying pressure (>= {threshold})"
        strength = clamp(value / max(threshold, 1e-9) * 0.3)
    elif value <= -threshold:
        direction = SignalDirection.SELL
        reason = f"CMF ({value:.4f}) indicates net selling pressure (<= {-threshold})"
        strength = clamp(abs(value) / max(threshold, 1e-9) * 0.3)
    else:
        direction = SignalDirection.HOLD
        reason = f"CMF ({value:.4f}) within neutral range"
        strength = 0.0

    return Signal(
        direction=direction,
        indicator_name="CMF",
        signal_strength=strength,
        value=value,
        reason=reason,
    )