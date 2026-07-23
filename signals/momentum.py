"""Momentum-based signal generators.

Converts pre-computed momentum indicator outputs (RSI, MACD, Stochastic,
CCI) into standardized Signal objects. Contains no indicator math.
"""

import pandas as pd

from signals.enums import SignalDirection
from signals.models import Signal
from signals.utils import (
    clamp,
    detect_crossover,
    detect_crossunder,
    last_valid,
    validate_numeric,
    validate_series,
    validate_series_pair,
)


def rsi_signal(rsi: pd.Series, oversold: float = 30.0, overbought: float = 70.0) -> Signal:
    """Generate a signal from an RSI reading.

    RSI below `oversold` produces BUY. RSI above `overbought` produces SELL.
    Otherwise, HOLD.

    Args:
        rsi: Series of RSI values (expected range 0-100).
        oversold: Threshold below which RSI is considered oversold.
        overbought: Threshold above which RSI is considered overbought.

    Returns:
        A Signal describing the current RSI state.

    Raises:
        TypeError: If rsi is not a pandas Series.
        ValueError: If rsi is empty, or thresholds are invalid/inverted.
    """
    validate_series(rsi, "rsi")
    oversold = validate_numeric(oversold, "oversold")
    overbought = validate_numeric(overbought, "overbought")
    if not (0.0 <= oversold < overbought <= 100.0):
        raise ValueError("thresholds must satisfy 0 <= oversold < overbought <= 100")

    value = last_valid(rsi, "rsi")

    if value <= oversold:
        direction = SignalDirection.BUY
        reason = f"RSI ({value:.2f}) at or below oversold threshold ({oversold})"
        strength = clamp((oversold - value) / oversold + 0.3) if oversold > 0 else 0.5
    elif value >= overbought:
        direction = SignalDirection.SELL
        reason = f"RSI ({value:.2f}) at or above overbought threshold ({overbought})"
        strength = clamp((value - overbought) / (100 - overbought) + 0.3)
    else:
        direction = SignalDirection.HOLD
        reason = f"RSI ({value:.2f}) within neutral range"
        strength = 0.0

    return Signal(
        direction=direction,
        indicator_name="RSI",
        signal_strength=strength,
        value=value,
        reason=reason,
    )


def macd_signal(macd_line: pd.Series, signal_line: pd.Series) -> Signal:
    """Generate a signal from a MACD line / signal line crossover.

    MACD crossing above its signal line produces BUY.
    MACD crossing below its signal line produces SELL.
    Otherwise, HOLD.

    Args:
        macd_line: Series of MACD line values.
        signal_line: Series of MACD signal line values.

    Returns:
        A Signal describing the current MACD state.

    Raises:
        TypeError: If inputs are not pandas Series.
        ValueError: If series are empty, mismatched in length, or too short.
    """
    validate_series_pair(macd_line, signal_line, "macd_line", "signal_line")

    macd_value = last_valid(macd_line, "macd_line")
    signal_value = last_valid(signal_line, "signal_line")
    histogram = macd_value - signal_value

    if detect_crossover(macd_line, signal_line):
        direction = SignalDirection.BUY
        reason = "MACD line crossed above signal line"
        strength = clamp(0.5 + abs(histogram))
    elif detect_crossunder(macd_line, signal_line):
        direction = SignalDirection.SELL
        reason = "MACD line crossed below signal line"
        strength = clamp(0.5 + abs(histogram))
    else:
        direction = SignalDirection.HOLD
        reason = "No MACD/signal crossover detected"
        strength = 0.0

    return Signal(
        direction=direction,
        indicator_name="MACD",
        signal_strength=strength,
        value={"macd": macd_value, "signal": signal_value, "histogram": histogram},
        reason=reason,
    )


def stochastic_signal(
    percent_k: pd.Series, percent_d: pd.Series, oversold: float = 20.0, overbought: float = 80.0
) -> Signal:
    """Generate a signal from Stochastic %K/%D values.

    %K at or below `oversold` (with %K >= %D, i.e. turning up) produces BUY.
    %K at or above `overbought` (with %K <= %D, i.e. turning down) produces
    SELL. Otherwise, HOLD.

    Args:
        percent_k: Series of %K values (expected range 0-100).
        percent_d: Series of %D (signal) values (expected range 0-100).
        oversold: Threshold below which the oscillator is oversold.
        overbought: Threshold above which the oscillator is overbought.

    Returns:
        A Signal describing the current Stochastic state.

    Raises:
        TypeError: If inputs are not pandas Series.
        ValueError: If series are empty/mismatched, or thresholds invalid.
    """
    validate_series_pair(percent_k, percent_d, "percent_k", "percent_d")
    oversold = validate_numeric(oversold, "oversold")
    overbought = validate_numeric(overbought, "overbought")
    if not (0.0 <= oversold < overbought <= 100.0):
        raise ValueError("thresholds must satisfy 0 <= oversold < overbought <= 100")

    k_value = last_valid(percent_k, "percent_k")
    d_value = last_valid(percent_d, "percent_d")

    if k_value <= oversold and k_value >= d_value:
        direction = SignalDirection.BUY
        reason = f"%K ({k_value:.2f}) oversold and turning up above %D ({d_value:.2f})"
        strength = clamp((oversold - k_value) / oversold + 0.3) if oversold > 0 else 0.5
    elif k_value >= overbought and k_value <= d_value:
        direction = SignalDirection.SELL
        reason = f"%K ({k_value:.2f}) overbought and turning down below %D ({d_value:.2f})"
        strength = clamp((k_value - overbought) / (100 - overbought) + 0.3)
    else:
        direction = SignalDirection.HOLD
        reason = f"%K ({k_value:.2f}) / %D ({d_value:.2f}) show no actionable extreme"
        strength = 0.0

    return Signal(
        direction=direction,
        indicator_name="STOCHASTIC",
        signal_strength=strength,
        value={"percent_k": k_value, "percent_d": d_value},
        reason=reason,
    )


def cci_signal(cci: pd.Series, oversold: float = -100.0, overbought: float = 100.0) -> Signal:
    """Generate a signal from a CCI reading.

    CCI at or below `oversold` produces BUY. CCI at or above `overbought`
    produces SELL. Otherwise, HOLD.

    Args:
        cci: Series of CCI values.
        oversold: Threshold below (or at) which CCI is considered oversold.
        overbought: Threshold above (or at) which CCI is considered
            overbought.

    Returns:
        A Signal describing the current CCI state.

    Raises:
        TypeError: If cci is not a pandas Series.
        ValueError: If cci is empty, or thresholds are inverted.
    """
    validate_series(cci, "cci")
    oversold = validate_numeric(oversold, "oversold")
    overbought = validate_numeric(overbought, "overbought")
    if not (oversold < overbought):
        raise ValueError("oversold must be less than overbought")

    value = last_valid(cci, "cci")

    if value <= oversold:
        direction = SignalDirection.BUY
        reason = f"CCI ({value:.2f}) at or below oversold threshold ({oversold})"
        strength = clamp(abs(value - oversold) / 100 + 0.3)
    elif value >= overbought:
        direction = SignalDirection.SELL
        reason = f"CCI ({value:.2f}) at or above overbought threshold ({overbought})"
        strength = clamp(abs(value - overbought) / 100 + 0.3)
    else:
        direction = SignalDirection.HOLD
        reason = f"CCI ({value:.2f}) within neutral range"
        strength = 0.0

    return Signal(
        direction=direction,
        indicator_name="CCI",
        signal_strength=strength,
        value=value,
        reason=reason,
    )