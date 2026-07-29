"""Portfolio layer.

Tracks open/closed positions, computes P&L, exposure, and performance
statistics, and produces the AccountState snapshot the Risk Engine
consumes on every decision cycle. Contains no AI, no exchange access, and
no risk-approval logic — it only records what actually happened and
reports on it.
"""

from portfolio.positions import Position, PositionManager, PositionStatus

from portfolio.pnl import (
    calculate_pnl,
    calculate_pnl_pct,
    calculate_realized_pnl,
    calculate_total_realized_pnl,
    calculate_total_unrealized_pnl,
    calculate_unrealized_pnl,
)

from portfolio.exposure import (
    calculate_exposure_by_symbol,
    calculate_exposure_pct_of_equity,
    calculate_net_exposure,
    calculate_total_exposure,
)

from portfolio.statistics import (
    average_loss,
    average_win,
    expectancy,
    largest_loss,
    largest_win,
    losing_trades,
    profit_factor,
    total_trades,
    win_rate,
    winning_trades,
)

from portfolio.performance import (
    EquityPoint,
    calculate_equity_curve,
    calculate_max_drawdown,
    calculate_returns,
    calculate_sharpe_ratio,
)

from portfolio.portfolio import PerformanceSummary, Portfolio

__all__ = [
    "Position",
    "PositionManager",
    "PositionStatus",
    "calculate_pnl",
    "calculate_pnl_pct",
    "calculate_realized_pnl",
    "calculate_total_realized_pnl",
    "calculate_total_unrealized_pnl",
    "calculate_unrealized_pnl",
    "calculate_exposure_by_symbol",
    "calculate_exposure_pct_of_equity",
    "calculate_net_exposure",
    "calculate_total_exposure",
    "average_loss",
    "average_win",
    "expectancy",
    "largest_loss",
    "largest_win",
    "losing_trades",
    "profit_factor",
    "total_trades",
    "win_rate",
    "winning_trades",
    "EquityPoint",
    "calculate_equity_curve",
    "calculate_max_drawdown",
    "calculate_returns",
    "calculate_sharpe_ratio",
    "PerformanceSummary",
    "Portfolio",
]