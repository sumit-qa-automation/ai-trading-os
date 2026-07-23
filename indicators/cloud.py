"""
indicators/cloud.py
==================

Cloud-based indicators.

Contains:
    - Ichimoku Cloud
"""

from __future__ import annotations

from typing import Any

import pandas as pd

from indicators.utils import (
    to_series,
    validate_length,
    validate_period,
)


def ichimoku_cloud(
    highs: Any,
    lows: Any,
    closes: Any,
    tenkan_period: int = 9,
    kijun_period: int = 26,
    senkou_b_period: int = 52,
) -> pd.DataFrame:
    """
    Ichimoku Cloud.

    Components
    ----------
    Tenkan-sen (Conversion Line)

        (9-period High + 9-period Low) / 2

    Kijun-sen (Base Line)

        (26-period High + 26-period Low) / 2

    Senkou Span A (Leading Span A)

        (Tenkan + Kijun) / 2
        shifted forward by 26 periods

    Senkou Span B (Leading Span B)

        (52-period High + 52-period Low) / 2
        shifted forward by 26 periods

    Chikou Span (Lagging Span)

        Close shifted backward by 26 periods

    Parameters
    ----------
    highs
        High prices.

    lows
        Low prices.

    closes
        Closing prices.

    tenkan_period
        Default is 9.

    kijun_period
        Default is 26.

    senkou_b_period
        Default is 52.

    Returns
    -------
    pandas.DataFrame
        Columns:

        tenkan
        kijun
        senkou_a
        senkou_b
        chikou
    """

    validate_period(tenkan_period)
    validate_period(kijun_period)
    validate_period(senkou_b_period)

    high = to_series(highs, "high")
    low = to_series(lows, "low")
    close = to_series(closes, "close")

    validate_length(
        close,
        senkou_b_period,
        "Ichimoku Cloud",
    )

    tenkan = (
        high.rolling(
            window=tenkan_period,
            min_periods=tenkan_period,
        ).max()
        +
        low.rolling(
            window=tenkan_period,
            min_periods=tenkan_period,
        ).min()
    ) / 2

    kijun = (
        high.rolling(
            window=kijun_period,
            min_periods=kijun_period,
        ).max()
        +
        low.rolling(
            window=kijun_period,
            min_periods=kijun_period,
        ).min()
    ) / 2

    senkou_a = ((tenkan + kijun) / 2).shift(kijun_period)

    senkou_b = (
        (
            high.rolling(
                window=senkou_b_period,
                min_periods=senkou_b_period,
            ).max()
            +
            low.rolling(
                window=senkou_b_period,
                min_periods=senkou_b_period,
            ).min()
        )
        / 2
    ).shift(kijun_period)

    chikou = close.shift(-kijun_period)

    return pd.DataFrame(
        {
            "tenkan": tenkan,
            "kijun": kijun,
            "senkou_a": senkou_a,
            "senkou_b": senkou_b,
            "chikou": chikou,
        }
    )