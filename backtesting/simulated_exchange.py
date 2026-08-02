"""Deterministic candle-driven implementation of the execution adapter."""

from datetime import datetime, timezone
from typing import Dict, List, Optional

from execution.exchange_adapter import ExchangeAdapter, NonRetryableExchangeError
from execution.models import Order, OrderRequest, OrderStatus, OrderType
from risk.enums import OrderSide

from backtesting.models import Candle


class SimulatedExchange(ExchangeAdapter):
    """In-memory exchange that fills production orders against OHLC candles.

    Market orders fill immediately at the current candle close. Protective
    orders are evaluated on later candles. When a bar reaches both a stop and
    target, the stop is filled first, a deliberately conservative assumption.
    """

    def __init__(self, slippage_bps: float = 0.0, commission_bps: float = 0.0) -> None:
        self.slippage_bps = float(slippage_bps)
        self.commission_bps = float(commission_bps)
        self._orders: Dict[str, Order] = {}
        self._counter = 0
        self._current_candle: Optional[Candle] = None

    @property
    def orders(self) -> List[Order]:
        return list(self._orders.values())

    def set_candle(self, candle: Candle) -> None:
        self._current_candle = candle

    def place_order(self, request: OrderRequest) -> Order:
        if self._current_candle is None:
            raise NonRetryableExchangeError("a market candle must be set before placing an order")
        if request.symbol != self._current_candle.symbol:
            raise NonRetryableExchangeError("order symbol does not match current candle")
        self._counter += 1
        order = Order(
            order_id=f"SIM-{self._counter}", client_order_id=request.client_order_id,
            symbol=request.symbol, side=request.side, order_type=request.order_type,
            quantity=float(request.quantity), price=request.price, stop_price=request.stop_price,
            status=OrderStatus.SUBMITTED,
        )
        self._orders[order.order_id] = order
        if request.order_type == OrderType.MARKET:
            self._fill(order, self._current_candle.close)
        return order

    def cancel_order(self, order_id: str, symbol: str) -> bool:
        order = self._get(order_id, symbol)
        if order.status not in (OrderStatus.SUBMITTED, OrderStatus.PENDING, OrderStatus.PARTIALLY_FILLED):
            return False
        order.status = OrderStatus.CANCELLED
        order.updated_at = datetime.now(timezone.utc)
        return True

    def modify_order(self, order_id: str, symbol: str, price: Optional[float] = None,
                     stop_price: Optional[float] = None, quantity: Optional[float] = None) -> Order:
        order = self._get(order_id, symbol)
        if order.status not in (OrderStatus.SUBMITTED, OrderStatus.PENDING):
            raise NonRetryableExchangeError("only open orders can be modified")
        if price is not None:
            order.price = price
        if stop_price is not None:
            order.stop_price = stop_price
        if quantity is not None:
            order.quantity = quantity
        order.updated_at = datetime.now(timezone.utc)
        return order

    def get_order_status(self, order_id: str, symbol: str) -> Order:
        return self._get(order_id, symbol)

    def process_candle(self, candle: Candle) -> List[Order]:
        """Fill triggered protective orders and return orders filled by this bar."""
        self.set_candle(candle)
        triggered = []
        open_orders = [o for o in self._orders.values() if o.symbol == candle.symbol and o.status == OrderStatus.SUBMITTED]
        # Stops are processed before targets to remove optimistic intrabar bias.
        for kinds in ((OrderType.STOP_MARKET, OrderType.STOP_LIMIT), (OrderType.TAKE_PROFIT_MARKET, OrderType.TAKE_PROFIT_LIMIT)):
            for order in open_orders:
                if order.status != OrderStatus.SUBMITTED or order.order_type not in kinds or order.stop_price is None or not self._is_triggered(order, candle):
                    continue
                self._fill(order, order.stop_price)
                triggered.append(order)
        return triggered

    def _is_triggered(self, order: Order, candle: Candle) -> bool:
        if order.order_type in (OrderType.STOP_MARKET, OrderType.STOP_LIMIT):
            return candle.low <= order.stop_price if order.side == OrderSide.SELL else candle.high >= order.stop_price
        return candle.high >= order.stop_price if order.side == OrderSide.SELL else candle.low <= order.stop_price

    def _fill(self, order: Order, reference_price: float) -> None:
        direction = 1.0 if order.side == OrderSide.BUY else -1.0
        order.average_fill_price = reference_price * (1.0 + direction * self.slippage_bps / 10_000.0)
        order.filled_quantity = order.quantity
        order.status = OrderStatus.FILLED
        order.updated_at = datetime.now(timezone.utc)

    def _get(self, order_id: str, symbol: str) -> Order:
        order = self._orders.get(order_id)
        if order is None or order.symbol != symbol:
            raise NonRetryableExchangeError(f"order '{order_id}' not found")
        return order
