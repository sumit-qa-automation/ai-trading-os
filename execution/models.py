"""Data models for the Execution layer."""

from dataclasses import dataclass, field
from datetime import datetime, timezone
from enum import Enum
from typing import Optional

from risk.enums import OrderSide


class OrderType(Enum):
    """Order type as understood by the exchange."""

    MARKET = "MARKET"
    LIMIT = "LIMIT"
    STOP_MARKET = "STOP_MARKET"
    STOP_LIMIT = "STOP_LIMIT"
    TAKE_PROFIT_MARKET = "TAKE_PROFIT_MARKET"
    TAKE_PROFIT_LIMIT = "TAKE_PROFIT_LIMIT"

    def __str__(self) -> str:
        return self.value


class OrderStatus(Enum):
    """Lifecycle state of an order as tracked by this system."""

    PENDING = "PENDING"
    SUBMITTED = "SUBMITTED"
    PARTIALLY_FILLED = "PARTIALLY_FILLED"
    FILLED = "FILLED"
    CANCELLED = "CANCELLED"
    REJECTED = "REJECTED"
    FAILED = "FAILED"

    def __str__(self) -> str:
        return self.value


@dataclass(frozen=True)
class OrderRequest:
    """An order about to be submitted to the exchange; not yet acknowledged.

    This is an intent, not a fact — it has no order_id and no status.
    Deep semantic validation (e.g. "LIMIT orders need a price") lives in
    order_validator.py, not here; this dataclass only enforces basic
    types so a malformed request can't even be constructed.

    Attributes:
        symbol: Trading pair/instrument, e.g. "BTC/USDT".
        side: BUY or SELL.
        order_type: MARKET, LIMIT, STOP_MARKET, etc.
        quantity: Order size in base-asset units. Must be positive.
        price: Limit price, required for LIMIT/STOP_LIMIT/TAKE_PROFIT_LIMIT.
        stop_price: Trigger price, required for STOP_* / TAKE_PROFIT_*
            order types.
        reduce_only: If True, this order may only reduce an existing
            position (used for stop-loss/take-profit orders).
        client_order_id: Optional caller-supplied idempotency key.
    """

    symbol: str
    side: OrderSide
    order_type: OrderType
    quantity: float
    price: Optional[float] = None
    stop_price: Optional[float] = None
    reduce_only: bool = False
    client_order_id: Optional[str] = None

    def __post_init__(self) -> None:
        if not isinstance(self.symbol, str) or not self.symbol.strip():
            raise ValueError("symbol must be a non-empty string")
        if not isinstance(self.side, OrderSide):
            raise TypeError(f"side must be an OrderSide, got {type(self.side)!r}")
        if not isinstance(self.order_type, OrderType):
            raise TypeError(f"order_type must be an OrderType, got {type(self.order_type)!r}")
        if not isinstance(self.quantity, (int, float)) or self.quantity <= 0:
            raise ValueError("quantity must be a positive number")
        if self.price is not None and (not isinstance(self.price, (int, float)) or self.price <= 0):
            raise ValueError("price must be a positive number when provided")
        if self.stop_price is not None and (
            not isinstance(self.stop_price, (int, float)) or self.stop_price <= 0
        ):
            raise ValueError("stop_price must be a positive number when provided")
        if not isinstance(self.reduce_only, bool):
            raise TypeError("reduce_only must be a bool")
        if self.client_order_id is not None and not isinstance(self.client_order_id, str):
            raise TypeError("client_order_id must be a string when provided")


@dataclass
class Order:
    """A live, tracked order.

    Unlike most models elsewhere in this system, Order is intentionally
    mutable: it represents exchange-side state (status, fill progress)
    that legitimately changes over the order's lifetime as OrderManager
    receives updates. It is never used to represent a decision or a
    point-in-time snapshot — those stay frozen dataclasses elsewhere.

    Attributes:
        order_id: Exchange-assigned order identifier.
        client_order_id: Caller-supplied idempotency key, if any.
        symbol: Trading pair/instrument.
        side: BUY or SELL.
        order_type: MARKET, LIMIT, STOP_MARKET, etc.
        quantity: Requested order size in base-asset units.
        price: Limit price, if applicable.
        stop_price: Trigger price, if applicable.
        status: Current lifecycle state.
        filled_quantity: Cumulative filled size so far.
        average_fill_price: Volume-weighted average fill price so far.
        created_at: UTC timestamp the order was created locally.
        updated_at: UTC timestamp of the most recent status update.
    """

    order_id: str
    client_order_id: Optional[str]
    symbol: str
    side: OrderSide
    order_type: OrderType
    quantity: float
    price: Optional[float]
    stop_price: Optional[float]
    status: OrderStatus
    filled_quantity: float = 0.0
    average_fill_price: Optional[float] = None
    created_at: datetime = field(default_factory=lambda: datetime.now(timezone.utc))
    updated_at: datetime = field(default_factory=lambda: datetime.now(timezone.utc))

    def __post_init__(self) -> None:
        if not isinstance(self.order_id, str) or not self.order_id.strip():
            raise ValueError("order_id must be a non-empty string")
        if not isinstance(self.symbol, str) or not self.symbol.strip():
            raise ValueError("symbol must be a non-empty string")
        if not isinstance(self.side, OrderSide):
            raise TypeError(f"side must be an OrderSide, got {type(self.side)!r}")
        if not isinstance(self.order_type, OrderType):
            raise TypeError(f"order_type must be an OrderType, got {type(self.order_type)!r}")
        if not isinstance(self.quantity, (int, float)) or self.quantity <= 0:
            raise ValueError("quantity must be a positive number")
        if not isinstance(self.status, OrderStatus):
            raise TypeError(f"status must be an OrderStatus, got {type(self.status)!r}")
        if not isinstance(self.filled_quantity, (int, float)) or self.filled_quantity < 0:
            raise ValueError("filled_quantity must be non-negative")


@dataclass(frozen=True)
class ExecutionResult:
    """Outcome of an Executor.execute() call.

    Attributes:
        success: Whether the entry order was ultimately submitted
            successfully (does not guarantee a fill, only submission).
        order: The resulting Order if success is True, otherwise None.
        error: Human-readable error message if success is False.
        attempts: Number of submission attempts made (>= 1 on success,
            includes all retries).
    """

    success: bool
    order: Optional[Order]
    error: Optional[str]
    attempts: int

    def __post_init__(self) -> None:
        if not isinstance(self.success, bool):
            raise TypeError("success must be a bool")
        if self.success and self.order is None:
            raise ValueError("order must be set when success is True")
        if not self.success and not self.error:
            raise ValueError("error must be a non-empty string when success is False")
        if not isinstance(self.attempts, int) or isinstance(self.attempts, bool) or self.attempts < 1:
            raise ValueError("attempts must be a positive integer")