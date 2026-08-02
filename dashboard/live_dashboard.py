"""Live trading dashboard (Streamlit app).

Displays account metrics, equity curve, open/closed positions, and
exposure for a live Portfolio. This module is the system's presentation
layer only — it reads from Portfolio and formats via metrics.py/charts.py,
but never writes back into Risk, Execution, or Portfolio. Nothing here
can place, approve, or reject a trade.

RUN THIS AS A STREAMLIT APP, not as a plain script:

    streamlit run dashboard/live_dashboard.py

NOTE: this module requires `streamlit` and `plotly`
(`pip install streamlit plotly`) and was written against their
documented APIs but could not be executed/verified in the environment
this was authored in (no Streamlit server available there). Run it
yourself after installing dependencies to confirm it renders correctly.

To wire in real, live data (rather than the built-in demo state used
when run standalone), import render_dashboard() from your own entry
point and pass it the actual Portfolio instance your trading loop
maintains, e.g.:

    from dashboard.live_dashboard import render_dashboard
    render_dashboard(my_live_portfolio, current_prices=my_price_feed(), kill_switch_active=my_kill_switch.is_active)
"""

from datetime import datetime, timezone
from pathlib import Path
from typing import Dict, Optional

import sys

# Streamlit (like a plain `python dashboard/live_dashboard.py` invocation)
# adds this file's own directory (dashboard/) to sys.path, NOT the project
# root — so sibling packages (portfolio, risk, etc.) are otherwise
# invisible to the imports below. Insert the project root explicitly
# before any of this project's own packages are imported.
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import pandas as pd
import streamlit as st

from portfolio import Portfolio
from portfolio.exposure import calculate_exposure_by_symbol
from portfolio.performance import calculate_equity_curve

from dashboard.charts import (
    build_equity_curve_chart,
    build_exposure_chart,
    build_pnl_by_trade_chart,
    build_win_loss_pie_chart,
)
from dashboard.metrics import build_dashboard_snapshot, positions_to_display_rows
from dashboard.reports import generate_daily_summary_report, generate_trade_log_report


def render_dashboard(
    portfolio: Portfolio, current_prices: Optional[Dict[str, float]] = None, kill_switch_active: bool = False
) -> None:
    """Render the full dashboard for a given Portfolio state.

    This function contains every Streamlit call in the module — it is
    the seam between this presentation layer and the rest of the system.
    Call it from your own entry point with a real, live Portfolio to go
    live; the __main__ block below only demonstrates it with synthetic
    demo data.

    Args:
        portfolio: The Portfolio to display.
        current_prices: Optional mapping of symbol -> current price, used
            to mark open positions to market.
        kill_switch_active: Current kill switch state, for display only —
            this function has no ability to change it.
    """
    st.set_page_config(page_title="AI Trading OS", layout="wide")
    st.title("AI Trading OS — Live Dashboard")
    st.caption(f"Last refreshed: {datetime.now(timezone.utc).isoformat()}")

    snapshot = build_dashboard_snapshot(portfolio, current_prices=current_prices, kill_switch_active=kill_switch_active)

    if snapshot.kill_switch_active:
        st.error("\U0001F6D1 KILL SWITCH ACTIVE — new trades are blocked")

    # --- Top-line metrics ---
    cols = st.columns(6)
    cols[0].metric("Equity", f"${snapshot.equity:,.2f}")
    cols[1].metric("Peak Equity", f"${snapshot.peak_equity:,.2f}")
    cols[2].metric("Daily P&L", f"${snapshot.daily_realized_pnl:,.2f}")
    cols[3].metric("Open Trades", str(snapshot.open_trade_count))
    cols[4].metric("Exposure", f"${snapshot.current_exposure:,.2f}")
    cols[5].metric("Win Rate", f"{snapshot.win_rate * 100:.1f}%")

    cols2 = st.columns(4)
    cols2[0].metric(
        "Profit Factor", f"{snapshot.profit_factor:.2f}" if snapshot.profit_factor != float("inf") else "\u221e"
    )
    cols2[1].metric("Expectancy / Trade", f"${snapshot.expectancy:,.2f}")
    cols2[2].metric("Max Drawdown", f"{snapshot.max_drawdown_pct * 100:.2f}%")
    cols2[3].metric("Sharpe Ratio", f"{snapshot.sharpe_ratio:.2f}")

    st.divider()

    # --- Charts ---
    open_positions = portfolio.position_manager.get_open_positions()
    closed_positions = portfolio.position_manager.get_closed_positions()
    sorted_closed = sorted((p for p in closed_positions if p.closed_at is not None), key=lambda p: p.closed_at)
    equity_curve = calculate_equity_curve(portfolio.starting_equity, sorted_closed)
    exposure_by_symbol = calculate_exposure_by_symbol(open_positions, current_prices)

    chart_col1, chart_col2 = st.columns(2)
    with chart_col1:
        st.plotly_chart(build_equity_curve_chart(equity_curve), use_container_width=True)
        st.plotly_chart(build_exposure_chart(exposure_by_symbol), use_container_width=True)
    with chart_col2:
        st.plotly_chart(build_pnl_by_trade_chart(sorted_closed), use_container_width=True)
        st.plotly_chart(build_win_loss_pie_chart(sorted_closed), use_container_width=True)

    st.divider()

    # --- Position tables ---
    st.subheader("Open Positions")
    if open_positions:
        st.dataframe(pd.DataFrame(positions_to_display_rows(open_positions)), use_container_width=True)
    else:
        st.info("No open positions.")

    st.subheader("Closed Positions")
    if sorted_closed:
        st.dataframe(pd.DataFrame(positions_to_display_rows(sorted_closed)), use_container_width=True)
    else:
        st.info("No closed positions yet.")

    st.divider()

    # --- Reports ---
    st.subheader("Reports")
    today = datetime.now(timezone.utc).date()
    positions_closed_today = [p for p in sorted_closed if p.closed_at is not None and p.closed_at.date() == today]

    report_col1, report_col2 = st.columns(2)
    with report_col1:
        daily_report = generate_daily_summary_report(snapshot, positions_closed_today)
        st.download_button(
            "Download Daily Summary (.md)",
            data=daily_report,
            file_name=f"daily_summary_{today.isoformat()}.md",
            mime="text/markdown",
        )
    with report_col2:
        trade_log_report = generate_trade_log_report(sorted_closed)
        st.download_button(
            "Download Trade Log (.md)", data=trade_log_report, file_name="trade_log.md", mime="text/markdown"
        )


