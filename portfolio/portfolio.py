"""The Portfolio: orchestrates position tracking into a coherent account view.

This is where the system's feedback loop closes. Execution fills orders;
Portfolio tracks the resulting positions and P&L; Portfolio then produces
an AccountState snapshot — the exact object RiskEngine.evaluate() consumes
for its next decision. Portfolio never calls RiskEngine, Execution, or the
exchange itself; it only tracks what it's told via open_position() /
close_position() and reports on it.
"""

from dataclasses import dataclass
from datetime import date, datetime, timezone
from typing import Dict, Optional

from risk.models import AccountState, ApprovedTrade

from portfolio.exposure import calculate_total_exposure
from portfolio.performance import calculate_equity_curve, calculate_max_drawdown, calculate_returns, calculate_sharpe_ratio
from portfolio.pnl import calculate_total_realized_pnl, calculate_total_unrealized_pnl
from portfolio.positions import Position, PositionManager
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


@dataclass(frozen=True)
class PerformanceSummary:
    """A point-in-time snapshot of portfolio performance.

    Attributes:
        current_equity: Current account equity (realized + unrealized).
        peak_equity: Highest equity ever observed.
        total_realized_pnl: Sum of realized P&L across all closed trades.
        total_trades: Number of closed trades.
        winning_trades: Number of closed trades with positive P&L.
        losing_trades: Number of closed trades with negative P&L.
        win_rate: Fraction of trades that were winners.
        average_win: Mean P&L of winning trades.
        average_loss: Mean P&L of losing trades.
        largest_win: Largest single winning trade's P&L.
        largest_loss: Largest single losing trade's P&L.
        profit_factor: Gross profit / gross loss.
        expectancy: Mean P&L per trade.
        max_drawdown_pct: Largest peak-to-trough drawdown observed, as a
            fraction.
        sharpe_ratio: Annualized Sharpe ratio of the equity curve's
            period returns.
    """

    current_equity: float
    peak_equity: float
    total_realized_pnl: float
    total_trades: int
    winning_trades: int
    losing_trades: int
    win_rate: float
    average_win: float
    average_loss: float
    largest_win: float
    largest_loss: float
    profit_factor: float
    expectancy: float
    max_drawdown_pct: float
    sharpe_ratio: float


