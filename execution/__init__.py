"""Execution layer.

Turns risk-approved trades into live exchange orders: places, modifies,
and cancels orders, manages stop-loss/take-profit lifecycle, and retries
transient exchange failures. Contains no risk logic and no AI — it acts
strictly on ApprovedTrade objects the Risk Engine has already cleared,
and independently re-checks the kill switch before every submission.
"""

from execution.models import ExecutionResult, Order, OrderRequest, OrderStatus, OrderType

from execution.exchange_adapter import (
    ExchangeAdapter,
    ExchangeError,
    NonRetryableExchangeError,
    TransientExchangeError,
)

from execution.order_builder import build_entry_order, build_stop_loss_order, build_take_profit_order, opposite_side
from execution.order_validator import validate_order_request
from execution.order_manager import OrderManager
from execution.sl_tp_manager import SLTPManager
from execution.executor import Executor

__all__ = [
    "ExecutionResult",
    "Order",
    "OrderRequest",
    "OrderStatus",
    "OrderType",
    "ExchangeAdapter",
    "ExchangeError",
    "NonRetryableExchangeError",
    "TransientExchangeError",
    "build_entry_order",
    "build_stop_loss_order",
    "build_take_profit_order",
    "opposite_side",
    "validate_order_request",
    "OrderManager",
    "SLTPManager",
    "Executor",
]