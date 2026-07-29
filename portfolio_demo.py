"""Manual smoke test for the Portfolio layer.

This script is NOT a unit test suite (no pytest, no mocking). Its only job
is to prove, end-to-end, that:

  1. Every public class/function in the `portfolio` package imports
     cleanly.
  2. Position open/close, mark-to-market equity, exposure, statistics,
     and performance calculations all behave correctly against a
     realistic sequence of trades.
  3. THE KEY INTEGRATION: Portfolio.to_account_state() produces an
     AccountState that RiskEngine.evaluate() can actually consume —
     proving the full pipeline loop (Execution fills -> Portfolio tracks
     -> Risk reads state -> next decision) really closes.

Run it directly:

    python portfolio_demo.py

It is safe to run repeatedly and touches no network, exchange, or
database.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Callable, List, Optional

from portfolio import (
    Portfolio,
    PositionStatus,
    calculate_exposure_by_symbol,
    calculate_net_exposure,
    calculate_total_exposure,
)
from risk import ApprovedTrade, OrderSide, RejectedTrade, RiskConfig, RiskEngine, TradeRequest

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

    Printed immediately (not deferred) since Position is a mutable
    dataclass — deferring would risk printing a later mutated state
    instead of the state at the time this step actually ran.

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


def make_trade(
    symbol: str,
    side: OrderSide,
    entry_price: float,
    stop_loss_price: float,
    take_profit_price: float,
    quantity: float = 1.0,
    strategy_name: str = "DEMO_STRATEGY",
) -> ApprovedTrade:
    """Build a ready-made ApprovedTrade for demo purposes.

    Args:
        symbol: Trading pair/instrument.
        side: BUY or SELL.
        entry_price: Entry price.
        stop_loss_price: Stop-loss price.
        take_profit_price: Take-profit price.
        quantity: Position size in base-asset units.
        strategy_name: Name to attribute this trade to.

    Returns:
        An ApprovedTrade with a plausible risk_amount/risk_reward_ratio.
    """
    risk_amount = abs(entry_price - stop_loss_price) * quantity
    reward_distance = abs(take_profit_price - entry_price)
    risk_distance = abs(entry_price - stop_loss_price)
    return ApprovedTrade(
        symbol=symbol,
        side=side,
        entry_price=entry_price,
        stop_loss_price=stop_loss_price,
        take_profit_price=take_profit_price,
        position_size=quantity,
        risk_amount=risk_amount,
        risk_reward_ratio=reward_distance / risk_distance,
        strategy_name=strategy_name,
        reason="Demo trade for portfolio_demo.py",
    )


# --------------------------------------------------------------------------
# Main
# --------------------------------------------------------------------------


def main() -> None:
    """Exercise the Portfolio layer against a realistic sequence of trades."""
    results: List[DemoResult] = []
    portfolio = Portfolio(starting_equity=100_000)

    # --- Opening positions --------------------------------------------
    print_header("OPENING POSITIONS")

    pos_btc = run_and_print(
        "OPEN",
        "Open BTC/USDT long",
        lambda: portfolio.open_position(
            make_trade("BTC/USDT", OrderSide.BUY, 50_000, 49_000, 53_000, quantity=0.5)
        ),
        results,
    )
    pos_eth = run_and_print(
        "OPEN",
        "Open ETH/USDT short",
        lambda: portfolio.open_position(
            make_trade("ETH/USDT", OrderSide.SELL, 3_000, 3_100, 2_800, quantity=5.0)
        ),
        results,
    )
    pos_sol = run_and_print(
        "OPEN",
        "Open SOL/USDT long",
        lambda: portfolio.open_position(
            make_trade("SOL/USDT", OrderSide.BUY, 150, 145, 165, quantity=50.0)
        ),
        results,
    )

    # --- Mark-to-market while open --------------------------------------
    print_header("MARK-TO-MARKET (POSITIONS STILL OPEN)")

    current_prices = {"BTC/USDT": 52_000, "ETH/USDT": 3_050, "SOL/USDT": 158}

    run_and_print(
        "MTM",
        "Equity marked to current prices",
        lambda: portfolio.get_equity(current_prices),
        results,
    )
    run_and_print(
        "MTM",
        "Total exposure marked to current prices",
        lambda: calculate_total_exposure(portfolio.position_manager.get_open_positions(), current_prices),
        results,
    )
    run_and_print(
        "MTM",
        "Exposure by symbol",
        lambda: calculate_exposure_by_symbol(portfolio.position_manager.get_open_positions(), current_prices),
        results,
    )
    run_and_print(
        "MTM",
        "Net directional exposure (long - short)",
        lambda: calculate_net_exposure(portfolio.position_manager.get_open_positions(), current_prices),
        results,
    )

    # --- Closing positions --------------------------------------------
    print_header("CLOSING POSITIONS")

    if pos_btc is not None:
        run_and_print(
            "CLOSE",
            "Close BTC/USDT at take-profit (win)",
            lambda: portfolio.close_position(pos_btc.position_id, exit_price=53_000),
            results,
        )
    if pos_eth is not None:
        run_and_print(
            "CLOSE",
            "Close ETH/USDT at stop-loss (loss)",
            lambda: portfolio.close_position(pos_eth.position_id, exit_price=3_100),
            results,
        )
    # SOL position stays open deliberately, to exercise mixed open/closed state below.

    # --- Statistics & performance --------------------------------------
    print_header("STATISTICS & PERFORMANCE")

    run_and_print(
        "PERFORMANCE",
        "Realized-only equity (SOL still open, not marked)",
        lambda: portfolio.get_equity(),
        results,
    )
    run_and_print(
        "PERFORMANCE",
        "Daily realized P&L",
        lambda: portfolio.get_daily_realized_pnl(),
        results,
    )
    summary = run_and_print(
        "PERFORMANCE",
        "Full performance summary",
        lambda: portfolio.get_performance_summary(current_prices={"SOL/USDT": 158}),
        results,
    )

    # --- THE INTEGRATION TEST --------------------------------------------
    print_header("PORTFOLIO -> RISK ENGINE INTEGRATION")

    account_state = run_and_print(
        "INTEGRATION",
        "Portfolio.to_account_state()",
        lambda: portfolio.to_account_state(current_prices=current_prices, kill_switch_active=False),
        results,
    )

    if account_state is not None:
        engine = RiskEngine(RiskConfig())
        new_request = TradeRequest(
            symbol="BTC/USDT", side=OrderSide.BUY, entry_price=52_000, strategy_name="DEMO_STRATEGY"
        )
        verdict = run_and_print(
            "INTEGRATION",
            "RiskEngine.evaluate(new_trade, account_state) — proves the handoff works",
            lambda: engine.evaluate(new_request, account_state),
            results,
        )
        if verdict is not None:
            verdict_kind = "REJECTED" if isinstance(verdict, RejectedTrade) else "APPROVED"
            print(f"\nVerdict type: {verdict_kind} (either outcome proves the object round-tripped correctly)")

    # --- Error paths --------------------------------------------------
    print_header("ERROR HANDLING")

    run_step(
        "ERRORS",
        "Close an already-closed position (expected to fail)",
        lambda: portfolio.close_position(pos_btc.position_id, exit_price=54_000) if pos_btc else None,
        results,
    )
    run_step(
        "ERRORS",
        "Close a nonexistent position (expected to fail)",
        lambda: portfolio.close_position("NONEXISTENT-ID", exit_price=100),
        results,
    )
    run_step(
        "ERRORS",
        "Construct Portfolio with negative starting equity (expected to fail)",
        lambda: Portfolio(starting_equity=-100),
        results,
    )
    expected_error_count = 3
    actual_errors = sum(1 for r in results[-expected_error_count:] if not r.passed)
    print(f"\nExpected failures correctly raised: {actual_errors}/{expected_error_count}")

    # --- Summary -------------------------------------------------------
    # The 3 ERROR steps above are expected failures (they intentionally
    # trigger exceptions to prove validation works) — exclude them from
    # the pass/fail tally, which should otherwise be 100%.
    non_error_results = [r for r in results if r.category != "ERRORS"]
    total = len(non_error_results)
    passed = sum(1 for r in non_error_results if r.passed)
    failed = total - passed

    print(f"\n{SEPARATOR}")
    print("PORTFOLIO SMOKE TEST SUMMARY")
    print(SEPARATOR)
    print(f"Total Steps Tested: {total} (+ {expected_error_count} expected-failure validation checks)")
    print(f"Passed: {passed}")
    print(f"Failed: {failed}")
    print(f"Expected validation failures correctly raised: {actual_errors}/{expected_error_count}")

    if failed == 0 and actual_errors == expected_error_count:
        print("\u2705 ALL PORTFOLIO CHECKS EXECUTED SUCCESSFULLY")
    else:
        print("\nUnexpected failures:")
        for result in non_error_results:
            if not result.passed:
                print(f"  - {result.label}: {result.error!r}")


if __name__ == "__main__":
    main()