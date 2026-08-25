"""Offline startup recovery tests; no Delta client is created."""

from decimal import Decimal

import pytest

from exchange.delta_products import ResolvedProduct
from exchange.models import Position, Product
from execution import Order, OrderManager, OrderStatus, OrderType
from paper_trading.recovery import DeltaStartupRecovery
from portfolio import Portfolio
from risk import OrderSide


class FakeProducts:
    def __init__(self) -> None:
        self.value = ResolvedProduct(
            "BTCUSD", 84, Product(id=84, symbol="BTCUSD", contract_value=Decimal("0.001")),
        )

    def resolve(self, symbol: str) -> ResolvedProduct:
        assert symbol == "BTCUSD"
        return self.value


class FakeAccount:
    def __init__(self, position: Position | None) -> None:
        self.position = position

    def get_position(self, product_id: int) -> Position | None:
        assert product_id == 84
        return self.position


class FakeAdapter:
    def __init__(self, orders: list[Order]) -> None:
        self.orders = orders

    def get_active_orders(self, symbol: str) -> list[Order]:
        assert symbol == "BTCUSD"
        return self.orders


def _order(order_id: str, order_type: OrderType, stop_price: float) -> Order:
    return Order(
        order_id=order_id, client_order_id=None, symbol="BTCUSD", side=OrderSide.SELL,
        order_type=order_type, quantity=0.05, price=None, stop_price=stop_price,
        status=OrderStatus.PENDING,
    )


def test_recovery_rebuilds_local_position_and_protective_orders() -> None:
    remote = Position(product_id=84, product_symbol="BTCUSD", size=Decimal("50"), entry_price=Decimal("100000"))
    manager, portfolio = OrderManager(), Portfolio(10_000)
    recovery = DeltaStartupRecovery(
        FakeAccount(remote), FakeProducts(),
        FakeAdapter([_order("sl", OrderType.STOP_MARKET, 99_000), _order("tp", OrderType.TAKE_PROFIT_MARKET, 102_000)]),
        manager, portfolio,
    )

    result = recovery.recover("BTCUSD")

    position = portfolio.position_manager.get_open_positions("BTCUSD")[0]
    assert result.position_recovered is True
    assert result.active_orders_recovered == 2
    assert position.side == OrderSide.BUY
    assert position.quantity == 0.05
    assert position.stop_loss_price == 99_000
    assert position.take_profit_price == 102_000
    assert len(manager.get_open_orders("BTCUSD")) == 2


def test_recovery_fails_closed_for_unprotected_remote_position() -> None:
    remote = Position(product_id=84, product_symbol="BTCUSD", size=Decimal("50"), entry_price=Decimal("100000"))
    recovery = DeltaStartupRecovery(FakeAccount(remote), FakeProducts(), FakeAdapter([]), OrderManager(), Portfolio(10_000))

    with pytest.raises(RuntimeError, match="no complete stop-loss/take-profit"):
        recovery.recover("BTCUSD")
