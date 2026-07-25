"""Take-profit price calculations.

Pure functions for deriving a take-profit price. Contains no gate/approval
logic.
"""

from risk.enums import OrderSide
from risk.utils import validate_pct, validate_positive


def calculate_take_profit_from_rr(
    entry_price: float, stop_loss_price: float, side: OrderSide, risk_reward_ratio: float
) -> float:
    """Calculate a take-profit price from a stop-loss and a reward:risk ratio.

    The reward distance is `risk_reward_ratio * stop_distance`, placed on
    the opposite side of entry from the stop.

    Args:
        entry_price: Proposed entry price. Must be positive.
        stop_loss_price: Proposed stop-loss price. Must be positive and
            different from entry_price.
        side: BUY or SELL.
        risk_reward_ratio: Desired reward:risk ratio. Must be positive.

    Returns:
        The calculated take-profit price.

    Raises:
        TypeError: If side is not an OrderSide, or numeric inputs are the
            wrong type.
        ValueError: If entry_price/stop_loss_price are non-positive or
            equal, or risk_reward_ratio is non-positive.
    """
    entry_price = validate_positive(entry_price, "entry_price")
    stop_loss_price = validate_positive(stop_loss_price, "stop_loss_price")
    risk_reward_ratio = validate_positive(risk_reward_ratio, "risk_reward_ratio")
    if not isinstance(side, OrderSide):
        raise TypeError(f"side must be an OrderSide, got {type(side)!r}")
    if entry_price == stop_loss_price:
        raise ValueError("entry_price and stop_loss_price must differ")

    stop_distance = abs(entry_price - stop_loss_price)
    reward_distance = stop_distance * risk_reward_ratio

    if side == OrderSide.BUY:
        return entry_price + reward_distance
    return entry_price - reward_distance


def calculate_fixed_take_profit(entry_price: float, side: OrderSide, take_profit_pct: float) -> float:
    """Calculate a take-profit price a fixed percentage away from entry.

    Args:
        entry_price: Proposed entry price. Must be positive.
        side: BUY or SELL.
        take_profit_pct: Distance from entry, as a fraction of entry
            price, in (0.0, 1.0].

    Returns:
        The calculated take-profit price.

    Raises:
        TypeError: If side is not an OrderSide, or numeric inputs are the
            wrong type.
        ValueError: If entry_price is non-positive, or take_profit_pct is
            outside (0.0, 1.0].
    """
    entry_price = validate_positive(entry_price, "entry_price")
    take_profit_pct = validate_pct(take_profit_pct, "take_profit_pct")
    if not isinstance(side, OrderSide):
        raise TypeError(f"side must be an OrderSide, got {type(side)!r}")

    if side == OrderSide.BUY:
        return entry_price * (1 + take_profit_pct)
    return entry_price * (1 - take_profit_pct)


def calculate_risk_reward_ratio(entry_price: float, stop_loss_price: float, take_profit_price: float) -> float:
    """Calculate the reward:risk ratio implied by a stop and target.

    Args:
        entry_price: Entry price. Must be positive.
        stop_loss_price: Stop-loss price. Must be positive and different
            from entry_price.
        take_profit_price: Take-profit price. Must be positive.

    Returns:
        The reward:risk ratio (reward_distance / risk_distance).

    Raises:
        TypeError: If inputs are not numeric.
        ValueError: If any price is non-positive, or entry_price equals
            stop_loss_price.
    """
    entry_price = validate_positive(entry_price, "entry_price")
    stop_loss_price = validate_positive(stop_loss_price, "stop_loss_price")
    take_profit_price = validate_positive(take_profit_price, "take_profit_price")
    if entry_price == stop_loss_price:
        raise ValueError("entry_price and stop_loss_price must differ")

    risk_distance = abs(entry_price - stop_loss_price)
    reward_distance = abs(take_profit_price - entry_price)
    return reward_distance / risk_distance