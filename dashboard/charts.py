"""Chart construction for the dashboard.

Pure functions that take already-computed data (equity curves, closed
positions, exposure figures) and return Plotly Figure objects. No I/O, no
Streamlit — live_dashboard.py is what actually calls st.plotly_chart() on
these. Every function degrades gracefully (returns a figure with an
"No data" annotation) on empty input rather than raising, since a fresh
portfolio with zero trades is a normal, expected dashboard state.

NOTE: this module requires the `plotly` package (`pip install plotly`).
It was written against Plotly's documented graph_objects API but could
not be executed/verified in the environment this was authored in — run
dashboard_demo.py after installing plotly to confirm these render
correctly before relying on them.
"""

from typing import Dict, List

import plotly.graph_objects as go

from portfolio.performance import EquityPoint
from portfolio.positions import Position


def _empty_figure(message: str, title: str) -> go.Figure:
    """Build a placeholder figure with a centered message, for empty input."""
    fig = go.Figure()
    fig.update_layout(
        title=title,
        annotations=[
            {
                "text": message,
                "xref": "paper",
                "yref": "paper",
                "x": 0.5,
                "y": 0.5,
                "showarrow": False,
                "font": {"size": 16},
            }
        ],
        xaxis={"visible": False},
        yaxis={"visible": False},
    )
    return fig


def build_equity_curve_chart(equity_curve: List[EquityPoint], title: str = "Equity Curve") -> go.Figure:
    """Build a line chart of equity over time.

    Args:
        equity_curve: Chronologically ordered equity points, typically
            from portfolio.performance.calculate_equity_curve().
        title: Chart title.

    Returns:
        A Plotly Figure. Returns a placeholder figure if equity_curve is
        empty (e.g. no closed trades yet).
    """
    if not equity_curve:
        return _empty_figure("No closed trades yet", title)

    timestamps = [point.timestamp for point in equity_curve]
    equity_values = [point.equity for point in equity_curve]

    fig = go.Figure(
        data=go.Scatter(
            x=timestamps,
            y=equity_values,
            mode="lines+markers",
            line={"width": 2},
            name="Equity",
        )
    )
    fig.update_layout(title=title, xaxis_title="Time", yaxis_title="Equity")
    return fig


def build_pnl_by_trade_chart(closed_positions: List[Position], title: str = "P&L by Trade") -> go.Figure:
    """Build a bar chart of realized P&L per closed trade, colored by outcome.

    Args:
        closed_positions: Closed positions to chart, in the order they
            should appear (typically chronological).
        title: Chart title.

    Returns:
        A Plotly Figure with winning trades in green and losing trades in
        red. Returns a placeholder figure if closed_positions is empty.
    """
    valid = [p for p in closed_positions if p.realized_pnl is not None]
    if not valid:
        return _empty_figure("No closed trades yet", title)

    labels = [f"{p.symbol} ({p.position_id})" for p in valid]
    pnls = [p.realized_pnl for p in valid]
    colors = ["#2ecc71" if pnl >= 0 else "#e74c3c" for pnl in pnls]

    fig = go.Figure(data=go.Bar(x=labels, y=pnls, marker_color=colors, name="Realized P&L"))
    fig.update_layout(title=title, xaxis_title="Trade", yaxis_title="Realized P&L")
    return fig


def build_exposure_chart(exposure_by_symbol: Dict[str, float], title: str = "Exposure by Symbol") -> go.Figure:
    """Build a bar chart of notional exposure grouped by symbol.

    Args:
        exposure_by_symbol: Mapping of symbol -> notional exposure,
            typically from portfolio.exposure.calculate_exposure_by_symbol().
        title: Chart title.

    Returns:
        A Plotly Figure. Returns a placeholder figure if
        exposure_by_symbol is empty (e.g. no open positions).
    """
    if not exposure_by_symbol:
        return _empty_figure("No open positions", title)

    symbols = list(exposure_by_symbol.keys())
    values = list(exposure_by_symbol.values())

    fig = go.Figure(data=go.Bar(x=symbols, y=values, name="Exposure"))
    fig.update_layout(title=title, xaxis_title="Symbol", yaxis_title="Notional Exposure")
    return fig


def build_win_loss_pie_chart(closed_positions: List[Position], title: str = "Win / Loss Split") -> go.Figure:
    """Build a pie chart showing the split of winning vs. losing trades.

    Args:
        closed_positions: Closed positions to summarize.
        title: Chart title.

    Returns:
        A Plotly Figure. Returns a placeholder figure if closed_positions
        is empty.
    """
    valid = [p for p in closed_positions if p.realized_pnl is not None]
    if not valid:
        return _empty_figure("No closed trades yet", title)

    wins = sum(1 for p in valid if p.realized_pnl > 0)
    losses = sum(1 for p in valid if p.realized_pnl < 0)
    breakeven = len(valid) - wins - losses

    labels = ["Wins", "Losses"]
    values = [wins, losses]
    colors = ["#2ecc71", "#e74c3c"]
    if breakeven > 0:
        labels.append("Breakeven")
        values.append(breakeven)
        colors.append("#95a5a6")

    fig = go.Figure(data=go.Pie(labels=labels, values=values, marker={"colors": colors}))
    fig.update_layout(title=title)
    return fig