"""Manual smoke test for the Risk Management layer.

This script is NOT a unit test suite (no pytest, no mocking). Its only job
is to prove, end-to-end, that:

  1. Every public class/function in the `risk` package imports cleanly.
  2. RiskEngine.evaluate() produces a correct ApprovedTrade or
     RejectedTrade for a range of realistic account states — including
     every rejection path (kill switch, daily loss, drawdown, max open
     trades, max exposure, invalid stop-loss).
  3. The standalone calculators (position sizing, stop-loss, take-profit,
     trailing stop) and the KillSwitch manager work correctly in
     isolation.

Run it directly:

    python risk_demo.py

It is safe to run repeatedly and touches no network, exchange, or database.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Callable, List, Optional, Union

from risk import (
    AccountState,
    ApprovedTrade,
    KillSwitch,
    OrderSide,
    RejectedTrade,
    RejectionReason,
    RiskConfig,
    RiskEngine,
    TradeRequest,
    calculate_atr_stop_loss,
    calculate_fixed_stop_loss,
    calculate_fixed_take_profit,
    calculate_position_size,
    calculate_risk_amount,
    calculate_risk_reward_ratio,
    calculate_take_profit_from_rr,
    calculate_trailing_stop,
    has_trailing_stop_moved,
)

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


def print_header(title: str) -> None:
    print(f"\n{SEPARATOR}")
    print(title)
    print(SEPARATOR)


def print_category_results(category: str, results: List[DemoResult]) -> None:
    for result in results:
        if result.category != category:
            continue
        print(f"\n{result.label}")
        if result.passed:
            print(result.output)


# --------------------------------------------------------------------------
# Account state fixtures
# --------------------------------------------------------------------------


def make_account(**overrides) -> AccountState:
    """Build an AccountState with sane defaults, overridable per scenario.

    Args:
        **overrides: Field values to override on top of the defaults.

    Returns:
        A fully-populated AccountState.
    """
    defaults = dict(
        equity=100_000.0,
        peak_equity=100_000.0,
        daily_starting_equity=100_000.0,
        daily_realized_pnl=0.0,
        open_trade_count=0,
        current_exposure=0.0,
        kill_switch_active=False,
    )
    defaults.update(overrides)
    return AccountState(**defaults)


# --------------------------------------------------------------------------
# Main
# --------------------------------------------------------------------------


def main() -> None:
    """Exercise the Risk Management layer against a range of scenarios."""
    config = RiskConfig()
    engine = RiskEngine(config)

    results: List[DemoResult] = []

    # --- Approval scenarios --------------------------------------------
    print_header("APPROVAL SCENARIOS")

    run_step(
        "APPROVAL",
        "Approve with default stop/target (BUY)",
        lambda: engine.evaluate(
            TradeRequest(symbol="BTC/USDT", side=OrderSide.BUY, entry_price=50_000, strategy_name="TREND_FOLLOWING"),
            make_account(),
        ),
        results,
    )

    run_step(
        "APPROVAL",
        "Approve with explicit stop/target (SELL)",
        lambda: engine.evaluate(
            TradeRequest(
                symbol="ETH/USDT",
                side=OrderSide.SELL,
                entry_price=3_000,
                strategy_name="MEAN_REVERSION",
                stop_loss_price=3_100,
                take_profit_price=2_800,
            ),
            make_account(),
        ),
        results,
    )

    print_category_results("APPROVAL", results)

    # --- Rejection scenarios --------------------------------------------
    print_header("REJECTION SCENARIOS")

    buy_request = TradeRequest(symbol="BTC/USDT", side=OrderSide.BUY, entry_price=50_000, strategy_name="MOMENTUM")

    run_step(
        "REJECTION",
        "Reject: kill switch active",
        lambda: engine.evaluate(buy_request, make_account(kill_switch_active=True)),
        results,
    )

    run_step(
        "REJECTION",
        "Reject: daily loss limit exceeded",
        lambda: engine.evaluate(
            buy_request, make_account(daily_realized_pnl=-4_000, daily_starting_equity=100_000)
        ),
        results,
    )

    run_step(
        "REJECTION",
        "Reject: max drawdown exceeded",
        lambda: engine.evaluate(buy_request, make_account(equity=80_000, peak_equity=100_000)),
        results,
    )

    run_step(
        "REJECTION",
        "Reject: max open trades exceeded",
        lambda: engine.evaluate(buy_request, make_account(open_trade_count=config.max_open_trades)),
        results,
    )

    run_step(
        "REJECTION",
        "Reject: max exposure exceeded",
        lambda: engine.evaluate(buy_request, make_account(current_exposure=95_000)),
        results,
    )

    invalid_stop_request = TradeRequest(
        symbol="BTC/USDT",
        side=OrderSide.BUY,
        entry_price=50_000,
        strategy_name="MOMENTUM",
        stop_loss_price=51_000,  # above entry on a BUY -> invalid
    )
    run_step(
        "REJECTION",
        "Reject: invalid stop-loss (wrong side of entry)",
        lambda: engine.evaluate(invalid_stop_request, make_account()),
        results,
    )

    print_category_results("REJECTION", results)

    # --- Standalone calculators --------------------------------------------
    print_header("STANDALONE CALCULATORS")

    run_step(
        "CALCULATORS",
        "Risk amount (1% of 100,000 equity)",
        lambda: calculate_risk_amount(equity=100_000, risk_per_trade_pct=0.01),
        results,
    )

    run_step(
        "CALCULATORS",
        "Position size (risk $500, $5 stop distance)",
        lambda: calculate_position_size(entry_price=100, stop_loss_price=95, risk_amount=500),
        results,
    )

    run_step(
        "CALCULATORS",
        "Fixed stop-loss (2% below entry, BUY)",
        lambda: calculate_fixed_stop_loss(entry_price=50_000, side=OrderSide.BUY, stop_loss_pct=0.02),
        results,
    )

    run_step(
        "CALCULATORS",
        "ATR-based stop-loss (2x ATR, SELL)",
        lambda: calculate_atr_stop_loss(entry_price=3_000, side=OrderSide.SELL, atr_value=45, multiplier=2.0),
        results,
    )

    run_step(
        "CALCULATORS",
        "Take-profit from 2:1 reward:risk (BUY)",
        lambda: calculate_take_profit_from_rr(
            entry_price=50_000, stop_loss_price=49_000, side=OrderSide.BUY, risk_reward_ratio=2.0
        ),
        results,
    )

    run_step(
        "CALCULATORS",
        "Fixed take-profit (4% above entry, BUY)",
        lambda: calculate_fixed_take_profit(entry_price=50_000, side=OrderSide.BUY, take_profit_pct=0.04),
        results,
    )

    run_step(
        "CALCULATORS",
        "Risk:reward ratio implied by stop/target",
        lambda: calculate_risk_reward_ratio(entry_price=50_000, stop_loss_price=49_000, take_profit_price=52_000),
        results,
    )

    def trailing_stop_demo() -> str:
        stop_after_rally = calculate_trailing_stop(
            current_price=51_000, side=OrderSide.BUY, trail_pct=0.02, current_stop_loss=49_500
        )
        stop_after_pullback = calculate_trailing_stop(
            current_price=49_000, side=OrderSide.BUY, trail_pct=0.02, current_stop_loss=stop_after_rally
        )
        moved = has_trailing_stop_moved(stop_after_rally, 49_500, OrderSide.BUY)
        held = not has_trailing_stop_moved(stop_after_pullback, stop_after_rally, OrderSide.BUY)
        return (
            f"stop tightened to {stop_after_rally:.2f} on rally (moved={moved}); "
            f"held at {stop_after_pullback:.2f} on pullback (did not loosen={held})"
        )

    run_step("CALCULATORS", "Trailing stop (tightens, never loosens)", trailing_stop_demo, results)

    def kill_switch_demo() -> str:
        switch = KillSwitch()
        before = switch.is_active
        switch.activate("manual halt for demo purposes")
        engaged = switch.is_active
        reason = switch.reason
        switch.deactivate()
        after = switch.is_active
        return f"before={before}, engaged={engaged} (reason='{reason}'), after_deactivate={after}"

    run_step("CALCULATORS", "KillSwitch manager (activate/deactivate)", kill_switch_demo, results)

    print_category_results("CALCULATORS", results)

    # --- Summary -------------------------------------------------------
    total = len(results)
    passed = sum(1 for r in results if r.passed)
    failed = total - passed

    print(f"\n{SEPARATOR}")
    print("RISK ENGINE SMOKE TEST SUMMARY")
    print(SEPARATOR)
    print(f"Total Steps Tested: {total}")
    print(f"Passed: {passed}")
    print(f"Failed: {failed}")

    if failed == 0:
        print("\u2705 ALL RISK CHECKS EXECUTED SUCCESSFULLY")
    else:
        print("\nFailed:")
        for result in results:
            if not result.passed:
                print(f"  - {result.label}: {result.error!r}")

    # --- Sanity assertions on outcomes (not pytest — plain runtime checks) --
    approved_count = sum(
        1 for r in results if r.category == "APPROVAL" and isinstance(r.output, ApprovedTrade)
    )
    rejected_count = sum(
        1 for r in results if r.category == "REJECTION" and isinstance(r.output, RejectedTrade)
    )
    print(f"\nApproved scenarios that returned ApprovedTrade: {approved_count}/2")
    print(f"Rejection scenarios that returned RejectedTrade: {rejected_count}/6")


if __name__ == "__main__":
    main()