"""Profit and loss calculations.

Pure, side-aware functions for computing realized and unrealized P&L.
Contains no I/O and no position mutation — positions.py is what actually
stores the results these functions compute.
"""

from typing import Dict, List

from risk.enums import OrderSide

from portfolio.positions import Position


def calculate_pnl(entry_price: float, exit_price: float, quantity: float, side: OrderSide) -> float:
    """Calculate profit/loss for a position moving from entry to exit.

    For a long (BUY) position, profit = (exit - entry) * quantity.
    For a short (SELL) position, profit = (entry - exit) * quantity.

    Args:
        entry_price: Price the position was opened at. Must be positive.
        exit_price: Price to value the position at (current or exit).
            Must be positive.
        quantity: Position size in base-asset units. Must be positive.
        side: BUY or SELL.

    Returns:
        The profit (positive) or loss (negative) in currency terms.

    Raises:
        TypeError: If side is not an OrderSide.
        ValueError: If entry_price, exit_price, or quantity are
            non-positive.
    """
    if entry_price <= 0:
        raise ValueError("entry_price must be positive")
    if exit_price <= 0:
        raise ValueError("exit_price must be positive")
    if quantity <= 0:
        raise ValueError("quantity must be positive")
    if not isinstance(side, OrderSide):
        raise TypeError(f"side must be an OrderSide, got {type(side)!r}")

    if side == OrderSide.BUY:
        return (exit_price - entry_price) * quantity
    return (entry_price - exit_price) * quantity


def calculate_pnl_pct(entry_price: float, exit_price: float, side: OrderSide) -> float:
    """Calculate profit/loss as a fraction of entry price.

    Args:
        entry_price: Price the position was opened at. Must be positive.
        exit_price: Price to value the position at. Must be positive.
        side: BUY or SELL.

    Returns:
        The profit/loss as a fraction of entry_price (e.g. 0.05 == +5%).

    Raises:
        TypeError: If side is not an OrderSide.
        ValueError: If entry_price or exit_price are non-positive.
    """
    if entry_price <= 0:
        raise ValueError("entry_price must be positive")
    if exit_price <= 0:
        raise ValueError("exit_price must be positive")
    if not isinstance(side, OrderSide):
        raise TypeError(f"side must be an OrderSide, got {type(side)!r}")

    if side == OrderSide.BUY:
        return (exit_price - entry_price) / entry_price
    return (entry_price - exit_price) / entry_price


def calculate_realized_pnl(position: Position, exit_price: float) -> float:
    """Calculate realized P&L for a position being closed.

    Args:
        position: The position being closed.
        exit_price: Price the position is being closed at. Must be
            positive.

    Returns:
        The realized profit (positive) or loss (negative).

    Raises:
        TypeError: If position is not a Position.
        ValueError: If exit_price is non-positive.
    """
    if not isinstance(position, Position):
        raise TypeError(f"position must be a Position, got {type(position)!r}")
    return calculate_pnl(position.entry_price, exit_price, position.quantity, position.side)


def calculate_unrealized_pnl(position: Position, current_price: float) -> float:
    """Calculate unrealized (mark-to-market) P&L for an open position.

    Args:
        position: The open position to value.
        current_price: Current market price. Must be positive.

    Returns:
        The unrealized profit (positive) or loss (negative).

    Raises:
        TypeError: If position is not a Position.
        ValueError: If current_price is non-positive.
    """
    if not isinstance(position, Position):
        raise TypeError(f"position must be a Position, got {type(position)!r}")
    return calculate_pnl(position.entry_price, current_price, position.quantity, position.side)


def calculate_total_realized_pnl(closed_positions: List[Position]) -> float:
    """Sum realized P&L across a list of closed positions.

    Args:
        closed_positions: Positions to sum. Positions without a
            realized_pnl set (i.e. not actually closed) contribute 0.

    Returns:
        The total realized P&L.
    """
    return sum(p.realized_pnl for p in closed_positions if p.realized_pnl is not None)


def calculate_total_unrealized_pnl(open_positions: List[Position], current_prices: Dict[str, float]) -> float:
    """Sum unrealized P&L across a list of open positions.

    Args:
        open_positions: Positions to value.
        current_prices: Mapping of symbol -> current price. A position
            whose symbol is missing from this mapping is valued at its
            own entry_price (i.e. contributes 0 unrealized P&L) rather
            than raising, so a stale/missing price feed degrades
            gracefully instead of crashing the whole calculation.

    Returns:
        The total unrealized P&L.
    """
    total = 0.0
    for position in open_positions:
        price = current_prices.get(position.symbol, position.entry_price)
        total += calculate_unrealized_pnl(position, price)
    return total