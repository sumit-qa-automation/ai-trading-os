"""In-memory order bookkeeping.

OrderManager tracks the local view of every order this system has
submitted. It performs no I/O and never talks to the exchange itself —
the Executor is responsible for calling the ExchangeAdapter and then
telling OrderManager what happened.
"""

from datetime import datetime, timezone
from typing import Dict, List, Optional

from execution.models import Order, OrderStatus

_OPEN_STATUSES = frozenset({OrderStatus.PENDING, OrderStatus.SUBMITTED, OrderStatus.PARTIALLY_FILLED})


class OrderManager:
    """Tracks the local state of every known order, keyed by order_id."""

    def __init__(self) -> None:
        self._orders: Dict[str, Order] = {}

    def register_order(self, order: Order) -> None:
        """Add a new order to tracking.

        Args:
            order: The order to track.

        Raises:
            TypeError: If order is not an Order.
            ValueError: If an order with this order_id is already tracked.
        """
        if not isinstance(order, Order):
            raise TypeError(f"order must be an Order, got {type(order)!r}")
        if order.order_id in self._orders:
            raise ValueError(f"order_id '{order.order_id}' is already registered")
        self._orders[order.order_id] = order

    def get_order(self, order_id: str) -> Order:
        """Retrieve a tracked order by id.

        Args:
            order_id: The order to retrieve.

        Returns:
            The tracked Order.

        Raises:
            KeyError: If no order with this id is tracked.
        """
        if order_id not in self._orders:
            raise KeyError(f"order_id '{order_id}' is not tracked")
        return self._orders[order_id]

    def update_order(
        self,
        order_id: str,
        status: Optional[OrderStatus] = None,
        filled_quantity: Optional[float] = None,
        average_fill_price: Optional[float] = None,
    ) -> Order:
        """Update a tracked order's mutable fields in place.

        Args:
            order_id: The order to update.
            status: New status, if changing.
            filled_quantity: New cumulative filled quantity, if changing.
            average_fill_price: New average fill price, if changing.

        Returns:
            The updated Order.

        Raises:
            KeyError: If no order with this id is tracked.
            TypeError: If status is provided but not an OrderStatus.
            ValueError: If filled_quantity is provided but negative.
        """
        order = self.get_order(order_id)

        if status is not None:
            if not isinstance(status, OrderStatus):
                raise TypeError(f"status must be an OrderStatus, got {type(status)!r}")
            order.status = status

        if filled_quantity is not None:
            if not isinstance(filled_quantity, (int, float)) or filled_quantity < 0:
                raise ValueError("filled_quantity must be non-negative")
            order.filled_quantity = filled_quantity

        if average_fill_price is not None:
            order.average_fill_price = average_fill_price

        order.updated_at = datetime.now(timezone.utc)
        return order

    def remove_order(self, order_id: str) -> None:
        """Stop tracking an order (e.g. after cancellation is confirmed).

        Args:
            order_id: The order to remove.

        Raises:
            KeyError: If no order with this id is tracked.
        """
        if order_id not in self._orders:
            raise KeyError(f"order_id '{order_id}' is not tracked")
        del self._orders[order_id]

    def get_open_orders(self, symbol: Optional[str] = None) -> List[Order]:
        """List all currently open (non-terminal) tracked orders.

        Args:
            symbol: If provided, restrict results to this symbol.

        Returns:
            A list of Order objects with status in {PENDING, SUBMITTED,
            PARTIALLY_FILLED}.
        """
        orders = [order for order in self._orders.values() if order.status in _OPEN_STATUSES]
        if symbol is not None:
            orders = [order for order in orders if order.symbol == symbol]
        return orders

    def get_all_orders(self) -> List[Order]:
        """List every tracked order, regardless of status.

        Returns:
            A list of all tracked Order objects.
        """
        return list(self._orders.values())