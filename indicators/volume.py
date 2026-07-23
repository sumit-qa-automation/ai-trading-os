"""
indicators/volume.py
=========================
Volume-based indicators.

Contains:
    - VWAP (Volume Weighted Average Price)
    - OBV (On Balance Volume)
    - CMF (Chaikin Money Flow)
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


def vwap(
    highs: Any,
    lows: Any,
    closes: Any,
    volumes: Any,
) -> pd.Series:
    """
    Volume Weighted Average Price (VWAP).

    Formula:

        Typical Price = (High + Low + Close) / 3

        VWAP =
        Cumulative(Typical Price × Volume)
        ----------------------------------
            Cumulative Volume

    Parameters
    ----------
    highs
        High prices.

    lows
        Low prices.

    closes
        Closing prices.

    volumes
        Trading volume.

    Returns
    -------
    pandas.Series
        VWAP values.
    """

    high = to_series(highs, "high")
    low = to_series(lows, "low")
    close = to_series(closes, "close")
    volume = to_series(volumes, "volume")

    validate_equal_length(
        high,
        low,
        close,
        volume,
        indicator_name="VWAP",
    )

    validate_length(close, 1, "VWAP")

    typical_price = (high + low + close) / 3.0

    cumulative_tp_volume = (typical_price * volume).cumsum()
    cumulative_volume = volume.cumsum()

    result = cumulative_tp_volume / cumulative_volume
    result.name = "VWAP"

    return result
    
def obv(
    closes: Any,
    volumes: Any,
) -> pd.Series:
    """
    On Balance Volume (OBV).

    OBV is a cumulative volume indicator that attempts to measure buying
    and selling pressure.

    Rules
    -----
    If Close_today > Close_yesterday:
        OBV = Previous OBV + Volume

    If Close_today < Close_yesterday:
        OBV = Previous OBV - Volume

    If Close_today == Close_yesterday:
        OBV = Previous OBV

    Parameters
    ----------
    closes
        Closing prices (oldest first).

    volumes
        Trading volumes.

    Returns
    -------
    pandas.Series
        OBV values.
    """

    close = to_series(closes, "close")
    volume = to_series(volumes, "volume")

    validate_equal_length(
        close,
        volume,
        indicator_name="OBV",
    )

    validate_length(close, 2, "OBV")

    close_values = close.to_numpy(dtype=float)
    volume_values = volume.to_numpy(dtype=float)

    result = np.zeros(len(close_values), dtype=float)

    # Standard OBV starts from zero.
    result[0] = 0.0

    for i in range(1, len(close_values)):
        if close_values[i] > close_values[i - 1]:
            result[i] = result[i - 1] + volume_values[i]

        elif close_values[i] < close_values[i - 1]:
            result[i] = result[i - 1] - volume_values[i]

        else:
            result[i] = result[i - 1]

    return pd.Series(
        result,
        index=close.index,
        name="OBV",
    )
   
def cmf(
    highs: Any,
    lows: Any,
    closes: Any,
    volumes: Any,
    period: int = 20,
) -> pd.Series:
    """
    Chaikin Money Flow (CMF).

    CMF measures buying and selling pressure over a specified period
    using both price and volume.

    Formula
    -------
    Money Flow Multiplier (MFM):

        ((Close - Low) - (High - Close))
        --------------------------------
             (High - Low)

    Money Flow Volume (MFV):

        MFM × Volume

    CMF:

        Rolling Sum(MFV)
        ----------------
        Rolling Sum(Volume)

    Parameters
    ----------
    highs
        High prices.

    lows
        Low prices.

    closes
        Closing prices.

    volumes
        Trading volumes.

    period
        Rolling lookback period.
        Default is 20.

    Returns
    -------
    pandas.Series
        Chaikin Money Flow values.
    """

    validate_period(period)

    high = to_series(highs, "high")
    low = to_series(lows, "low")
    close = to_series(closes, "close")
    volume = to_series(volumes, "volume")

    validate_equal_length(
        high,
        low,
        close,
        volume,
        indicator_name="CMF",
    )

    validate_length(close, period, "CMF")

    price_range = high - low

    # Prevent division by zero for flat candles.
    multiplier = pd.Series(
        np.where(
            price_range == 0,
            0.0,
            ((close - low) - (high - close)) / price_range,
        ),
        index=close.index,
    )

    money_flow_volume = multiplier * volume

    rolling_mfv = money_flow_volume.rolling(
        window=period,
        min_periods=period,
    ).sum()

    rolling_volume = volume.rolling(
        window=period,
        min_periods=period,
    ).sum()

    result = rolling_mfv / rolling_volume
    result.name = f"CMF_{period}"

    return result