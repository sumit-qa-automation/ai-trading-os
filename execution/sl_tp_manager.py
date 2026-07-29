"""Stop-loss / take-profit lifecycle management.

Places the protective orders for an approved trade and keeps a trailing
stop up to date as price moves favorably. Delegates the actual trailing
math to risk.trailing_stop (single source of truth for "never loosen a
stop") and delegates submission to whatever ExchangeAdapter it's given.
"""

from typing import Optional

from execution.exchange_adapter import ExchangeAdapter
from execution.models import Order, OrderRequest, OrderStatus
from execution.order_builder import build_stop_loss_order, build_take_profit_order
from execution.order_manager import OrderManager
from risk.enums import OrderSide
from risk.models import ApprovedTrade
from risk.trailing_stop import calculate_trailing_stop, has_trailing_stop_moved


class SLTPManager:
    """Places and maintains the stop-loss and take-profit orders for a trade."""

    def __init__(self, adapter: ExchangeAdapter, order_manager: OrderManager) -> None:
        """Initialize the manager.

        Args:
            adapter: Exchange adapter used to submit/cancel orders.
            order_manager: Order tracker to register submitted orders with.
        """
        self.adapter = adapter
        self.order_manager = order_manager

    def attach_stop_loss(self, trade: ApprovedTrade) -> Order:
        """Submit and track the stop-loss order for an approved trade.

        Args:
            trade: The ApprovedTrade to protect.

        Returns:
            The submitted stop-loss Order.

        Raises:
            TypeError: If trade is not an ApprovedTrade.
            execution.exchange_adapter.ExchangeError: If submission fails.
        """
        request = build_stop_loss_order(trade)
        order = self.adapter.place_order(request)
        self.order_manager.register_order(order)
        return order

    def attach_take_profit(self, trade: ApprovedTrade) -> Order:
        """Submit and track the take-profit order for an approved trade.

        Args:
            trade: The ApprovedTrade to take profit on.

        Returns:
            The submitted take-profit Order.

        Raises:
            TypeError: If trade is not an ApprovedTrade.
            execution.exchange_adapter.ExchangeError: If submission fails.
        """
        request = build_take_profit_order(trade)
        order = self.adapter.place_order(request)
        self.order_manager.register_order(order)
        return order

    def update_trailing_stop(
        self, stop_order: Order, current_price: float, position_side: OrderSide, trail_pct: float
    ) -> Optional[Order]:
        """Recalculate the trailing stop and replace the order if it moved.

        The stop order's own side is the position-closing side (opposite
        of the position itself), so `position_side` — the side of the
        original position — must be supplied separately; the trailing
        math needs to know which direction is "favorable."

        Args:
            stop_order: The currently-open stop-loss Order to maintain.
            current_price: Latest observed price.
            position_side: BUY or SELL — the side of the original
                position this stop protects (not the stop order's own
                side, which is the opposite).
            trail_pct: Trailing distance as a fraction of current_price,
                in (0.0, 1.0].

        Returns:
            The new Order if the stop moved and was replaced, or None if
            the trailing calculation did not improve on the existing
            stop (no action taken).

        Raises:
            TypeError: If stop_order is not an Order, or position_side is
                not an OrderSide.
            ValueError: If stop_order has no stop_price set.
            execution.exchange_adapter.ExchangeError: If cancel or
                resubmission fails.
        """
        if not isinstance(stop_order, Order):
            raise TypeError(f"stop_order must be an Order, got {type(stop_order)!r}")
        if stop_order.stop_price is None:
            raise ValueError("stop_order must have a stop_price set")

        new_stop_price = calculate_trailing_stop(
            current_price=current_price,
            side=position_side,
            trail_pct=trail_pct,
            current_stop_loss=stop_order.stop_price,
        )

        if not has_trailing_stop_moved(new_stop_price, stop_order.stop_price, position_side):
            return None

        self.adapter.cancel_order(stop_order.order_id, stop_order.symbol)
        self.order_manager.update_order(stop_order.order_id, status=OrderStatus.CANCELLED)
        self.order_manager.remove_order(stop_order.order_id)

        new_request = OrderRequest(
            symbol=stop_order.symbol,
            side=stop_order.side,
            order_type=stop_order.order_type,
            quantity=stop_order.quantity,
            stop_price=new_stop_price,
            reduce_only=True,
            client_order_id=f"trail-{stop_order.symbol.replace('/', '')}-{int(current_price * 100)}",
        )
        new_order = self.adapter.place_order(new_request)
        self.order_manager.register_order(new_order)
        return new_order