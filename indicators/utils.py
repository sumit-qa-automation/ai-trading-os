"""
indicators/utils.py
=====================
Shared validation and conversion helpers used by every indicator.

Kept separate so each indicator file only contains the actual math,
and all input-validation rules live in exactly one place.
"""

from __future__ import annotations

from typing import Any

import numpy as np
import pandas as pd


class IndicatorInputError(ValueError):
    """Raised when indicator input data is invalid (bad type, too short, etc.)."""


def to_series(data: Any, name: str = "value") -> pd.Series:
    """
    Coerce input (pandas Series, list, tuple, numpy array) into a
    float64 pandas Series.

    Every indicator accepts plain Python lists so callers don't need
    to know pandas to use this module, but internally everything is
    a Series so we get fast, well-tested vectorized operations.
    """
    if isinstance(data, pd.Series):
        series = data.astype(float)
    elif isinstance(data, np.ndarray):
        series = pd.Series(data.astype(float))
    elif isinstance(data, (list, tuple)):
        try:
            series = pd.Series([float(x) for x in data])
        except (TypeError, ValueError) as exc:
            raise IndicatorInputError(
                f"{name} must contain only numeric values"
            ) from exc
    else:
        raise IndicatorInputError(
            f"Unsupported input type for {name}: {type(data).__name__}"
        )

    series.name = name
    return series


def validate_period(period: int, name: str = "period") -> None:
    """Raise IndicatorInputError if `period` is not a positive integer."""
    if not isinstance(period, int) or isinstance(period, bool) or period <= 0:
        raise IndicatorInputError(f"{name} must be a positive integer, got {period!r}")


def validate_length(series: pd.Series, min_length: int, indicator_name: str) -> None:
    """Raise IndicatorInputError if `series` has fewer than `min_length` points."""
    if len(series) < min_length:
        raise IndicatorInputError(
            f"{indicator_name} requires at least {min_length} data points, "
            f"got {len(series)}"
        )


def validate_equal_length(*series_list: pd.Series, indicator_name: str) -> None:
    """Raise IndicatorInputError if the given series don't all have the same length."""
    lengths = {len(s) for s in series_list}
    if len(lengths) > 1:
        raise IndicatorInputError(
            f"{indicator_name} requires all input series to be the same length, "
            f"got lengths {sorted(lengths)}"
        )