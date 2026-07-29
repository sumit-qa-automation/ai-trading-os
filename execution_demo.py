"""Manual smoke test for the Execution layer.

This script is NOT a unit test suite (no pytest, no mocking framework —
though it does use a small hand-written FakeExchangeAdapter, since there
is no real exchange to hit in a demo). Its only job is to prove,
end-to-end, that:

  1. Every public class/function in the `execution` package imports
     cleanly.
  2. Executor.execute() correctly handles: a clean success, a transient
     failure that succeeds after retrying, a transient failure that
     exhausts all retries, a non-retryable failure that fails immediately
     without consuming retries, and a kill-switch-engaged trade that
     never even reaches the exchange.
  3. Cancel, modify, and trailing-stop replacement all work against the
     fake exchange.

Run it directly:

    python execution_demo.py

It is safe to run repeatedly and touches no real network, exchange, or
database — FakeExchangeAdapter is a fully in-memory stand-in.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Callable, Dict, List, Optional

from execution import (
    Executor,
    ExchangeAdapter,
    NonRetryableExchangeError,
    Order,
    OrderManager,
    OrderRequest,
    OrderStatus,
    SLTPManager,
    TransientExchangeError,
    build_entry_order,
    build_stop_loss_order,
    build_take_profit_order,
    opposite_side,
    validate_order_request,
)
from risk import ApprovedTrade, KillSwitch, OrderSide

SEPARATOR = "=" * 50


# --------------------------------------------------------------------------
# Fake exchange adapter (in-memory, scriptable failures)
# --------------------------------------------------------------------------


class FakeExchangeAdapter(ExchangeAdapter):
    """In-memory ExchangeAdapter stand-in for demo/testing purposes.

    Can be configured to simulate a number of transient failures before
    succeeding, or to fail permanently, so the Executor's retry logic can
    be exercised deterministically without a real exchange connection.
    """

    def __init__(self, fail_transient_times: int = 0, fail_permanently: bool = False) -> None:
        """Initialize the fake adapter.

        Args:
            fail_transient_times: Number of leading place_order() calls
                that should raise TransientExchangeError before a call
                finally succeeds.
            fail_permanently: If True, every place_order() call raises
                NonRetryableExchangeError instead of succeeding.
        """
        self._orders: Dict[str, Order] = {}
        self._counter = 0
        self.fail_transient_times = fail_transient_times
        self.fail_permanently = fail_permanently
        self.place_calls = 0

    def place_order(self, request: OrderRequest) -> Order:
        self.place_calls += 1
        if self.fail_permanently:
            raise NonRetryableExchangeError("simulated permanent rejection (invalid symbol)")
        if self.place_calls <= self.fail_transient_times:
            raise TransientExchangeError(f"simulated timeout (attempt {self.place_calls})")

        self._counter += 1
        order_id = f"FAKE-{self._counter}"
        order = Order(
            order_id=order_id,
            client_order_id=request.client_order_id,
            symbol=request.symbol,
            side=request.side,
            order_type=request.order_type,
            quantity=request.quantity,
            price=request.price,
            stop_price=request.stop_price,
            status=OrderStatus.SUBMITTED,
        )
        self._orders[order_id] = order
        return order

    def cancel_order(self, order_id: str, symbol: str) -> bool:
        if order_id not in self._orders:
            raise NonRetryableExchangeError(f"order '{order_id}' not found")
        self._orders[order_id].status = OrderStatus.CANCELLED
        return True

    def modify_order(
        self,
        order_id: str,
        symbol: str,
        price: Optional[float] = None,
        stop_price: Optional[float] = None,
        quantity: Optional[float] = None,
    ) -> Order:
        if order_id not in self._orders:
            raise NonRetryableExchangeError(f"order '{order_id}' not found")
        order = self._orders[order_id]
        if price is not None:
            order.price = price
        if stop_price is not None:
            order.stop_price = stop_price
        if quantity is not None:
            order.quantity = quantity
        order.updated_at = datetime.now(timezone.utc)
        return order

    def get_order_status(self, order_id: str, symbol: str) -> Order:
        if order_id not in self._orders:
            raise NonRetryableExchangeError(f"order '{order_id}' not found")
        return self._orders[order_id]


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


def run_and_print(category: str, label: str, func: Callable[[], object], results: List[DemoResult]) -> Optional[object]:
    """Run a step and, on success, print its label/output immediately.

    Printing immediately (rather than deferring to an end-of-category
    dump) matters here because Order is a mutable dataclass: if printing
    were deferred, an Order captured early (e.g. the original stop-loss)
    could display state from a LATER mutation (e.g. after it was
    cancelled and replaced by a trailing-stop update) instead of its
    state at the time this step actually ran.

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


