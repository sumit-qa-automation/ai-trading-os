"""Stop-loss price calculations.

Pure functions for deriving a stop-loss price. Contains no gate/approval
logic and does not decide whether a trade is allowed — only where its
stop would sit if it is.
"""

from risk.enums import OrderSide
from risk.utils import validate_pct, validate_positive


def calculate_fixed_stop_loss(entry_price: float, side: OrderSide, stop_loss_pct: float) -> float:
    """Calculate a stop-loss price a fixed percentage away from entry.

    For a BUY, the stop sits below entry. For a SELL, the stop sits above
    entry.

    Args:
        entry_price: Proposed entry price. Must be positive.
        side: BUY or SELL.
        stop_loss_pct: Distance from entry, as a fraction of entry price,
            in (0.0, 1.0].

    Returns:
        The calculated stop-loss price.

    Raises:
        TypeError: If side is not an OrderSide, or numeric inputs are the
            wrong type.
        ValueError: If entry_price is non-positive, or stop_loss_pct is
            outside (0.0, 1.0].
    """
    entry_price = validate_positive(entry_price, "entry_price")
    stop_loss_pct = validate_pct(stop_loss_pct, "stop_loss_pct")
    if not isinstance(side, OrderSide):
        raise TypeError(f"side must be an OrderSide, got {type(side)!r}")

    if side == OrderSide.BUY:
        return entry_price * (1 - stop_loss_pct)
    return entry_price * (1 + stop_loss_pct)


def calculate_atr_stop_loss(
    entry_price: float, side: OrderSide, atr_value: float, multiplier: float = 2.0
) -> float:
    """Calculate a volatility-adjusted stop-loss price using ATR.

    For a BUY, the stop sits `multiplier * atr_value` below entry. For a
    SELL, it sits that far above entry.

    Args:
        entry_price: Proposed entry price. Must be positive.
        side: BUY or SELL.
        atr_value: Current Average True Range value. Must be positive.
        multiplier: How many ATRs away the stop should sit. Must be
            positive.

    Returns:
        The calculated stop-loss price.

    Raises:
        TypeError: If side is not an OrderSide, or numeric inputs are the
            wrong type.
        ValueError: If entry_price, atr_value, or multiplier are
            non-positive, or the resulting stop would be non-positive.
    """
    entry_price = validate_positive(entry_price, "entry_price")
    atr_value = validate_positive(atr_value, "atr_value")
    multiplier = validate_positive(multiplier, "multiplier")
    if not isinstance(side, OrderSide):
        raise TypeError(f"side must be an OrderSide, got {type(side)!r}")

    offset = atr_value * multiplier

    if side == OrderSide.BUY:
        stop = entry_price - offset
    else:
        stop = entry_price + offset

    if stop <= 0:
        raise ValueError(
            f"calculated stop-loss price is non-positive ({stop}); "
            "atr_value/multiplier is too large relative to entry_price"
        )

    return stop


def calculate_stop_distance_pct(entry_price: float, stop_loss_price: float) -> float:
    """Calculate the stop-loss distance as a fraction of entry price.

    Args:
        entry_price: Entry price. Must be positive.
        stop_loss_price: Stop-loss price. Must be positive and different
            from entry_price.

    Returns:
        The distance as a fraction of entry_price (always positive).

    Raises:
        TypeError: If inputs are not numeric.
        ValueError: If either input is non-positive, or they are equal.
    """
    entry_price = validate_positive(entry_price, "entry_price")
    stop_loss_price = validate_positive(stop_loss_price, "stop_loss_price")
    if entry_price == stop_loss_price:
        raise ValueError("entry_price and stop_loss_price must differ")
    return abs(entry_price - stop_loss_price) / entry_price