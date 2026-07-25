"""Shared, pure helper functions for the Risk Management layer.

No function here performs I/O, touches an exchange, or holds state.
"""

from typing import Union

Numeric = Union[int, float]


def validate_positive(value: Numeric, name: str = "value") -> float:
    """Validate that a value is a positive, finite number.

    Args:
        value: The value to validate.
        name: Name used in error messages, for easier debugging.

    Returns:
        The value cast to float.

    Raises:
        TypeError: If value is not an int or float.
        ValueError: If value is not positive, or is NaN/infinite.
    """
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise TypeError(f"{name} must be an int or float, got {type(value)!r}")
    value_as_float = float(value)
    if value_as_float != value_as_float or value_as_float in (float("inf"), float("-inf")):
        raise ValueError(f"{name} must be finite")
    if value_as_float <= 0:
        raise ValueError(f"{name} must be positive, got {value_as_float}")
    return value_as_float


def validate_non_negative(value: Numeric, name: str = "value") -> float:
    """Validate that a value is a non-negative, finite number.

    Args:
        value: The value to validate.
        name: Name used in error messages, for easier debugging.

    Returns:
        The value cast to float.

    Raises:
        TypeError: If value is not an int or float.
        ValueError: If value is negative, or is NaN/infinite.
    """
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise TypeError(f"{name} must be an int or float, got {type(value)!r}")
    value_as_float = float(value)
    if value_as_float != value_as_float or value_as_float in (float("inf"), float("-inf")):
        raise ValueError(f"{name} must be finite")
    if value_as_float < 0:
        raise ValueError(f"{name} must be non-negative, got {value_as_float}")
    return value_as_float


def validate_pct(value: Numeric, name: str = "value") -> float:
    """Validate that a value is a fraction within (0.0, 1.0].

    Args:
        value: The value to validate.
        name: Name used in error messages, for easier debugging.

    Returns:
        The value cast to float.

    Raises:
        TypeError: If value is not an int or float.
        ValueError: If value is outside (0.0, 1.0].
    """
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise TypeError(f"{name} must be an int or float, got {type(value)!r}")
    value_as_float = float(value)
    if not (0.0 < value_as_float <= 1.0):
        raise ValueError(f"{name} must be within (0.0, 1.0], got {value_as_float}")
    return value_as_float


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