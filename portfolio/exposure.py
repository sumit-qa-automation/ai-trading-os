"""Portfolio-level exposure calculations.

Distinct from risk.exposure.ExposureCheck, which is a single gate check
run against ONE proposed trade during risk approval. This module computes
descriptive exposure metrics across the WHOLE current portfolio — used to
populate AccountState.current_exposure and for dashboard/reporting.
"""

from typing import Dict, List, Optional

from risk.enums import OrderSide

from portfolio.positions import Position


def _value_position(position: Position, current_prices: Optional[Dict[str, float]]) -> float:
    """Value a single position's notional using a current price if available, else entry price."""
    price = position.entry_price
    if current_prices is not None:
        price = current_prices.get(position.symbol, position.entry_price)
    return position.current_notional_value(price)


def calculate_total_exposure(positions: List[Position], current_prices: Optional[Dict[str, float]] = None) -> float:
    """Calculate total notional exposure across a list of positions.

    Args:
        positions: Positions to sum (typically the currently open ones).
        current_prices: Optional mapping of symbol -> current price. When
            provided, positions are valued at current price; a symbol
            missing from this mapping falls back to that position's entry
            price. When omitted entirely, every position is valued at its
            entry price.

    Returns:
        The sum of every position's notional value.
    """
    return sum(_value_position(p, current_prices) for p in positions)


def calculate_exposure_by_symbol(
    positions: List[Position], current_prices: Optional[Dict[str, float]] = None
) -> Dict[str, float]:
    """Calculate notional exposure grouped by symbol.

    Args:
        positions: Positions to group and sum.
        current_prices: Optional mapping of symbol -> current price; see
            calculate_total_exposure for fallback behavior.

    Returns:
        A mapping of symbol -> total notional exposure for that symbol.
    """
    exposure: Dict[str, float] = {}
    for position in positions:
        value = _value_position(position, current_prices)
        exposure[position.symbol] = exposure.get(position.symbol, 0.0) + value
    return exposure


def calculate_net_exposure(positions: List[Position], current_prices: Optional[Dict[str, float]] = None) -> float:
    """Calculate net directional exposure (long notional minus short notional).

    A positive result means the portfolio is net long overall; negative
    means net short; zero means long and short exposure offset exactly.

    Args:
        positions: Positions to net out.
        current_prices: Optional mapping of symbol -> current price; see
            calculate_total_exposure for fallback behavior.

    Returns:
        The net exposure (long notional - short notional).
    """
    net = 0.0
    for position in positions:
        value = _value_position(position, current_prices)
        net += value if position.side == OrderSide.BUY else -value
    return net


def calculate_exposure_pct_of_equity(
    positions: List[Position], equity: float, current_prices: Optional[Dict[str, float]] = None
) -> float:
    """Calculate total exposure as a fraction of account equity.

    Args:
        positions: Positions to sum.
        equity: Current account equity. Must be positive.
        current_prices: Optional mapping of symbol -> current price; see
            calculate_total_exposure for fallback behavior.

    Returns:
        Total exposure divided by equity (e.g. 0.35 == 35% of equity
        committed).

    Raises:
        ValueError: If equity is non-positive.
    """
    if equity <= 0:
        raise ValueError("equity must be positive")
    return calculate_total_exposure(positions, current_prices) / equity