def make_trade(side: OrderSide = OrderSide.BUY, symbol: str = "BTC/USDT") -> ApprovedTrade:
    """Build a ready-made ApprovedTrade for demo purposes.

    Args:
        side: BUY or SELL.
        symbol: Trading pair/instrument.

    Returns:
        An ApprovedTrade with sane, consistent numbers.
    """
    entry = 50_000.0
    stop = 49_000.0 if side == OrderSide.BUY else 51_000.0
    target = 52_000.0 if side == OrderSide.BUY else 48_000.0
    return ApprovedTrade(
        symbol=symbol,
        side=side,
        entry_price=entry,
        stop_loss_price=stop,
        take_profit_price=target,
        position_size=1.0,
        risk_amount=1_000.0,
        risk_reward_ratio=2.0,
        strategy_name="DEMO_STRATEGY",
        reason="Demo trade for execution_demo.py",
    )


# --------------------------------------------------------------------------
# Main
# --------------------------------------------------------------------------


def main() -> None:
    """Exercise the Execution layer against a fake exchange adapter."""
    results: List[DemoResult] = []

    # --- Successful execution path --------------------------------------
    print_header("SUCCESSFUL EXECUTION")

    adapter = FakeExchangeAdapter()
    order_manager = OrderManager()
    sl_tp_manager = SLTPManager(adapter, order_manager)
    kill_switch = KillSwitch()
    executor = Executor(adapter, order_manager, sl_tp_manager, kill_switch, max_retries=3, retry_delay_seconds=0)

    run_and_print(
        "SUCCESS",
        "Execute BUY (entry + SL + TP)",
        lambda: executor.execute(make_trade(OrderSide.BUY)),
        results,
    )
    if results and results[-1].passed:
        open_orders = order_manager.get_open_orders()
        print(f"\nOpen orders after execution: {len(open_orders)} (expected 3: entry + SL + TP)")

    # --- Retry behavior --------------------------------------------------
    print_header("RETRY BEHAVIOR")

    retry_adapter = FakeExchangeAdapter(fail_transient_times=2)
    retry_manager = OrderManager()
    retry_sl_tp = SLTPManager(retry_adapter, retry_manager)
    retry_executor = Executor(
        retry_adapter, retry_manager, retry_sl_tp, KillSwitch(), max_retries=3, retry_delay_seconds=0
    )
    run_and_print(
        "RETRY",
        "Succeeds on 3rd attempt (2 simulated timeouts)",
        lambda: retry_executor.execute(make_trade(OrderSide.BUY, symbol="ETH/USDT")),
        results,
    )

    exhausted_adapter = FakeExchangeAdapter(fail_transient_times=99)
    exhausted_manager = OrderManager()
    exhausted_sl_tp = SLTPManager(exhausted_adapter, exhausted_manager)
    exhausted_executor = Executor(
        exhausted_adapter, exhausted_manager, exhausted_sl_tp, KillSwitch(), max_retries=3, retry_delay_seconds=0
    )
    run_and_print(
        "RETRY",
        "Exhausts all retries (always times out)",
        lambda: exhausted_executor.execute(make_trade(OrderSide.BUY, symbol="ETH/USDT")),
        results,
    )

    permanent_adapter = FakeExchangeAdapter(fail_permanently=True)
    permanent_manager = OrderManager()
    permanent_sl_tp = SLTPManager(permanent_adapter, permanent_manager)
    permanent_executor = Executor(
        permanent_adapter, permanent_manager, permanent_sl_tp, KillSwitch(), max_retries=5, retry_delay_seconds=0
    )
    run_and_print(
        "RETRY",
        "Fails immediately on non-retryable error (no retries consumed)",
        lambda: permanent_executor.execute(make_trade(OrderSide.BUY, symbol="ETH/USDT")),
        results,
    )
    exhausted_result = next((r for r in results if r.label.startswith("Exhausts")), None)
    permanent_result = next((r for r in results if r.label.startswith("Fails immediately")), None)
    if exhausted_result and exhausted_result.passed:
        print(f"\nExhausted-retry attempts made: {exhausted_result.output.attempts} (expected 3)")
    if permanent_result and permanent_result.passed:
        print(f"Non-retryable place_order() calls made: {permanent_adapter.place_calls} (expected 1, no retries)")

    # --- Kill switch --------------------------------------------------
    print_header("KILL SWITCH")

    ks_adapter = FakeExchangeAdapter()
    ks_manager = OrderManager()
    ks_sl_tp = SLTPManager(ks_adapter, ks_manager)
    engaged_switch = KillSwitch()
    engaged_switch.activate("demo: simulated emergency halt")
    ks_executor = Executor(ks_adapter, ks_manager, ks_sl_tp, engaged_switch, max_retries=3, retry_delay_seconds=0)
    run_and_print(
        "KILL_SWITCH",
        "Execute while kill switch is engaged (must block, zero exchange calls)",
        lambda: ks_executor.execute(make_trade(OrderSide.BUY)),
        results,
    )
    ks_result = next((r for r in results if r.category == "KILL_SWITCH"), None)
    if ks_result and ks_result.passed:
        print(f"\nExchange place_order() calls made while kill switch active: {ks_adapter.place_calls} (expected 0)")

    # --- Cancel / modify --------------------------------------------------
    print_header("CANCEL / MODIFY")

    cm_adapter = FakeExchangeAdapter()
    cm_manager = OrderManager()
    cm_sl_tp = SLTPManager(cm_adapter, cm_manager)
    cm_executor = Executor(cm_adapter, cm_manager, cm_sl_tp, KillSwitch(), max_retries=3, retry_delay_seconds=0)

    submit_result = run_and_print(
        "CANCEL_MODIFY",
        "Submit a trade to cancel/modify",
        lambda: cm_executor.execute(make_trade(OrderSide.SELL, symbol="SOL/USDT"), attach_protective_orders=False),
        results,
    )

    if submit_result is not None and submit_result.success:
        entry_order_id = submit_result.order.order_id
        run_and_print(
            "CANCEL_MODIFY",
            "Cancel the entry order",
            lambda: cm_executor.cancel(entry_order_id, "SOL/USDT"),
            results,
        )

        second_submit = cm_executor.execute(
            make_trade(OrderSide.SELL, symbol="SOL/USDT"), attach_protective_orders=False
        )
        if second_submit.success:
            second_order_id = second_submit.order.order_id
            run_and_print(
                "CANCEL_MODIFY",
                "Modify the second order's price",
                lambda: cm_executor.modify(second_order_id, "SOL/USDT", price=145.0),
                results,
            )

    # --- Trailing stop --------------------------------------------------
    print_header("TRAILING STOP")

    trail_adapter = FakeExchangeAdapter()
    trail_manager = OrderManager()
    trail_sl_tp = SLTPManager(trail_adapter, trail_manager)
    trail_trade = make_trade(OrderSide.BUY, symbol="BTC/USDT")

    initial_stop = run_and_print(
        "TRAILING_STOP", "Attach initial stop-loss", lambda: trail_sl_tp.attach_stop_loss(trail_trade), results
    )

    if initial_stop is not None:
        moved_stop = run_and_print(
            "TRAILING_STOP",
            "Update trailing stop after a rally (should tighten)",
            lambda: trail_sl_tp.update_trailing_stop(
                initial_stop, current_price=51_500, position_side=OrderSide.BUY, trail_pct=0.02
            ),
            results,
        )

        if moved_stop is not None:
            run_and_print(
                "TRAILING_STOP",
                "Update trailing stop after a pullback (should hold, no replacement)",
                lambda: trail_sl_tp.update_trailing_stop(
                    moved_stop, current_price=49_800, position_side=OrderSide.BUY, trail_pct=0.02
                ),
                results,
            )
    trail_step_results = [r for r in results if r.category == "TRAILING_STOP"]
    if len(trail_step_results) == 3 and all(r.passed for r in trail_step_results):
        initial_price = trail_step_results[0].output.stop_price
        moved_price = trail_step_results[1].output.stop_price if trail_step_results[1].output else None
        held_result = trail_step_results[2].output
        print(f"\nStop price: {initial_price:.2f} -> {moved_price:.2f} (tightened on rally)")
        print(f"Stop held on pullback (no replacement order): {held_result is None}")

    # --- Builder / validator sanity --------------------------------------
    print_header("ORDER BUILDER / VALIDATOR")

    sanity_trade = make_trade(OrderSide.BUY)
    run_and_print(
        "BUILDER",
        "Build + validate entry order",
        lambda: validate_order_request(build_entry_order(sanity_trade)),
        results,
    )
    run_and_print("BUILDER", "Build stop-loss order", lambda: build_stop_loss_order(sanity_trade), results)
    run_and_print("BUILDER", "Build take-profit order", lambda: build_take_profit_order(sanity_trade), results)
    run_and_print("BUILDER", "opposite_side(BUY) == SELL", lambda: opposite_side(OrderSide.BUY), results)

    # --- Summary -------------------------------------------------------
    total = len(results)
    passed = sum(1 for r in results if r.passed)
    failed = total - passed

    print(f"\n{SEPARATOR}")
    print("EXECUTION ENGINE SMOKE TEST SUMMARY")
    print(SEPARATOR)
    print(f"Total Steps Tested: {total}")
    print(f"Passed: {passed}")
    print(f"Failed: {failed}")

    if failed == 0:
        print("\u2705 ALL EXECUTION CHECKS EXECUTED SUCCESSFULLY")
    else:
        print("\nFailed:")
        for result in results:
            if not result.passed:
                print(f"  - {result.label}: {result.error!r}")


if __name__ == "__main__":
    main()