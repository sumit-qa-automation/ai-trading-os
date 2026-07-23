"""Ichimoku Cloud signal generation.

Converts pre-computed Ichimoku component series into a standardized Signal
object. Contains no indicator math.
"""

import pandas as pd

from signals.enums import SignalDirection
from signals.models import Signal
from signals.utils import clamp, last_valid, validate_series


def ichimoku_signal(
    price: pd.Series,
    senkou_span_a: pd.Series,
    senkou_span_b: pd.Series,
    tenkan_sen: pd.Series,
    kijun_sen: pd.Series,
) -> Signal:
    """Generate a signal from the full Ichimoku Cloud picture.

    Combines two conditions:
      1. Price's position relative to the cloud (span A / span B):
         above the cloud is bullish, below is bearish, inside is neutral.
      2. Tenkan-sen / Kijun-sen relationship: Tenkan above Kijun is
         bullish confirmation, Tenkan below Kijun is bearish confirmation.

    BUY requires price above the cloud AND Tenkan above Kijun.
    SELL requires price below the cloud AND Tenkan below Kijun.
    Any other combination produces HOLD (mixed/inconclusive signal).

    Args:
        price: Series of closing prices.
        senkou_span_a: Series of Ichimoku Senkou Span A values.
        senkou_span_b: Series of Ichimoku Senkou Span B values.
        tenkan_sen: Series of Ichimoku Tenkan-sen (conversion line) values.
        kijun_sen: Series of Ichimoku Kijun-sen (base line) values.

    Returns:
        A Signal describing the current Ichimoku state.

    Raises:
        TypeError: If any input is not a pandas Series.
        ValueError: If any series is empty or lengths are mismatched.
    """
    series_map = {
        "price": price,
        "senkou_span_a": senkou_span_a,
        "senkou_span_b": senkou_span_b,
        "tenkan_sen": tenkan_sen,
        "kijun_sen": kijun_sen,
    }
    for name, series in series_map.items():
        validate_series(series, name)

    lengths = {len(series) for series in series_map.values()}
    if len(lengths) > 1:
        raise ValueError("all input series must be the same length")

    price_value = last_valid(price, "price")
    span_a_value = last_valid(senkou_span_a, "senkou_span_a")
    span_b_value = last_valid(senkou_span_b, "senkou_span_b")
    tenkan_value = last_valid(tenkan_sen, "tenkan_sen")
    kijun_value = last_valid(kijun_sen, "kijun_sen")

    cloud_top = max(span_a_value, span_b_value)
    cloud_bottom = min(span_a_value, span_b_value)
    cloud_thickness = cloud_top - cloud_bottom

    price_above_cloud = price_value > cloud_top
    price_below_cloud = price_value < cloud_bottom
    tenkan_above_kijun = tenkan_value > kijun_value
    tenkan_below_kijun = tenkan_value < kijun_value

    if price_above_cloud and tenkan_above_kijun:
        direction = SignalDirection.BUY
        reason = "Price above the cloud with Tenkan-sen above Kijun-sen"
        distance = price_value - cloud_top
        strength = clamp(0.5 + (distance / cloud_thickness if cloud_thickness > 0 else 0.1))
    elif price_below_cloud and tenkan_below_kijun:
        direction = SignalDirection.SELL
        reason = "Price below the cloud with Tenkan-sen below Kijun-sen"
        distance = cloud_bottom - price_value
        strength = clamp(0.5 + (distance / cloud_thickness if cloud_thickness > 0 else 0.1))
    else:
        direction = SignalDirection.HOLD
        reason = "Price/cloud and Tenkan/Kijun relationships are not aligned"
        strength = 0.0

    return Signal(
        direction=direction,
        indicator_name="ICHIMOKU",
        signal_strength=strength,
        value={
            "price": price_value,
            "senkou_span_a": span_a_value,
            "senkou_span_b": span_b_value,
            "tenkan_sen": tenkan_value,
            "kijun_sen": kijun_value,
        },
        reason=reason,
    )