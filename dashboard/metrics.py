"""Dashboard metrics assembly and formatting.

Pure functions (plus one lightweight dataclass) that pull together data
already computed by portfolio.py, risk models, and agents logging into a
single display-ready snapshot, and format numbers for human consumption.
No I/O, no Streamlit, no charting — this module only shapes data. Kept
separate from portfolio.PerformanceSummary because that dataclass is the
system-of-record shape; DashboardSnapshot is a display-oriented view that
may reformat, rename, or combine fields for readability.
"""

from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Dict, List, Optional

from portfolio import Portfolio
from portfolio.positions import Position


@dataclass(frozen=True)
class DashboardSnapshot:
    """A single point-in-time, display-ready summary of portfolio state.

    Attributes:
        timestamp: UTC timestamp this snapshot was assembled.
        equity: Current account equity (realized + unrealized).
        peak_equity: Highest equity ever observed.
        daily_realized_pnl: Realized P&L for the current UTC day.
        open_trade_count: Number of currently open positions.
        current_exposure: Total notional exposure across open positions.
        win_rate: Fraction of closed trades that were winners.
        profit_factor: Gross profit / gross loss across closed trades.
        expectancy: Mean realized P&L per closed trade.
        max_drawdown_pct: Largest peak-to-trough drawdown observed.
        sharpe_ratio: Annualized Sharpe ratio of the equity curve.
        total_trades: Number of closed trades.
        kill_switch_active: Whether the kill switch is currently engaged.
    """

    timestamp: datetime
    equity: float
    peak_equity: float
    daily_realized_pnl: float
    open_trade_count: int
    current_exposure: float
    win_rate: float
    profit_factor: float
    expectancy: float
    max_drawdown_pct: float
    sharpe_ratio: float
    total_trades: int
    kill_switch_active: bool


def build_dashboard_snapshot(
    portfolio: Portfolio, current_prices: Optional[Dict[str, float]] = None, kill_switch_active: bool = False
) -> DashboardSnapshot:
    """Assemble a DashboardSnapshot from a live Portfolio.

    Args:
        portfolio: The Portfolio to summarize.
        current_prices: Optional mapping of symbol -> current price, used
            to mark open positions to market for equity/exposure figures.
        kill_switch_active: Current kill switch state, for display.

    Returns:
        A DashboardSnapshot combining account state and performance
        summary data.
    """
    account_state = portfolio.to_account_state(current_prices=current_prices, kill_switch_active=kill_switch_active)
    performance = portfolio.get_performance_summary(current_prices=current_prices)

    return DashboardSnapshot(
        timestamp=datetime.now(timezone.utc),
        equity=account_state.equity,
        peak_equity=account_state.peak_equity,
        daily_realized_pnl=account_state.daily_realized_pnl,
        open_trade_count=account_state.open_trade_count,
        current_exposure=account_state.current_exposure,
        win_rate=performance.win_rate,
        profit_factor=performance.profit_factor,
        expectancy=performance.expectancy,
        max_drawdown_pct=performance.max_drawdown_pct,
        sharpe_ratio=performance.sharpe_ratio,
        total_trades=performance.total_trades,
        kill_switch_active=kill_switch_active,
    )


def format_currency(value: float, currency_symbol: str = "$") -> str:
    """Format a number as currency with thousands separators.

    Args:
        value: The value to format.
        currency_symbol: Symbol to prefix (default "$").

    Returns:
        A string like "$12,345.67" or "-$500.00" for negative values.
    """
    sign = "-" if value < 0 else ""
    return f"{sign}{currency_symbol}{abs(value):,.2f}"


def format_pct(value: float, decimals: int = 2) -> str:
    """Format a fraction as a percentage string.

    Args:
        value: A fraction (e.g. 0.15 for 15%).
        decimals: Number of decimal places to show.

    Returns:
        A string like "15.00%".
    """
    return f"{value * 100:.{decimals}f}%"


def format_ratio(value: float, decimals: int = 2) -> str:
    """Format a plain ratio (e.g. Sharpe, profit factor) for display.

    Args:
        value: The ratio to format. float('inf') is rendered as "∞".
        decimals: Number of decimal places to show.

    Returns:
        A formatted string.
    """
    if value == float("inf"):
        return "\u221e"
    if value == float("-inf"):
        return "-\u221e"
    return f"{value:.{decimals}f}"


def snapshot_to_display_rows(snapshot: DashboardSnapshot) -> List[Dict[str, str]]:
    """Convert a DashboardSnapshot into label/value rows for a metrics table.

    Args:
        snapshot: The snapshot to format.

    Returns:
        A list of {"label": ..., "value": ...} dicts, in display order.
    """
    return [
        {"label": "Equity", "value": format_currency(snapshot.equity)},
        {"label": "Peak Equity", "value": format_currency(snapshot.peak_equity)},
        {"label": "Daily Realized P&L", "value": format_currency(snapshot.daily_realized_pnl)},
        {"label": "Open Trades", "value": str(snapshot.open_trade_count)},
        {"label": "Current Exposure", "value": format_currency(snapshot.current_exposure)},
        {"label": "Win Rate", "value": format_pct(snapshot.win_rate)},
        {"label": "Profit Factor", "value": format_ratio(snapshot.profit_factor)},
        {"label": "Expectancy / Trade", "value": format_currency(snapshot.expectancy)},
        {"label": "Max Drawdown", "value": format_pct(snapshot.max_drawdown_pct)},
        {"label": "Sharpe Ratio", "value": format_ratio(snapshot.sharpe_ratio)},
        {"label": "Total Closed Trades", "value": str(snapshot.total_trades)},
        {"label": "Kill Switch", "value": "ACTIVE" if snapshot.kill_switch_active else "inactive"},
    ]


def positions_to_display_rows(positions: List[Position]) -> List[Dict[str, str]]:
    """Convert a list of Positions into display-ready table rows.

    Args:
        positions: Open or closed positions to format. Works for either —
            open positions show "—" for exit/realized-P&L columns.

    Returns:
        A list of row dicts with symbol, side, entry, exit, size, status,
        and P&L columns, formatted for display.
    """
    rows = []
    for p in positions:
        rows.append(
            {
                "symbol": p.symbol,
                "side": str(p.side),
                "entry_price": format_currency(p.entry_price),
                "exit_price": format_currency(p.exit_price) if p.exit_price is not None else "\u2014",
                "quantity": f"{p.quantity:g}",
                "status": str(p.status),
                "realized_pnl": format_currency(p.realized_pnl) if p.realized_pnl is not None else "\u2014",
            }
        )
    return rows