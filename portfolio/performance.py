"""Portfolio performance calculations.

Equity curve construction, drawdown, and risk-adjusted return metrics.
Pure functions operating on closed positions and/or a list of equity
values — no I/O.
"""

import math
from dataclasses import dataclass
from datetime import datetime
from typing import List, Tuple

from portfolio.positions import Position


@dataclass(frozen=True)
class EquityPoint:
    """A single point on the equity curve.

    Attributes:
        timestamp: When this equity value was recorded.
        equity: Account equity at this point in time.
    """

    timestamp: datetime
    equity: float

    def __post_init__(self) -> None:
        if not isinstance(self.timestamp, datetime):
            raise TypeError("timestamp must be a datetime instance")
        if not isinstance(self.equity, (int, float)) or self.equity < 0:
            raise ValueError("equity must be non-negative")


def calculate_equity_curve(starting_equity: float, closed_positions: List[Position]) -> List[EquityPoint]:
    """Build an equity curve from a starting balance and closed trades.

    Positions are applied in the order they appear in closed_positions
    (callers should pass them pre-sorted by closed_at for a meaningful
    curve). Only positions with both realized_pnl and closed_at set
    contribute a point.

    Args:
        starting_equity: Account equity before any of these trades. Must
            be positive.
        closed_positions: Closed positions to apply, in chronological
            order.

    Returns:
        A list of EquityPoint, starting with the initial balance point
        (using the earliest position's opened_at as its timestamp if any
        positions exist, otherwise omitted) followed by one point per
        closed trade.

    Raises:
        ValueError: If starting_equity is non-positive.
    """
    if starting_equity <= 0:
        raise ValueError("starting_equity must be positive")

    curve: List[EquityPoint] = []
    running_equity = starting_equity

    valid_positions = [p for p in closed_positions if p.realized_pnl is not None and p.closed_at is not None]

    if valid_positions:
        curve.append(EquityPoint(timestamp=valid_positions[0].opened_at, equity=running_equity))

    for position in valid_positions:
        running_equity += position.realized_pnl
        curve.append(EquityPoint(timestamp=position.closed_at, equity=running_equity))

    return curve


def calculate_max_drawdown(equity_curve: List[EquityPoint]) -> Tuple[float, float, float]:
    """Calculate the maximum peak-to-trough drawdown along an equity curve.

    Args:
        equity_curve: Chronologically ordered equity points.

    Returns:
        A (max_drawdown_pct, peak_equity, trough_equity) tuple, where
        max_drawdown_pct is a fraction (0.15 == 15%). Returns
        (0.0, 0.0, 0.0) if equity_curve is empty.
    """
    if not equity_curve:
        return 0.0, 0.0, 0.0

    peak = equity_curve[0].equity
    max_dd_pct = 0.0
    peak_at_max_dd = peak
    trough_at_max_dd = peak

    for point in equity_curve:
        if point.equity > peak:
            peak = point.equity
        if peak > 0:
            drawdown_pct = (peak - point.equity) / peak
            if drawdown_pct > max_dd_pct:
                max_dd_pct = drawdown_pct
                peak_at_max_dd = peak
                trough_at_max_dd = point.equity

    return max_dd_pct, peak_at_max_dd, trough_at_max_dd


def calculate_returns(equity_curve: List[EquityPoint]) -> List[float]:
    """Calculate period-over-period returns from an equity curve.

    Args:
        equity_curve: Chronologically ordered equity points.

    Returns:
        A list of fractional returns between consecutive points. Empty if
        equity_curve has fewer than 2 points. A period whose starting
        equity is 0 contributes a return of 0.0 for that period rather
        than raising a division error.
    """
    returns: List[float] = []
    for previous, current in zip(equity_curve, equity_curve[1:]):
        if previous.equity == 0:
            returns.append(0.0)
        else:
            returns.append((current.equity - previous.equity) / previous.equity)
    return returns


def calculate_sharpe_ratio(returns: List[float], risk_free_rate: float = 0.0, periods_per_year: int = 252) -> float:
    """Calculate the annualized Sharpe ratio from a series of period returns.

    Args:
        returns: Period-over-period fractional returns (e.g. from
            calculate_returns).
        risk_free_rate: Annualized risk-free rate to subtract, as a
            fraction (default 0.0).
        periods_per_year: Number of return periods per year, used to
            annualize (default 252, i.e. daily returns).

    Returns:
        The annualized Sharpe ratio. Returns 0.0 if there are fewer than
        2 returns or the sample standard deviation of returns is 0
        (undefined Sharpe ratio in either case).

    Raises:
        ValueError: If periods_per_year is non-positive.
    """
    if periods_per_year <= 0:
        raise ValueError("periods_per_year must be positive")
    if len(returns) < 2:
        return 0.0

    period_risk_free_rate = risk_free_rate / periods_per_year
    excess_returns = [r - period_risk_free_rate for r in returns]

    mean_excess = sum(excess_returns) / len(excess_returns)
    variance = sum((r - mean_excess) ** 2 for r in excess_returns) / (len(excess_returns) - 1)
    std_dev = math.sqrt(variance)

    if std_dev == 0:
        return 0.0

    return (mean_excess / std_dev) * math.sqrt(periods_per_year)