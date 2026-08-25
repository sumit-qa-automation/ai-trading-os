"""The Executor: orchestrates turning an ApprovedTrade into live orders.

Per the system's design principles, the Execution Engine always checks the
Kill Switch again immediately before placing any order — independently of
whatever the Risk Engine already checked, since time has passed between
approval and submission and the switch may have been engaged in between.

Pipeline for each ApprovedTrade:
  1. Kill switch check (fresh, right before acting).
  2. Build the entry OrderRequest.
  3. Validate it.
  4. Submit it with retry logic (retries TransientExchangeError only;
     NonRetryableExchangeError fails immediately).
  5. Register the resulting Order with OrderManager.
  6. Attach stop-loss and take-profit orders via SLTPManager.
  7. Return an ExecutionResult summarizing what happened.
"""

import time
from typing import Optional, Tuple

from execution.exchange_adapter import ExchangeAdapter, NonRetryableExchangeError, TransientExchangeError
from execution.models import ExecutionResult, Order, OrderRequest, OrderStatus, OrderType
from execution.order_builder import build_entry_order, opposite_side
from execution.order_manager import OrderManager
from execution.order_validator import validate_order_request
from execution.sl_tp_manager import SLTPManager
from risk.kill_switch import KillSwitch
from risk.models import ApprovedTrade


