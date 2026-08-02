"""Report generation.

Pure functions that format portfolio data into human-readable Markdown
reports. The only I/O in this module is save_report(), a thin, explicit
file-write wrapper — everything else just builds strings. These reports
are dashboard-facing summaries (for download from live_dashboard.py);
persistent, systematic logging of every signal/decision/trade is Phase
12's concern (Logging & Analytics), not this module's.
"""

from pathlib import Path
from typing import List

from dashboard.metrics import DashboardSnapshot, format_currency, format_pct, format_ratio
from portfolio.positions import Position


def generate_daily_summary_report(snapshot: DashboardSnapshot, positions_closed_today: List[Position]) -> str:
    """Generate a Markdown daily summary report.

    Args:
        snapshot: The current DashboardSnapshot.
        positions_closed_today: Positions closed on the current day, for
            the day's trade list section.

    Returns:
        A Markdown-formatted report string.
    """
    lines = [
        f"# Daily Summary — {snapshot.timestamp.date().isoformat()}",
        "",
        "## Account",
        f"- Equity: {format_currency(snapshot.equity)}",
        f"- Peak Equity: {format_currency(snapshot.peak_equity)}",
        f"- Daily Realized P&L: {format_currency(snapshot.daily_realized_pnl)}",
        f"- Open Trades: {snapshot.open_trade_count}",
        f"- Current Exposure: {format_currency(snapshot.current_exposure)}",
        f"- Kill Switch: {'ACTIVE' if snapshot.kill_switch_active else 'inactive'}",
        "",
        "## Performance (All-Time)",
        f"- Win Rate: {format_pct(snapshot.win_rate)}",
        f"- Profit Factor: {format_ratio(snapshot.profit_factor)}",
        f"- Expectancy / Trade: {format_currency(snapshot.expectancy)}",
        f"- Max Drawdown: {format_pct(snapshot.max_drawdown_pct)}",
        f"- Sharpe Ratio: {format_ratio(snapshot.sharpe_ratio)}",
        f"- Total Closed Trades: {snapshot.total_trades}",
        "",
        "## Trades Closed Today",
    ]

    valid_today = [p for p in positions_closed_today if p.realized_pnl is not None]
    if not valid_today:
        lines.append("_No trades closed today._")
    else:
        lines.append("| Symbol | Side | Entry | Exit | Realized P&L |")
        lines.append("|---|---|---|---|---|")
        for p in valid_today:
            lines.append(
                f"| {p.symbol} | {p.side} | {format_currency(p.entry_price)} | "
                f"{format_currency(p.exit_price)} | {format_currency(p.realized_pnl)} |"
            )
        total_today = sum(p.realized_pnl for p in valid_today)
        lines.append("")
        lines.append(f"**Total realized today: {format_currency(total_today)}**")

    return "\n".join(lines)


def generate_trade_log_report(closed_positions: List[Position], title: str = "Trade Log") -> str:
    """Generate a Markdown table of all closed trades.

    Args:
        closed_positions: Closed positions to list, in the order they
            should appear (typically chronological).
        title: Report heading.

    Returns:
        A Markdown-formatted report string.
    """
    lines = [f"# {title}", ""]

    valid = [p for p in closed_positions if p.realized_pnl is not None]
    if not valid:
        lines.append("_No closed trades._")
        return "\n".join(lines)

    lines.append("| Position ID | Symbol | Side | Strategy | Entry | Exit | Opened | Closed | Realized P&L |")
    lines.append("|---|---|---|---|---|---|---|---|---|")
    for p in valid:
        opened = p.opened_at.strftime("%Y-%m-%d %H:%M")
        closed = p.closed_at.strftime("%Y-%m-%d %H:%M") if p.closed_at else "\u2014"
        lines.append(
            f"| {p.position_id} | {p.symbol} | {p.side} | {p.strategy_name} | "
            f"{format_currency(p.entry_price)} | {format_currency(p.exit_price)} | "
            f"{opened} | {closed} | {format_currency(p.realized_pnl)} |"
        )

    total = sum(p.realized_pnl for p in valid)
    wins = sum(1 for p in valid if p.realized_pnl > 0)
    lines.append("")
    lines.append(f"**{len(valid)} trades, {wins} wins, total realized P&L: {format_currency(total)}**")

    return "\n".join(lines)


def save_report(content: str, filepath: str) -> Path:
    """Write report content to a file, creating parent directories if needed.

    Args:
        content: The report text to write.
        filepath: Destination path.

    Returns:
        The resolved Path the report was written to.

    Raises:
        ValueError: If content is empty.
        OSError: If the file cannot be written (permissions, invalid
            path, etc.) — propagated unchanged from the filesystem.
    """
    if not content:
        raise ValueError("content must be non-empty")

    path = Path(filepath)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")
    return path