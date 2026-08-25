from decimal import Decimal

import pytest

from exchange.delta_exchange_adapter import DeltaExchangeAdapter
from exchange.delta_products import ResolvedProduct
from exchange.exceptions import ValidationError
from exchange.models import Order as DeltaOrder
from exchange.models import Product
from execution.exchange_adapter import NonRetryableExchangeError
from execution.executor import Executor
from execution.models import OrderRequest, OrderStatus, OrderType
from execution.order_manager import OrderManager
from execution.sl_tp_manager import SLTPManager
from risk import ApprovedTrade, KillSwitch
from risk.enums import OrderSide


class FakeProducts:
    def __init__(self):
        product = Product(id=27, symbol="BTCUSD", contract_value=Decimal("0.001"), tick_size=Decimal("0.5"))
        self.product = ResolvedProduct("BTCUSD", 27, product)

    def resolve(self, symbol):
        if symbol != "BTCUSD":
            raise ValidationError("symbol is not permitted")
        return self.product


class FakeOrders:
    def __init__(self):
        self.kwargs = None

    def place_order(self, **kwargs):
        self.kwargs = kwargs
        return DeltaOrder(id=123, product_symbol="BTCUSD", side=kwargs["side"], order_type=kwargs["order_type"], size=kwargs["size"], unfilled_size=kwargs["size"], state="open")

    def get_order(self, order_id):
        return DeltaOrder(id=order_id, product_symbol="BTCUSD", side="buy", order_type="market_order", size=Decimal("50"), unfilled_size=Decimal("0"), state="closed", average_fill_price=Decimal("65000"))


class RecordingOrders(FakeOrders):
    """Offline stand-in: records payloads and never performs HTTP."""

    def __init__(self):
        super().__init__()
        self.calls = []

    def place_order(self, **kwargs):
        self.calls.append(kwargs)
        order_id = len(self.calls)
        is_entry = kwargs["order_type"] == "market_order"
        return DeltaOrder(
            id=order_id,
            product_symbol="BTCUSD",
            side=kwargs["side"],
            order_type=kwargs["order_type"],
            size=kwargs["size"],
            unfilled_size=Decimal("0") if is_entry else kwargs["size"],
            state="closed" if is_entry else "open",
        )


def test_demo_adapter_converts_base_quantity_and_uses_take_profit_stop_type():
    service = FakeOrders()
    adapter = DeltaExchangeAdapter(service, FakeProducts())
    request = OrderRequest("BTCUSD", OrderSide.SELL, OrderType.TAKE_PROFIT_MARKET, 0.05, stop_price=65000, reduce_only=True)

    order = adapter.place_order(request)

    assert service.kwargs["product_id"] == 27
    assert service.kwargs["size"] == Decimal("50")
    assert service.kwargs["order_type"] == "stop_market_order"
    assert service.kwargs["stop_order_type"] == "take_profit_order"
    assert order.status == OrderStatus.SUBMITTED


def test_demo_adapter_rejects_disallowed_symbol_and_invalid_contract_multiple():
    adapter = DeltaExchangeAdapter(FakeOrders(), FakeProducts())
    with pytest.raises(NonRetryableExchangeError):
        adapter.place_order(OrderRequest("ETHUSD", OrderSide.BUY, OrderType.MARKET, 0.01))
    with pytest.raises(NonRetryableExchangeError):
        adapter.place_order(OrderRequest("BTCUSD", OrderSide.BUY, OrderType.MARKET, 0.0005))


def test_demo_adapter_safely_normalizes_contract_quantity_and_protective_tick_prices():
    service = FakeOrders()
    adapter = DeltaExchangeAdapter(service, FakeProducts())

    adapter.place_order(OrderRequest("BTCUSD", OrderSide.BUY, OrderType.MARKET, 0.0509))
    assert service.kwargs["size"] == Decimal("50")
    adapter.place_order(OrderRequest("BTCUSD", OrderSide.SELL, OrderType.STOP_MARKET, 0.0509, stop_price=99_000.1, reduce_only=True))
    assert service.kwargs["size"] == Decimal("50")
    assert service.kwargs["stop_price"] == Decimal("99000.5")
    adapter.place_order(OrderRequest("BTCUSD", OrderSide.SELL, OrderType.TAKE_PROFIT_MARKET, 0.0509, stop_price=102_000.4, reduce_only=True))
    assert service.kwargs["stop_price"] == Decimal("102000.0")


def test_demo_adapter_maps_closed_delta_order_to_filled():
    adapter = DeltaExchangeAdapter(FakeOrders(), FakeProducts())
    order = adapter.get_order_status("123", "BTCUSD")
    assert order.status == OrderStatus.FILLED
    assert order.filled_quantity == 0.05
    assert order.average_fill_price == 65000.0


def test_approved_trade_maps_to_exact_delta_entry_stop_and_take_profit_payloads_offline():
    """Smoke test the full execution mapping without an HTTP client or API call."""
    orders = RecordingOrders()
    adapter = DeltaExchangeAdapter(orders, FakeProducts())
    manager = OrderManager()
    executor = Executor(adapter, manager, SLTPManager(adapter, manager), KillSwitch(), retry_delay_seconds=0)
    trade = ApprovedTrade(
        symbol="BTCUSD", side=OrderSide.BUY, entry_price=100_000.0,
        stop_loss_price=99_000.0, take_profit_price=102_000.0,
        position_size=0.05, risk_amount=50.0, risk_reward_ratio=2.0,
        strategy_name="smoke", reason="offline mapping validation",
    )

    result = executor.execute(trade)

    assert result.success is True
    assert len(orders.calls) == 3
    entry, stop_loss, take_profit = orders.calls
    assert entry == {
        "product_id": 27, "size": Decimal("50"), "side": "buy",
        "order_type": "market_order", "limit_price": None, "stop_price": None,
        "stop_order_type": None, "client_order_id": entry["client_order_id"], "reduce_only": False,
    }
    assert stop_loss["product_id"] == 27
    assert stop_loss["size"] == Decimal("50")
    assert stop_loss["side"] == "sell"
    assert stop_loss["order_type"] == "stop_market_order"
    assert stop_loss["stop_price"] == Decimal("99000.0")
    assert stop_loss["stop_order_type"] == "stop_loss_order"
    assert stop_loss["reduce_only"] is True
    assert take_profit["product_id"] == 27
    assert take_profit["size"] == Decimal("50")
    assert take_profit["side"] == "sell"
    assert take_profit["order_type"] == "stop_market_order"
    assert take_profit["stop_price"] == Decimal("102000.0")
    assert take_profit["stop_order_type"] == "take_profit_order"
    assert take_profit["reduce_only"] is True
