"""Trade-level statistics.

Pure functions computed over a list of CLOSED positions — win rate,
profit factor, expectancy, and related descriptive stats. Nothing here
performs I/O; portfolio.py is what assembles these into a report.
"""

from typing import List

from portfolio.positions import Position


def _realized_pnls(closed_positions: List[Position]) -> List[float]:
    """Extract realized P&L values, ignoring any position without one set."""
    return [p.realized_pnl for p in closed_positions if p.realized_pnl is not None]


def total_trades(closed_positions: List[Position]) -> int:
    """Count closed positions with a recorded realized P&L.

    Args:
        closed_positions: Closed positions to count.

    Returns:
        The number of trades.
    """
    return len(_realized_pnls(closed_positions))


def winning_trades(closed_positions: List[Position]) -> int:
    """Count closed positions with realized_pnl > 0.

    Args:
        closed_positions: Closed positions to count.

    Returns:
        The number of winning trades.
    """
    return sum(1 for pnl in _realized_pnls(closed_positions) if pnl > 0)


def losing_trades(closed_positions: List[Position]) -> int:
    """Count closed positions with realized_pnl < 0.

    Args:
        closed_positions: Closed positions to count.

    Returns:
        The number of losing trades.
    """
    return sum(1 for pnl in _realized_pnls(closed_positions) if pnl < 0)


def win_rate(closed_positions: List[Position]) -> float:
    """Calculate the fraction of trades that were winners.

    Breakeven trades (realized_pnl == 0) count toward the total but not
    toward wins.

    Args:
        closed_positions: Closed positions to evaluate.

    Returns:
        winning_trades / total_trades, or 0.0 if there are no trades.
    """
    total = total_trades(closed_positions)
    if total == 0:
        return 0.0
    return winning_trades(closed_positions) / total


def average_win(closed_positions: List[Position]) -> float:
    """Calculate the average P&L of winning trades only.

    Args:
        closed_positions: Closed positions to evaluate.

    Returns:
        The mean realized_pnl of winning trades, or 0.0 if there are none.
    """
    wins = [pnl for pnl in _realized_pnls(closed_positions) if pnl > 0]
    return sum(wins) / len(wins) if wins else 0.0


def average_loss(closed_positions: List[Position]) -> float:
    """Calculate the average P&L of losing trades only.

    Args:
        closed_positions: Closed positions to evaluate.

    Returns:
        The mean realized_pnl of losing trades (a negative number, or 0.0
        if there are none).
    """
    losses = [pnl for pnl in _realized_pnls(closed_positions) if pnl < 0]
    return sum(losses) / len(losses) if losses else 0.0


def largest_win(closed_positions: List[Position]) -> float:
    """Find the single largest winning trade's P&L.

    Args:
        closed_positions: Closed positions to evaluate.

    Returns:
        The maximum realized_pnl among winning trades, or 0.0 if there
        are none.
    """
    wins = [pnl for pnl in _realized_pnls(closed_positions) if pnl > 0]
    return max(wins) if wins else 0.0


def largest_loss(closed_positions: List[Position]) -> float:
    """Find the single largest losing trade's P&L.

    Args:
        closed_positions: Closed positions to evaluate.

    Returns:
        The minimum (most negative) realized_pnl among losing trades, or
        0.0 if there are none.
    """
    losses = [pnl for pnl in _realized_pnls(closed_positions) if pnl < 0]
    return min(losses) if losses else 0.0


def profit_factor(closed_positions: List[Position]) -> float:
    """Calculate profit factor: gross profit / gross loss.

    A profit factor > 1.0 means the strategy made more on winners than it
    lost on losers, in aggregate.

    Args:
        closed_positions: Closed positions to evaluate.

    Returns:
        Gross profit divided by absolute gross loss. Returns float('inf')
        if there are winning trades and zero losing trades, or 0.0 if
        there are no trades at all.
    """
    pnls = _realized_pnls(closed_positions)
    if not pnls:
        return 0.0
    gross_profit = sum(pnl for pnl in pnls if pnl > 0)
    gross_loss = abs(sum(pnl for pnl in pnls if pnl < 0))
    if gross_loss == 0:
        return float("inf") if gross_profit > 0 else 0.0
    return gross_profit / gross_loss


def expectancy(closed_positions: List[Position]) -> float:
    """Calculate expectancy: average realized P&L per trade.

    Args:
        closed_positions: Closed positions to evaluate.

    Returns:
        The mean realized_pnl across all trades, or 0.0 if there are none.
    """
    pnls = _realized_pnls(closed_positions)
    return sum(pnls) / len(pnls) if pnls else 0.0