def _build_demo_portfolio() -> Portfolio:
    """Build a small synthetic Portfolio, for standalone demo purposes only.

    Only used when this file is run directly via `streamlit run`. Real
    usage should call render_dashboard() with an actual live Portfolio
    instead of this function.
    """
    from risk import ApprovedTrade, OrderSide

    demo_portfolio = Portfolio(starting_equity=100_000)

    trade1 = ApprovedTrade(
        symbol="BTC/USDT",
        side=OrderSide.BUY,
        entry_price=50_000,
        stop_loss_price=49_000,
        take_profit_price=53_000,
        position_size=0.5,
        risk_amount=500.0,
        risk_reward_ratio=3.0,
        strategy_name="DEMO",
        reason="demo",
    )
    pos1 = demo_portfolio.open_position(trade1)
    demo_portfolio.close_position(pos1.position_id, exit_price=53_000)

    trade2 = ApprovedTrade(
        symbol="ETH/USDT",
        side=OrderSide.SELL,
        entry_price=3_000,
        stop_loss_price=3_100,
        take_profit_price=2_800,
        position_size=5.0,
        risk_amount=500.0,
        risk_reward_ratio=2.0,
        strategy_name="DEMO",
        reason="demo",
    )
    pos2 = demo_portfolio.open_position(trade2)
    demo_portfolio.close_position(pos2.position_id, exit_price=3_100)

    trade3 = ApprovedTrade(
        symbol="SOL/USDT",
        side=OrderSide.BUY,
        entry_price=150,
        stop_loss_price=145,
        take_profit_price=165,
        position_size=50.0,
        risk_amount=250.0,
        risk_reward_ratio=3.0,
        strategy_name="DEMO",
        reason="demo",
    )
    demo_portfolio.open_position(trade3)

    return demo_portfolio


if __name__ == "__main__":
    # Streamlit re-executes this whole script on every interaction, so the
    # demo Portfolio is cached in session_state to persist across reruns
    # instead of being rebuilt (and losing state) on every click.
    if "demo_portfolio" not in st.session_state:
        st.session_state.demo_portfolio = _build_demo_portfolio()

    render_dashboard(
        st.session_state.demo_portfolio,
        current_prices={"BTC/USDT": 53_000, "ETH/USDT": 3_100, "SOL/USDT": 158},
        kill_switch_active=False,
    )