"""Delta India demo implementation of the production ExchangeAdapter."""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal, ROUND_DOWN, ROUND_UP
from typing import Dict, Optional

from execution.exchange_adapter import ExchangeAdapter, NonRetryableExchangeError, TransientExchangeError
from execution.models import Order, OrderRequest, OrderStatus, OrderType
from exchange.delta_products import ProductResolver, ResolvedProduct
from exchange.exceptions import ConnectionError as DeltaConnectionError
from exchange.exceptions import DeltaExchangeError, RateLimitError, TimeoutError
from exchange.models import Order as DeltaOrder
from exchange.models import Product
from exchange.orders import OrderService
from risk.enums import OrderSide


@dataclass(frozen=True)
class _OrderRecord:
    order_type: OrderType
    base_quantity: float


class DeltaExchangeAdapter(ExchangeAdapter):
    """Execute only allowlisted BTCUSD/ETHUSD orders on Delta India Demo."""

    def __init__(self, orders: OrderService, products: ProductResolver) -> None:
        self._orders = orders
        self._products = products
        self._records: Dict[str, _OrderRecord] = {}

    def place_order(self, request: OrderRequest) -> Order:
        resolved = self._resolve(request.symbol)
        product = resolved.product
        normalized = self._normalize_request(request, product)
        try:
            delta_order = self._orders.place_order(
                product_id=resolved.product_id,
                size=self._to_contracts(normalized.quantity, product),
                side="buy" if normalized.side == OrderSide.BUY else "sell",
                order_type=self._delta_order_type(normalized.order_type),
                limit_price=self._price(normalized.price, product) if normalized.price is not None else None,
                stop_price=self._price(normalized.stop_price, product) if normalized.stop_price is not None else None,
                stop_order_type=self._stop_order_type(normalized.order_type),
                client_order_id=normalized.client_order_id,
                reduce_only=normalized.reduce_only,
            )
        except DeltaExchangeError as exc:
            raise self._translate(exc) from exc
        order = self._to_order(delta_order, normalized.order_type, product, normalized.quantity)
        self._records[order.order_id] = _OrderRecord(normalized.order_type, normalized.quantity)
        return order

    def cancel_order(self, order_id: str, symbol: str) -> bool:
        self._resolve(symbol)
        try:
            cancelled = self._orders.cancel_order(order_id)
        except DeltaExchangeError as exc:
            raise self._translate(exc) from exc
        return (cancelled.state or "").lower() in {"cancelled", "closed"}

    def modify_order(self, order_id: str, symbol: str, price: Optional[float] = None,
                     stop_price: Optional[float] = None, quantity: Optional[float] = None) -> Order:
        resolved = self._resolve(symbol)
        product = resolved.product
        try:
            source = self._orders.modify_order(
                order_id,
                size=self._to_contracts(quantity, product) if quantity is not None else None,
                limit_price=self._price(price, product) if price is not None else None,
                stop_price=self._price(stop_price, product) if stop_price is not None else None,
            )
        except DeltaExchangeError as exc:
            raise self._translate(exc) from exc
        record = self._records.get(order_id)
        order_type = record.order_type if record else self._infer_order_type(source)
        base_quantity = quantity if quantity is not None else (record.base_quantity if record else self._from_contracts(source.size, product))
        return self._to_order(source, order_type, product, base_quantity)

    def get_order_status(self, order_id: str, symbol: str) -> Order:
        resolved = self._resolve(symbol)
        try:
            source = self._orders.get_order(order_id)
        except DeltaExchangeError as exc:
            raise self._translate(exc) from exc
        record = self._records.get(order_id)
        order_type = record.order_type if record else self._infer_order_type(source)
        quantity = record.base_quantity if record else self._from_contracts(source.size, resolved.product)
        return self._to_order(source, order_type, resolved.product, quantity)

    def get_active_orders(self, symbol: str) -> list[Order]:
        """Load both open and pending Delta orders for restart recovery."""
        resolved = self._resolve(symbol)
        try:
            sources = self._orders.get_open_orders(product_id=resolved.product_id, state="open")
            sources += self._orders.get_open_orders(product_id=resolved.product_id, state="pending")
        except DeltaExchangeError as exc:
            raise self._translate(exc) from exc
        unique = {str(source.id): source for source in sources if source.id is not None}
        return [
            self._to_order(
                source, self._infer_order_type(source), resolved.product,
                self._from_contracts(source.size, resolved.product),
            )
            for source in unique.values()
        ]

    def _resolve(self, symbol: str) -> ResolvedProduct:
        try:
            return self._products.resolve(symbol)
        except DeltaExchangeError as exc:
            raise self._translate(exc) from exc

    @staticmethod
    def _to_contracts(base_quantity: float, product: Product) -> Decimal:
        if product.contract_value is None or product.contract_value <= 0:
            raise NonRetryableExchangeError("Delta product has no positive contract_value; refusing to size order")
        contracts = Decimal(str(base_quantity)) / product.contract_value
        if contracts != contracts.to_integral_value():
            raise NonRetryableExchangeError(
                f"quantity {base_quantity} is not an exact multiple of contract_value {product.contract_value}"
            )
        return Decimal(format(contracts, "f"))

    @classmethod
    def _normalize_request(cls, request: OrderRequest, product: Product) -> OrderRequest:
        """Round only in directions that cannot increase approved risk."""
        quantity = cls._normalized_base_quantity(request.quantity, product)
        return OrderRequest(
            symbol=request.symbol,
            side=request.side,
            order_type=request.order_type,
            quantity=quantity,
            price=cls._normalized_price(request.price, product, request, is_stop=False),
            stop_price=cls._normalized_price(request.stop_price, product, request, is_stop=True),
            reduce_only=request.reduce_only,
            client_order_id=request.client_order_id,
        )

    @staticmethod
    def _normalized_base_quantity(base_quantity: float, product: Product) -> float:
        if product.contract_value is None or product.contract_value <= 0:
            raise NonRetryableExchangeError("Delta product has no positive contract_value; refusing to size order")
        contracts = Decimal(str(base_quantity)) / product.contract_value
        lot_size = product.lot_size if product.lot_size and product.lot_size > 0 else Decimal("1")
        normalized_contracts = (contracts / lot_size).to_integral_value(rounding=ROUND_DOWN) * lot_size
        if normalized_contracts <= 0:
            raise NonRetryableExchangeError(
                f"quantity {base_quantity} is below Delta's minimum contract lot {product.contract_value * lot_size}"
            )
        return float(normalized_contracts * product.contract_value)

    @staticmethod
    def _normalized_price(value: Optional[float], product: Product, request: OrderRequest, *, is_stop: bool) -> Optional[float]:
        if value is None or product.tick_size is None or product.tick_size <= 0:
            return value
        rounding = ROUND_DOWN
        if is_stop and request.order_type in {OrderType.STOP_MARKET, OrderType.STOP_LIMIT}:
            rounding = ROUND_UP if request.side == OrderSide.SELL else ROUND_DOWN
        elif is_stop and request.order_type in {OrderType.TAKE_PROFIT_MARKET, OrderType.TAKE_PROFIT_LIMIT}:
            rounding = ROUND_DOWN if request.side == OrderSide.SELL else ROUND_UP
        aligned = (Decimal(str(value)) / product.tick_size).to_integral_value(rounding=rounding) * product.tick_size
        if aligned <= 0:
            raise NonRetryableExchangeError("normalized Delta price must be positive")
        return float(aligned)

    @staticmethod
    def _from_contracts(contracts: Optional[Decimal], product: Product) -> float:
        if contracts is None or product.contract_value is None:
            raise NonRetryableExchangeError("Delta order is missing contract size/value")
        return float(contracts * product.contract_value)

    @staticmethod
    def _price(value: float, product: Product) -> Decimal:
        price = Decimal(str(value))
        if product.tick_size is None or product.tick_size <= 0:
            return price
        aligned = (price / product.tick_size).to_integral_value(rounding=ROUND_DOWN) * product.tick_size
        if aligned != price:
            raise NonRetryableExchangeError(f"price {value} is not aligned to tick_size {product.tick_size}")
        return Decimal(format(price, "f"))

    @staticmethod
    def _delta_order_type(order_type: OrderType) -> str:
        return {
            OrderType.MARKET: "market_order", OrderType.LIMIT: "limit_order",
            OrderType.STOP_MARKET: "stop_market_order", OrderType.STOP_LIMIT: "stop_limit_order",
            OrderType.TAKE_PROFIT_MARKET: "stop_market_order", OrderType.TAKE_PROFIT_LIMIT: "stop_limit_order",
        }[order_type]

    @staticmethod
    def _stop_order_type(order_type: OrderType) -> Optional[str]:
        if order_type in {OrderType.STOP_MARKET, OrderType.STOP_LIMIT}:
            return "stop_loss_order"
        if order_type in {OrderType.TAKE_PROFIT_MARKET, OrderType.TAKE_PROFIT_LIMIT}:
            return "take_profit_order"
        return None

    @staticmethod
    def _infer_order_type(source: DeltaOrder) -> OrderType:
        if source.order_type == "stop_market_order":
            return OrderType.TAKE_PROFIT_MARKET if source.stop_order_type == "take_profit_order" else OrderType.STOP_MARKET
        if source.order_type == "stop_limit_order":
            return OrderType.TAKE_PROFIT_LIMIT if source.stop_order_type == "take_profit_order" else OrderType.STOP_LIMIT
        return OrderType.MARKET if source.order_type == "market_order" else OrderType.LIMIT

    def _to_order(self, source: DeltaOrder, order_type: OrderType, product: Product, base_quantity: float) -> Order:
        if source.id is None:
            raise NonRetryableExchangeError("Delta returned an order without an id")
        filled_contracts = source.filled_size
        if filled_contracts is None and source.size is not None and source.unfilled_size is not None:
            filled_contracts = source.size - source.unfilled_size
        return Order(
            order_id=str(source.id), client_order_id=source.client_order_id, symbol=product.symbol or "",
            side=OrderSide.BUY if source.side == "buy" else OrderSide.SELL, order_type=order_type,
            quantity=base_quantity, price=float(source.limit_price) if source.limit_price is not None else None,
            stop_price=float(source.stop_price) if source.stop_price is not None else None,
            status=self._status(source), filled_quantity=self._from_contracts(filled_contracts or Decimal("0"), product),
            average_fill_price=float(source.average_fill_price) if source.average_fill_price is not None else None,
        )

    @staticmethod
    def _status(source: DeltaOrder) -> OrderStatus:
        state = (source.state or "").lower()
        if state == "pending":
            return OrderStatus.PENDING
        if state == "cancelled":
            return OrderStatus.CANCELLED
        if state in {"rejected", "failed"}:
            return OrderStatus.REJECTED
        if state == "closed":
            return OrderStatus.FILLED
        if source.filled_size and source.filled_size > 0:
            return OrderStatus.PARTIALLY_FILLED
        return OrderStatus.SUBMITTED

    @staticmethod
    def _translate(exc: DeltaExchangeError) -> Exception:
        if isinstance(exc, (DeltaConnectionError, TimeoutError, RateLimitError)):
            return TransientExchangeError(str(exc))
        return NonRetryableExchangeError(str(exc))
