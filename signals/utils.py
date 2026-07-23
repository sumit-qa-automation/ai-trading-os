"""Shared, pure helper functions for the Signals layer.

No function in this module performs I/O, touches an exchange, or holds
state. Everything here is deterministic and safe to unit test in isolation.
"""

from typing import Union

import pandas as pd

Numeric = Union[int, float]


def validate_numeric(value: Numeric, name: str = "value") -> float:
    """Validate that a value is a finite, non-NaN number.

    Args:
        value: The value to validate.
        name: Name used in error messages, for easier debugging.

    Returns:
        The value cast to float.

    Raises:
        TypeError: If value is not an int or float.
        ValueError: If value is NaN or infinite.
    """
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise TypeError(f"{name} must be an int or float, got {type(value)!r}")

    value_as_float = float(value)
    if pd.isna(value_as_float):
        raise ValueError(f"{name} must not be NaN")
    if not pd.notna(value_as_float) or value_as_float in (float("inf"), float("-inf")):
        raise ValueError(f"{name} must be finite")

    return value_as_float


def validate_series(series: pd.Series, name: str = "series", min_length: int = 1) -> pd.Series:
    """Validate that an object is a usable pandas Series.

    Args:
        series: The object to validate.
        name: Name used in error messages, for easier debugging.
        min_length: Minimum number of elements required.

    Returns:
        The validated series, unchanged.

    Raises:
        TypeError: If series is not a pandas Series.
        ValueError: If series is shorter than min_length or entirely NaN.
    """
    if not isinstance(series, pd.Series):
        raise TypeError(f"{name} must be a pandas Series, got {type(series)!r}")
    if len(series) < min_length:
        raise ValueError(
            f"{name} must contain at least {min_length} element(s), got {len(series)}"
        )
    if series.dropna().empty:
        raise ValueError(f"{name} must contain at least one non-NaN value")

    return series


def validate_series_pair(
    series_a: pd.Series, series_b: pd.Series, name_a: str = "series_a", name_b: str = "series_b"
) -> None:
    """Validate that two series are usable and share the same length.

    Args:
        series_a: First series.
        series_b: Second series.
        name_a: Name of the first series, for error messages.
        name_b: Name of the second series, for error messages.

    Raises:
        TypeError: If either input is not a pandas Series.
        ValueError: If the series have mismatched lengths, or either is empty.
    """
    validate_series(series_a, name_a)
    validate_series(series_b, name_b)
    if len(series_a) != len(series_b):
        raise ValueError(
            f"{name_a} and {name_b} must be the same length "
            f"({len(series_a)} != {len(series_b)})"
        )


def detect_crossover(fast: pd.Series, slow: pd.Series) -> bool:
    """Detect whether `fast` has just crossed above `slow`.

    A crossover occurs when, on the previous bar, fast <= slow, and on the
    current (last) bar, fast > slow.

    Args:
        fast: The faster-moving series (e.g. short-period MA).
        slow: The slower-moving series (e.g. long-period MA).

    Returns:
        True if a bullish crossover just occurred, False otherwise.

    Raises:
        TypeError: If either input is not a pandas Series.
        ValueError: If either series has fewer than 2 elements, or lengths
            differ.
    """
    validate_series_pair(fast, slow, "fast", "slow")
    if len(fast) < 2:
        raise ValueError("fast and slow must contain at least 2 elements to detect a crossover")

    prev_fast, curr_fast = fast.iloc[-2], fast.iloc[-1]
    prev_slow, curr_slow = slow.iloc[-2], slow.iloc[-1]

    if pd.isna([prev_fast, curr_fast, prev_slow, curr_slow]).any():
        return False

    return bool(prev_fast <= prev_slow and curr_fast > curr_slow)


def detect_crossunder(fast: pd.Series, slow: pd.Series) -> bool:
    """Detect whether `fast` has just crossed below `slow`.

    A crossunder occurs when, on the previous bar, fast >= slow, and on the
    current (last) bar, fast < slow.

    Args:
        fast: The faster-moving series (e.g. short-period MA).
        slow: The slower-moving series (e.g. long-period MA).

    Returns:
        True if a bearish crossunder just occurred, False otherwise.

    Raises:
        TypeError: If either input is not a pandas Series.
        ValueError: If either series has fewer than 2 elements, or lengths
            differ.
    """
    validate_series_pair(fast, slow, "fast", "slow")
    if len(fast) < 2:
        raise ValueError("fast and slow must contain at least 2 elements to detect a crossunder")

    prev_fast, curr_fast = fast.iloc[-2], fast.iloc[-1]
    prev_slow, curr_slow = slow.iloc[-2], slow.iloc[-1]

    if pd.isna([prev_fast, curr_fast, prev_slow, curr_slow]).any():
        return False

    return bool(prev_fast >= prev_slow and curr_fast < curr_slow)


def clamp(value: Numeric, low: float = 0.0, high: float = 1.0) -> float:
    """Clamp a numeric value into a [low, high] range.

    Args:
        value: The value to clamp.
        low: Lower bound (inclusive).
        high: Upper bound (inclusive).

    Returns:
        The clamped float value.
    """
    return max(low, min(high, float(value)))


def last_valid(series: pd.Series, name: str = "series") -> float:
    """Return the last non-NaN value in a series.

    Args:
        series: Series to read from.
        name: Name used in error messages, for easier debugging.

    Returns:
        The last non-NaN value as a float.

    Raises:
        TypeError: If series is not a pandas Series.
        ValueError: If series has no non-NaN values.
    """
    validate_series(series, name)
    valid = series.dropna()
    if valid.empty:
        raise ValueError(f"{name} has no non-NaN values")
    return float(valid.iloc[-1])