class Portfolio:
    """Tracks positions and derives account state for the Risk Engine.

    Portfolio holds no opinion about whether a trade should happen — that
    is Risk's job. It only records what actually happened
    (open_position/close_position) and reports on it.
    """

    def __init__(self, starting_equity: float) -> None:
        """Initialize the portfolio.

        Args:
            starting_equity: Initial account equity. Must be positive.

        Raises:
            ValueError: If starting_equity is non-positive.
        """
        if not isinstance(starting_equity, (int, float)) or starting_equity <= 0:
            raise ValueError("starting_equity must be a positive number")

        self.starting_equity = float(starting_equity)
        self.position_manager = PositionManager()
        self._peak_equity = self.starting_equity
        self._daily_starting_equity = self.starting_equity
        self._current_day: date = datetime.now(timezone.utc).date()

    def open_position(self, trade: ApprovedTrade) -> Position:
        """Open a new position from a risk-approved trade.

        Args:
            trade: The ApprovedTrade to open a position for.

        Returns:
            The newly opened Position.
        """
        self._roll_day_if_needed()
        return self.position_manager.open_position(trade)

    def close_position(self, position_id: str, exit_price: float) -> Position:
        """Close an open position and update peak equity if a new high was set.

        Args:
            position_id: The position to close.
            exit_price: Price the position was closed at.

        Returns:
            The now-closed Position.
        """
        self._roll_day_if_needed()
        position = self.position_manager.close_position(position_id, exit_price)
        self._update_peak_equity(self.get_equity())
        return position

    def get_equity(self, current_prices: Optional[Dict[str, float]] = None) -> float:
        """Calculate current account equity.

        Args:
            current_prices: Optional mapping of symbol -> current price,
                used to mark open positions to market. Positions for
                symbols missing from this mapping (or if it's omitted
                entirely) are valued at their own entry price, i.e.
                contribute zero unrealized P&L.

        Returns:
            starting_equity + total realized P&L + total unrealized P&L.
        """
        realized = calculate_total_realized_pnl(self.position_manager.get_closed_positions())
        unrealized = calculate_total_unrealized_pnl(
            self.position_manager.get_open_positions(), current_prices or {}
        )
        return self.starting_equity + realized + unrealized

    def get_daily_realized_pnl(self, as_of: Optional[datetime] = None) -> float:
        """Calculate realized P&L for positions closed on the current UTC day.

        Args:
            as_of: Timestamp to evaluate "today" against. Defaults to now.

        Returns:
            Sum of realized P&L for positions closed today.
        """
        reference = as_of or datetime.now(timezone.utc)
        today = reference.date()
        closed_today = [
            p
            for p in self.position_manager.get_closed_positions()
            if p.closed_at is not None and p.closed_at.date() == today
        ]
        return calculate_total_realized_pnl(closed_today)

    def to_account_state(
        self, current_prices: Optional[Dict[str, float]] = None, kill_switch_active: bool = False
    ) -> AccountState:
        """Produce the AccountState snapshot the Risk Engine consumes.

        This is the handoff point between Portfolio and Risk: call this
        immediately before RiskEngine.evaluate() on every decision cycle.

        Args:
            current_prices: Optional mapping of symbol -> current price,
                used to mark open positions to market for both equity and
                exposure calculations.
            kill_switch_active: Current kill switch state, passed through
                unchanged (Portfolio does not own the kill switch).

        Returns:
            A fresh AccountState reflecting current tracked positions.
        """
        self._roll_day_if_needed()
        equity = self.get_equity(current_prices)
        self._update_peak_equity(equity)

        open_positions = self.position_manager.get_open_positions()
        exposure = calculate_total_exposure(open_positions, current_prices)

        return AccountState(
            equity=equity,
            peak_equity=self._peak_equity,
            daily_starting_equity=self._daily_starting_equity,
            daily_realized_pnl=self.get_daily_realized_pnl(),
            open_trade_count=len(open_positions),
            current_exposure=exposure,
            kill_switch_active=kill_switch_active,
        )

    def get_performance_summary(self, current_prices: Optional[Dict[str, float]] = None) -> PerformanceSummary:
        """Compute a full performance summary from tracked positions.

        Args:
            current_prices: Optional mapping of symbol -> current price,
                used for the current_equity figure.

        Returns:
            A PerformanceSummary combining statistics.py and
            performance.py calculations.
        """
        closed = self.position_manager.get_closed_positions()
        equity = self.get_equity(current_prices)
        self._update_peak_equity(equity)

        sorted_closed = sorted((p for p in closed if p.closed_at is not None), key=lambda p: p.closed_at)
        equity_curve = calculate_equity_curve(self.starting_equity, sorted_closed)
        max_dd_pct, _, _ = calculate_max_drawdown(equity_curve)
        returns = calculate_returns(equity_curve)
        sharpe = calculate_sharpe_ratio(returns)

        return PerformanceSummary(
            current_equity=equity,
            peak_equity=self._peak_equity,
            total_realized_pnl=calculate_total_realized_pnl(closed),
            total_trades=total_trades(closed),
            winning_trades=winning_trades(closed),
            losing_trades=losing_trades(closed),
            win_rate=win_rate(closed),
            average_win=average_win(closed),
            average_loss=average_loss(closed),
            largest_win=largest_win(closed),
            largest_loss=largest_loss(closed),
            profit_factor=profit_factor(closed),
            expectancy=expectancy(closed),
            max_drawdown_pct=max_dd_pct,
            sharpe_ratio=sharpe,
        )

    def _update_peak_equity(self, equity: float) -> None:
        """Update the running peak equity if the given value is a new high."""
        if equity > self._peak_equity:
            self._peak_equity = equity

    def _roll_day_if_needed(self, as_of: Optional[datetime] = None) -> None:
        """Reset the daily-starting-equity baseline when the UTC day changes.

        Args:
            as_of: Timestamp to check against. Defaults to now.
        """
        reference = as_of or datetime.now(timezone.utc)
        today = reference.date()
        if today != self._current_day:
            self._current_day = today
            self._daily_starting_equity = self.get_equity()