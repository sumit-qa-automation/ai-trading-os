"""Manual smoke test for the Dashboard layer.

This script is NOT a unit test suite (no pytest, no mocking). Its job is
to prove, end-to-end, that:

  1. dashboard.metrics and dashboard.reports import and work correctly —
     these use only the standard library plus this system's own modules,
     so they're fully verifiable here.
  2. dashboard.charts (Plotly) is exercised IF plotly is installed;
     otherwise this script reports that clearly and skips it rather than
     crashing, since plotly is an optional dependency for this demo.
  3. dashboard.live_dashboard is a Streamlit app and cannot be smoke
     tested by running it as a script — this demo only confirms the
     module imports without error (which requires streamlit installed)
     and explains how to actually run/verify it.

Run it directly:

    python dashboard_demo.py

It is safe to run repeatedly and touches no network, exchange, or
database. To see the actual dashboard UI, separately run:

    streamlit run dashboard/live_dashboard.py
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Callable, List, Optional

from dashboard import (
    DashboardSnapshot,
    build_dashboard_snapshot,
    format_currency,
    format_pct,
    format_ratio,
    generate_daily_summary_report,
    generate_trade_log_report,
    positions_to_display_rows,
    save_report,
    snapshot_to_display_rows,
)
from portfolio import Portfolio
from risk import ApprovedTrade, OrderSide

SEPARATOR = "=" * 50


# --------------------------------------------------------------------------
# Test harness
# --------------------------------------------------------------------------


@dataclass
class DemoResult:
    """Outcome of running a single demo step."""

    category: str
    label: str
    output: Optional[object]
    error: Optional[Exception]

    @property
    def passed(self) -> bool:
        return self.error is None


def run_step(category: str, label: str, func: Callable[[], object], results: List[DemoResult]) -> Optional[object]:
    """Execute a single callable, capturing success or failure.

    Args:
        category: Display group this step belongs to.
        label: Human-readable name for this step.
        func: Zero-argument callable to execute.
        results: Accumulator list that this result is appended to.

    Returns:
        The callable's return value on success, or None on failure.
    """
    try:
        output = func()
        results.append(DemoResult(category, label, output, None))
        return output
    except Exception as exc:  # noqa: BLE001 - intentionally broad for a smoke test
        print(f"\u274c {label} failed:")
        print(f"   {exc!r}")
        results.append(DemoResult(category, label, None, exc))
        return None


def run_and_print(category: str, label: str, func: Callable[[], object], results: List[DemoResult]) -> Optional[object]:
    """Run a step and, on success, print its label/output immediately.

    Args:
        category: Display group this step belongs to.
        label: Human-readable name for this step.
        func: Zero-argument callable to execute.
        results: Accumulator list that this result is appended to.

    Returns:
        The callable's return value on success, or None on failure.
    """
    output = run_step(category, label, func, results)
    if results[-1].passed:
        print(f"\n{label}")
        print(output)
    return output


def print_header(title: str) -> None:
    print(f"\n{SEPARATOR}")
    print(title)
    print(SEPARATOR)


def build_demo_portfolio() -> Portfolio:
    """Build a small, realistic Portfolio for demo purposes.

    Returns:
        A Portfolio with 2 closed trades (1 win, 1 loss) and 1 open
        position.
    """
    portfolio = Portfolio(starting_equity=100_000)

    trade1 = ApprovedTrade(
        symbol="BTC/USDT", side=OrderSide.BUY, entry_price=50_000, stop_loss_price=49_000, take_profit_price=53_000,
        position_size=0.5, risk_amount=500.0, risk_reward_ratio=3.0, strategy_name="DEMO", reason="demo",
    )
    pos1 = portfolio.open_position(trade1)
    portfolio.close_position(pos1.position_id, exit_price=53_000)

    trade2 = ApprovedTrade(
        symbol="ETH/USDT", side=OrderSide.SELL, entry_price=3_000, stop_loss_price=3_100, take_profit_price=2_800,
        position_size=5.0, risk_amount=500.0, risk_reward_ratio=2.0, strategy_name="DEMO", reason="demo",
    )
    pos2 = portfolio.open_position(trade2)
    portfolio.close_position(pos2.position_id, exit_price=3_100)

    trade3 = ApprovedTrade(
        symbol="SOL/USDT", side=OrderSide.BUY, entry_price=150, stop_loss_price=145, take_profit_price=165,
        position_size=50.0, risk_amount=250.0, risk_reward_ratio=3.0, strategy_name="DEMO", reason="demo",
    )
    portfolio.open_position(trade3)

    return portfolio


# --------------------------------------------------------------------------
# Main
# --------------------------------------------------------------------------


def main() -> None:
    """Exercise the Dashboard layer's testable components."""
    results: List[DemoResult] = []
    portfolio = build_demo_portfolio()
    current_prices = {"BTC/USDT": 53_000, "ETH/USDT": 3_100, "SOL/USDT": 158}

    # --- metrics.py --------------------------------------------------
    print_header("DASHBOARD METRICS")

    snapshot = run_and_print(
        "METRICS",
        "Build DashboardSnapshot from Portfolio",
        lambda: build_dashboard_snapshot(portfolio, current_prices=current_prices, kill_switch_active=False),
        results,
    )

    run_and_print("METRICS", "format_currency(1234.5)", lambda: format_currency(1234.5), results)
    run_and_print("METRICS", "format_currency(-500)", lambda: format_currency(-500), results)
    run_and_print("METRICS", "format_pct(0.1534)", lambda: format_pct(0.1534), results)
    run_and_print("METRICS", "format_ratio(float('inf'))", lambda: format_ratio(float("inf")), results)

    if snapshot is not None:
        run_and_print("METRICS", "Snapshot as display rows", lambda: snapshot_to_display_rows(snapshot), results)

    run_and_print(
        "METRICS",
        "Open positions as display rows",
        lambda: positions_to_display_rows(portfolio.position_manager.get_open_positions()),
        results,
    )
    run_and_print(
        "METRICS",
        "Closed positions as display rows",
        lambda: positions_to_display_rows(portfolio.position_manager.get_closed_positions()),
        results,
    )

    # --- Empty-portfolio edge case --------------------------------------------------
    print_header("EMPTY PORTFOLIO EDGE CASE")

    empty_portfolio = Portfolio(starting_equity=25_000)
    empty_snapshot = run_and_print(
        "EMPTY", "Build snapshot for a portfolio with zero trades", lambda: build_dashboard_snapshot(empty_portfolio), results
    )

    # --- reports.py --------------------------------------------------
    print_header("REPORTS")

    sorted_closed = sorted(
        (p for p in portfolio.position_manager.get_closed_positions() if p.closed_at is not None),
        key=lambda p: p.closed_at,
    )

    daily_report = run_and_print(
        "REPORTS",
        "Generate daily summary report",
        lambda: generate_daily_summary_report(snapshot, sorted_closed) if snapshot else None,
        results,
    )
    run_and_print("REPORTS", "Generate trade log report", lambda: generate_trade_log_report(sorted_closed), results)

    if empty_snapshot is not None:
        run_and_print(
            "REPORTS",
            "Daily report on empty portfolio (should say 'no trades', not crash)",
            lambda: generate_daily_summary_report(empty_snapshot, []),
            results,
        )
    run_and_print(
        "REPORTS",
        "Trade log report on zero trades (should say 'no trades', not crash)",
        lambda: generate_trade_log_report([]),
        results,
    )

    if daily_report is not None:
        run_and_print(
            "REPORTS",
            "Save daily report to disk",
            lambda: str(save_report(daily_report, "/tmp/dashboard_demo_daily_summary.md")),
            results,
        )

    def _expect_value_error() -> str:
        try:
            save_report("", "/tmp/should_not_exist.md")
            raise AssertionError("save_report did not raise on empty content")
        except ValueError as exc:
            return f"Correctly raised ValueError: {exc}"

    run_and_print(
        "REPORTS", "save_report with empty content raises ValueError (expected failure)", _expect_value_error, results
    )

    # --- charts.py (only if plotly is installed) --------------------------------------------------
    print_header("CHARTS (requires plotly)")

    try:
        import plotly  # noqa: F401

        from dashboard.charts import (
            build_equity_curve_chart,
            build_exposure_chart,
            build_pnl_by_trade_chart,
            build_win_loss_pie_chart,
        )
        from portfolio.exposure import calculate_exposure_by_symbol
        from portfolio.performance import calculate_equity_curve

        equity_curve = calculate_equity_curve(portfolio.starting_equity, sorted_closed)
        exposure_by_symbol = calculate_exposure_by_symbol(portfolio.position_manager.get_open_positions(), current_prices)

        run_and_print(
            "CHARTS", "Build equity curve chart", lambda: type(build_equity_curve_chart(equity_curve)).__name__, results
        )
        run_and_print(
            "CHARTS",
            "Build P&L-by-trade chart",
            lambda: type(build_pnl_by_trade_chart(sorted_closed)).__name__,
            results,
        )
        run_and_print(
            "CHARTS",
            "Build exposure chart",
            lambda: type(build_exposure_chart(exposure_by_symbol)).__name__,
            results,
        )
        run_and_print(
            "CHARTS",
            "Build win/loss pie chart",
            lambda: type(build_win_loss_pie_chart(sorted_closed)).__name__,
            results,
        )
        run_and_print(
            "CHARTS",
            "Equity curve chart on empty data (should not crash)",
            lambda: type(build_equity_curve_chart([])).__name__,
            results,
        )
    except ImportError:
        print("\nplotly is not installed — skipping chart checks.")
        print("Run `pip install plotly` and re-run this script to verify dashboard/charts.py.")

    # --- live_dashboard.py import check (only if streamlit is installed) --------------------------------------------------
    print_header("LIVE DASHBOARD MODULE (import check only)")

    try:
        import streamlit  # noqa: F401

        print(
            "streamlit is installed. This script only confirms dashboard.live_dashboard\n"
            "IMPORTS without error — it cannot exercise the actual UI, since Streamlit\n"
            "apps must run inside a Streamlit server. To see the real dashboard, run:\n\n"
            "    streamlit run dashboard/live_dashboard.py\n"
        )
        run_step(
            "LIVE_DASHBOARD", "Import dashboard.live_dashboard", lambda: __import__("dashboard.live_dashboard"), results
        )
    except ImportError:
        print(
            "streamlit is not installed — skipping the import check.\n"
            "Run `pip install streamlit plotly` then:\n\n"
            "    streamlit run dashboard/live_dashboard.py\n\n"
            "to see the actual dashboard UI."
        )

    # --- Summary -------------------------------------------------------
    total = len(results)
    passed = sum(1 for r in results if r.passed)
    failed = total - passed

    print(f"\n{SEPARATOR}")
    print("DASHBOARD SMOKE TEST SUMMARY")
    print(SEPARATOR)
    print(f"Total Steps Tested: {total}")
    print(f"Passed: {passed}")
    print(f"Failed: {failed}")

    if failed == 0:
        print("\u2705 ALL TESTABLE DASHBOARD CHECKS EXECUTED SUCCESSFULLY")
        print(
            "\nNote: charts.py and live_dashboard.py could only be exercised if plotly/\n"
            "streamlit were installed in this environment — check the CHARTS and\n"
            "LIVE DASHBOARD sections above to see whether they actually ran."
        )
    else:
        print("\nUnexpected failures:")
        for result in results:
            if not result.passed:
                print(f"  - {result.label}: {result.error!r}")


if __name__ == "__main__":
    main()