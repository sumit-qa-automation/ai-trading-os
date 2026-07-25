"""Position sizing calculations.

Pure functions that translate a risk budget (in currency or percent of
equity) plus a stop-loss distance into a concrete position size. Contains
no gate/approval logic — that belongs to the RiskCheck implementations.
"""

from risk.utils import validate_pct, validate_positive


def calculate_risk_amount(equity: float, risk_per_trade_pct: float) -> float:
    """Calculate the dollar amount allowed to be risked on one trade.

    Args:
        equity: Current account equity.
        risk_per_trade_pct: Fraction of equity to risk, in (0.0, 1.0].

    Returns:
        The dollar (or quote-currency) amount at risk.

    Raises:
        TypeError: If inputs are not numeric.
        ValueError: If equity is not positive, or risk_per_trade_pct is
            outside (0.0, 1.0].
    """
    equity = validate_positive(equity, "equity")
    risk_per_trade_pct = validate_pct(risk_per_trade_pct, "risk_per_trade_pct")
    return equity * risk_per_trade_pct


def calculate_position_size(entry_price: float, stop_loss_price: float, risk_amount: float) -> float:
    """Calculate position size (in base-asset units) from a risk budget.

    The core formula: position_size = risk_amount / |entry_price - stop_loss_price|.
    This guarantees that if price hits the stop, the realized loss equals
    exactly risk_amount (ignoring fees/slippage).

    Args:
        entry_price: Proposed entry price. Must be positive.
        stop_loss_price: Proposed stop-loss price. Must be positive and
            different from entry_price.
        risk_amount: Dollar amount willing to be lost if the stop is hit.
            Must be positive.

    Returns:
        Position size in base-asset units.

    Raises:
        TypeError: If inputs are not numeric.
        ValueError: If any input is non-positive, or entry_price equals
            stop_loss_price (zero stop distance is undefined risk).
    """
    entry_price = validate_positive(entry_price, "entry_price")
    stop_loss_price = validate_positive(stop_loss_price, "stop_loss_price")
    risk_amount = validate_positive(risk_amount, "risk_amount")

    stop_distance = abs(entry_price - stop_loss_price)
    if stop_distance == 0:
        raise ValueError("entry_price and stop_loss_price must differ (zero stop distance)")

    return risk_amount / stop_distance


def calculate_notional_value(position_size: float, entry_price: float) -> float:
    """Calculate the notional (currency) value of a position.

    Args:
        position_size: Position size in base-asset units.
        entry_price: Entry price per unit.

    Returns:
        The notional value (position_size * entry_price).

    Raises:
        TypeError: If inputs are not numeric.
        ValueError: If either input is non-positive.
    """
    position_size = validate_positive(position_size, "position_size")
    entry_price = validate_positive(entry_price, "entry_price")
    return position_size * entry_price