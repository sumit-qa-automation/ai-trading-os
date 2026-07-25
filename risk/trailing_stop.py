"""Trailing stop-loss calculations.

Pure functions for computing an updated trailing stop as price moves in
the trade's favor. A trailing stop must only ever move to lock in more
profit — never loosen — so every function here takes the current stop and
returns max/min against the newly calculated candidate.
"""

from risk.enums import OrderSide
from risk.utils import validate_pct, validate_positive


def calculate_trailing_stop(
    current_price: float, side: OrderSide, trail_pct: float, current_stop_loss: float
) -> float:
    """Calculate the updated trailing stop-loss price.

    For a BUY, the candidate stop is `current_price * (1 - trail_pct)`;
    the result is whichever is higher of that candidate and the existing
    stop (never moves down). For a SELL, the candidate stop is
    `current_price * (1 + trail_pct)`; the result is whichever is lower
    (never moves up).

    Args:
        current_price: Latest observed price.
        side: BUY or SELL.
        trail_pct: Trailing distance as a fraction of current_price, in
            (0.0, 1.0].
        current_stop_loss: The trade's existing stop-loss price.

    Returns:
        The new stop-loss price — guaranteed to never be less favorable
        to the position than current_stop_loss.

    Raises:
        TypeError: If side is not an OrderSide, or numeric inputs are the
            wrong type.
        ValueError: If current_price/current_stop_loss are non-positive,
            or trail_pct is outside (0.0, 1.0].
    """
    current_price = validate_positive(current_price, "current_price")
    current_stop_loss = validate_positive(current_stop_loss, "current_stop_loss")
    trail_pct = validate_pct(trail_pct, "trail_pct")
    if not isinstance(side, OrderSide):
        raise TypeError(f"side must be an OrderSide, got {type(side)!r}")

    if side == OrderSide.BUY:
        candidate = current_price * (1 - trail_pct)
        return max(candidate, current_stop_loss)

    candidate = current_price * (1 + trail_pct)
    return min(candidate, current_stop_loss)


def has_trailing_stop_moved(new_stop_loss: float, current_stop_loss: float, side: OrderSide) -> bool:
    """Determine whether a newly calculated trailing stop actually improved.

    Useful to avoid emitting redundant stop-modification orders when the
    trailing stop calculation didn't change anything.

    Args:
        new_stop_loss: Newly calculated stop-loss price.
        current_stop_loss: The trade's existing stop-loss price.
        side: BUY or SELL.

    Returns:
        True if new_stop_loss is more favorable to the position than
        current_stop_loss (higher for BUY, lower for SELL).

    Raises:
        TypeError: If side is not an OrderSide, or numeric inputs are the
            wrong type.
        ValueError: If either price is non-positive.
    """
    new_stop_loss = validate_positive(new_stop_loss, "new_stop_loss")
    current_stop_loss = validate_positive(current_stop_loss, "current_stop_loss")
    if not isinstance(side, OrderSide):
        raise TypeError(f"side must be an OrderSide, got {type(side)!r}")

    if side == OrderSide.BUY:
        return new_stop_loss > current_stop_loss
    return new_stop_loss < current_stop_loss