class Executor:
    """Deterministic orchestrator that turns an ApprovedTrade into live orders.

    "Deterministic" here means deterministic in its decision logic (same
    inputs and exchange responses always produce the same sequence of
    calls) — unlike the Risk Engine, the Executor does perform real I/O
    (exchange calls) and can therefore genuinely fail or time out.
    """

    def __init__(
        self,
        adapter: ExchangeAdapter,
        order_manager: OrderManager,
        sl_tp_manager: SLTPManager,
        kill_switch: KillSwitch,
        max_retries: int = 3,
        retry_delay_seconds: float = 0.5,
    ) -> None:
        """Initialize the Executor.

        Args:
            adapter: Exchange adapter used to submit orders.
            order_manager: Order tracker to register submitted orders with.
            sl_tp_manager: Manager used to attach stop-loss/take-profit
                orders after entry.
            kill_switch: The live kill switch to check before every
                submission.
            max_retries: Max number of submission attempts for the entry
                order on TransientExchangeError. Must be >= 1.
            retry_delay_seconds: Base delay between retries; attempt N
                waits retry_delay_seconds * N (linear backoff). Must be
                >= 0.

        Raises:
            ValueError: If max_retries < 1 or retry_delay_seconds < 0.
        """
        if not isinstance(max_retries, int) or isinstance(max_retries, bool) or max_retries < 1:
            raise ValueError("max_retries must be a positive integer")
        if not isinstance(retry_delay_seconds, (int, float)) or retry_delay_seconds < 0:
            raise ValueError("retry_delay_seconds must be non-negative")

        self.adapter = adapter
        self.order_manager = order_manager
        self.sl_tp_manager = sl_tp_manager
        self.kill_switch = kill_switch
        self.max_retries = max_retries
        self.retry_delay_seconds = retry_delay_seconds

    def execute(
        self,
        trade: ApprovedTrade,
        order_type: OrderType = OrderType.MARKET,
        limit_price: Optional[float] = None,
        attach_protective_orders: bool = True,
    ) -> ExecutionResult:
        """Execute a risk-approved trade.

        Args:
            trade: The ApprovedTrade to execute. Must have already passed
                the Risk Engine — the Executor does not re-run risk
                checks, only the kill switch.
            order_type: MARKET (default) or LIMIT for the entry order.
            limit_price: Required if order_type is LIMIT.
            attach_protective_orders: If True (default), attach stop-loss
                and take-profit orders after a successful entry.

        Returns:
            An ExecutionResult describing the outcome.

        Raises:
            TypeError: If trade is not an ApprovedTrade.
        """
        if not isinstance(trade, ApprovedTrade):
            raise TypeError(f"trade must be an ApprovedTrade, got {type(trade)!r}")

        if self.kill_switch.is_active:
            return ExecutionResult(
                success=False,
                order=None,
                error=f"Kill switch is active ({self.kill_switch.reason}); order not submitted",
                attempts=0 + 1,  # no exchange calls were made, but we count this as one "attempt" at deciding
            )

        try:
            request = build_entry_order(trade, order_type=order_type, limit_price=limit_price)
            request = validate_order_request(request)
        except (TypeError, ValueError) as exc:
            return ExecutionResult(success=False, order=None, error=f"Invalid order request: {exc}", attempts=1)

        try:
            order, attempts = self._submit_with_retry(request)
        except NonRetryableExchangeError as exc:
            return ExecutionResult(success=False, order=None, error=f"Order rejected by exchange: {exc}", attempts=1)
        except TransientExchangeError as exc:
            return ExecutionResult(
                success=False,
                order=None,
                error=f"Order failed after {self.max_retries} attempt(s): {exc}",
                attempts=self.max_retries,
            )

        self.order_manager.register_order(order)

        if attach_protective_orders:
            try:
                self.sl_tp_manager.attach_stop_loss(trade)
            except (TransientExchangeError, NonRetryableExchangeError) as exc:
                return self._emergency_close_after_unprotected_entry(order, trade, attempts, exc)
            try:
                self.sl_tp_manager.attach_take_profit(trade)
            except (TransientExchangeError, NonRetryableExchangeError) as exc:
                # A stop-loss is already active, so the trade remains loss-protected.
                return ExecutionResult(
                    success=True,
                    order=order,
                    error=f"Entry and stop-loss succeeded but take-profit failed: {exc}",
                    attempts=attempts,
                )

        return ExecutionResult(success=True, order=order, error=None, attempts=attempts)

    def _emergency_close_after_unprotected_entry(
        self, entry_order: Order, trade: ApprovedTrade, attempts: int, cause: Exception
    ) -> ExecutionResult:
        """Fail closed: submit a reduce-only market exit when no stop-loss exists."""
        close_request = OrderRequest(
            symbol=trade.symbol,
            side=opposite_side(trade.side),
            order_type=OrderType.MARKET,
            quantity=entry_order.quantity,
            reduce_only=True,
            client_order_id=f"emergency-{trade.symbol.replace('/', '')}-{int(trade.timestamp.timestamp() * 1000)}",
        )
        try:
            emergency_order, _ = self._submit_with_retry(validate_order_request(close_request))
            self.order_manager.register_order(emergency_order)
            return ExecutionResult(
                success=True, order=entry_order,
                error=f"Stop-loss creation failed ({cause}); emergency reduce-only exit submitted ({emergency_order.order_id})",
                attempts=attempts,
            )
        except (TransientExchangeError, NonRetryableExchangeError) as emergency_exc:
            return ExecutionResult(
                success=True, order=entry_order,
                error=f"CRITICAL: stop-loss creation failed ({cause}); emergency exit also failed ({emergency_exc})",
                attempts=attempts,
            )

    def cancel(self, order_id: str, symbol: str) -> bool:
        """Cancel a tracked order.

        Cancellation is always permitted regardless of kill switch state —
        halting new risk-taking should never block getting OUT of risk.

        Args:
            order_id: The order to cancel.
            symbol: Trading pair/instrument the order belongs to.

        Returns:
            True if the cancellation was accepted.

        Raises:
            execution.exchange_adapter.ExchangeError: If cancellation
                fails.
        """
        cancelled = self.adapter.cancel_order(order_id, symbol)
        if cancelled:
            self.order_manager.update_order(order_id, status=OrderStatus.CANCELLED)
            self.order_manager.remove_order(order_id)
        return cancelled

    def modify(
        self,
        order_id: str,
        symbol: str,
        price: Optional[float] = None,
        stop_price: Optional[float] = None,
        quantity: Optional[float] = None,
    ) -> Order:
        """Modify a tracked order.

        Args:
            order_id: The order to modify.
            symbol: Trading pair/instrument the order belongs to.
            price: New limit price, if changing.
            stop_price: New trigger price, if changing.
            quantity: New order size, if changing.

        Returns:
            The updated Order.

        Raises:
            execution.exchange_adapter.ExchangeError: If modification
                fails.
        """
        updated_order = self.adapter.modify_order(
            order_id, symbol, price=price, stop_price=stop_price, quantity=quantity
        )
        self.order_manager.update_order(
            order_id,
            status=updated_order.status,
            filled_quantity=updated_order.filled_quantity,
            average_fill_price=updated_order.average_fill_price,
        )
        return updated_order

    def _submit_with_retry(self, request: OrderRequest) -> Tuple[Order, int]:
        """Submit an order request, retrying on TransientExchangeError only.

        Args:
            request: The validated OrderRequest to submit.

        Returns:
            A (Order, attempts_used) tuple.

        Raises:
            NonRetryableExchangeError: Immediately, without retrying.
            TransientExchangeError: After max_retries attempts have all
                failed transiently.
        """
        last_error: Optional[TransientExchangeError] = None

        for attempt in range(1, self.max_retries + 1):
            try:
                order = self.adapter.place_order(request)
                return order, attempt
            except NonRetryableExchangeError:
                raise
            except TransientExchangeError as exc:
                last_error = exc
                if attempt < self.max_retries:
                    time.sleep(self.retry_delay_seconds * attempt)

        raise last_error
