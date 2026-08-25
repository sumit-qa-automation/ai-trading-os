"""Offline tests for fail-closed protection after a filled entry."""

from risk import ApprovedTrade, KillSwitch, OrderSide

from execution import Executor, Order, OrderManager, OrderStatus, OrderType, SLTPManager
from execution.exchange_adapter import ExchangeAdapter, NonRetryableExchangeError
from execution.models import OrderRequest


class StopLossFailingAdapter(ExchangeAdapter):
    def __init__(self) -> None:
        self.requests: list[OrderRequest] = []

    def place_order(self, request: OrderRequest) -> Order:
        self.requests.append(request)
        if request.order_type == OrderType.STOP_MARKET:
            raise NonRetryableExchangeError("simulated stop rejection")
        return Order(
            order_id=str(len(self.requests)), client_order_id=request.client_order_id,
            symbol=request.symbol, side=request.side, order_type=request.order_type,
            quantity=request.quantity, price=request.price, stop_price=request.stop_price,
            status=OrderStatus.FILLED,
        )

    def cancel_order(self, order_id: str, symbol: str) -> bool:
        return True

    def modify_order(self, order_id: str, symbol: str, price=None, stop_price=None, quantity=None) -> Order:
        raise NotImplementedError

    def get_order_status(self, order_id: str, symbol: str) -> Order:
        raise NotImplementedError


def test_stop_loss_failure_submits_reduce_only_market_exit() -> None:
    adapter = StopLossFailingAdapter()
    manager = OrderManager()
    executor = Executor(adapter, manager, SLTPManager(adapter, manager), KillSwitch(), retry_delay_seconds=0)
    trade = ApprovedTrade(
        symbol="BTCUSD", side=OrderSide.BUY, entry_price=100_000,
        stop_loss_price=99_000, take_profit_price=102_000, position_size=0.01,
        risk_amount=10, risk_reward_ratio=2, strategy_name="test", reason="approved",
    )

    result = executor.execute(trade)

    assert result.success is True
    assert "emergency reduce-only exit submitted" in (result.error or "")
    assert [request.order_type for request in adapter.requests] == [
        OrderType.MARKET, OrderType.STOP_MARKET, OrderType.MARKET,
    ]
    emergency = adapter.requests[-1]
    assert emergency.side == OrderSide.SELL
    assert emergency.reduce_only is True
    assert emergency.quantity == 0.01
