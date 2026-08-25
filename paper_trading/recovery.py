"""Fail-closed startup recovery for an existing Delta Demo position."""

from dataclasses import dataclass

from exchange.account import AccountService
from exchange.delta_exchange_adapter import DeltaExchangeAdapter
from exchange.delta_products import ProductResolver
from execution import OrderManager, OrderType
from portfolio import Portfolio
from risk import ApprovedTrade, OrderSide


@dataclass(frozen=True)
class RecoveryResult:
    symbol: str
    position_recovered: bool
    active_orders_recovered: int


class DeltaStartupRecovery:
    """Rebuild local tracking from the authenticated Demo account at startup."""

    def __init__(self, account: AccountService, products: ProductResolver,
                 adapter: DeltaExchangeAdapter, manager: OrderManager, portfolio: Portfolio) -> None:
        self.account = account
        self.products = products
        self.adapter = adapter
        self.manager = manager
        self.portfolio = portfolio

    def recover(self, symbol: str) -> RecoveryResult:
        resolved = self.products.resolve(symbol)
        active_orders = self.adapter.get_active_orders(symbol)
        for order in active_orders:
            try:
                self.manager.register_order(order)
            except ValueError:
                pass

        remote = self.account.get_position(resolved.product_id)
        if remote is None or remote.size is None or remote.size == 0:
            return RecoveryResult(symbol, False, len(active_orders))
        if self.portfolio.position_manager.get_open_positions(symbol):
            return RecoveryResult(symbol, True, len(active_orders))
        if resolved.product.contract_value is None or remote.entry_price is None:
            raise RuntimeError("Cannot recover Delta position without contract value and entry price; refusing to trade")

        side = OrderSide.BUY if remote.size > 0 else OrderSide.SELL
        quantity = float(abs(remote.size) * resolved.product.contract_value)
        stop = next((order.stop_price for order in active_orders if order.order_type == OrderType.STOP_MARKET), None)
        target = next((order.stop_price for order in active_orders if order.order_type == OrderType.TAKE_PROFIT_MARKET), None)
        if stop is None or target is None:
            raise RuntimeError(
                f"Recovered {symbol} position has no complete stop-loss/take-profit protection; refusing to trade"
            )
        risk = quantity * abs(float(remote.entry_price) - stop)
        reward = abs(target - float(remote.entry_price)) / abs(float(remote.entry_price) - stop)
        self.portfolio.open_position(ApprovedTrade(
            symbol=symbol, side=side, entry_price=float(remote.entry_price),
            stop_loss_price=stop, take_profit_price=target, position_size=quantity,
            risk_amount=risk, risk_reward_ratio=reward, strategy_name="DELTA_STARTUP_RECOVERY",
            reason="Recovered from Delta Demo account at process startup",
        ))
        return RecoveryResult(symbol, True, len(active_orders))
