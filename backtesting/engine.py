"""Backtest orchestration that uses the live risk and execution components."""

from collections import Counter
from datetime import datetime
from typing import Callable, Dict, Iterable, List, Optional

from execution import Executor, OrderManager, OrderStatus, OrderType, SLTPManager
from portfolio import Portfolio
from risk import KillSwitch, RejectedTrade, RiskConfig, RiskEngine, TradeRequest

from backtesting.models import BacktestConfig, BacktestResult, Candle, TradeRecord
from backtesting.simulated_exchange import SimulatedExchange

TradeGenerator = Callable[[Candle], Optional[TradeRequest]]


class BacktestEngine:
    """Runs trade requests through real RiskEngine, Executor, SLTPManager and Portfolio.

    ``trade_generator`` receives each completed candle. Any returned request
    is evaluated by the actual risk engine and, if approved, sent through the
    actual executor; only the exchange adapter is simulated.
    """

    def __init__(self, risk_config: Optional[RiskConfig] = None, config: Optional[BacktestConfig] = None) -> None:
        self.config = config or BacktestConfig()
        self.risk_engine = RiskEngine(risk_config)

    def run(self, candles: Iterable[Candle], trade_generator: TradeGenerator) -> BacktestResult:
        bars = list(candles)
        if not bars:
            raise ValueError("candles must not be empty")
        if not callable(trade_generator):
            raise TypeError("trade_generator must be callable")
        if any(not isinstance(bar, Candle) for bar in bars):
            raise TypeError("every item in candles must be a Candle")
        if any(bars[index].timestamp > bars[index + 1].timestamp for index in range(len(bars) - 1)):
            raise ValueError("candles must be sorted by timestamp")

        exchange = SimulatedExchange(self.config.slippage_bps, self.config.commission_bps)
        orders = OrderManager()
        kill_switch = KillSwitch()
        executor = Executor(exchange, orders, SLTPManager(exchange, orders), kill_switch, retry_delay_seconds=0)
        portfolio = Portfolio(self.config.starting_equity)
        protective_to_position: Dict[str, str] = {}
        exit_reasons: Dict[str, str] = {}
        rejections: Counter = Counter()
        equity_curve: List[tuple[datetime, float]] = []

        for candle in bars:
            for fill in exchange.process_candle(candle):
                position_id = protective_to_position.get(fill.order_id)
                if position_id is None:
                    continue
                position = portfolio.position_manager.get_position(position_id)
                if position.status.value == "OPEN":
                    portfolio.close_position(position_id, fill.average_fill_price)
                    exit_reasons[position_id] = "STOP_LOSS" if fill.order_type.name.startswith("STOP") else "TAKE_PROFIT"
                    self._cancel_sibling_protection(position_id, fill.order_id, protective_to_position, exchange, orders)

            exchange.set_candle(candle)
            account = portfolio.to_account_state({candle.symbol: candle.close}, kill_switch.is_active)
            request = trade_generator(candle)
            if request is not None:
                if not isinstance(request, TradeRequest):
                    raise TypeError("trade_generator must return a TradeRequest or None")
                verdict = self.risk_engine.evaluate(request, account)
                if isinstance(verdict, RejectedTrade):
                    rejections[verdict.rejection_reason] += 1
                else:
                    before = {order.order_id for order in exchange.orders}
                    result = executor.execute(verdict)
                    if result.success and result.order is not None and result.order.status == OrderStatus.FILLED:
                        position = portfolio.open_position(verdict)
                        for order in exchange.orders:
                            if order.order_id not in before and order.order_type != OrderType.MARKET:
                                protective_to_position[order.order_id] = position.position_id

            equity_curve.append((candle.timestamp, portfolio.get_equity({candle.symbol: candle.close})))

        if self.config.close_open_positions_at_end:
            final = bars[-1]
            for position in list(portfolio.position_manager.get_open_positions()):
                portfolio.close_position(position.position_id, final.close)
                exit_reasons[position.position_id] = "END_OF_BACKTEST"

        records = [
            TradeRecord(p.position_id, p.symbol, p.entry_price, p.exit_price, p.quantity, p.realized_pnl,
                        exit_reasons.get(p.position_id, "UNKNOWN"), p.opened_at, p.closed_at)
            for p in portfolio.position_manager.get_closed_positions()
        ]
        ending_equity = portfolio.get_equity()
        return BacktestResult(self.config.starting_equity, ending_equity,
                              (ending_equity / self.config.starting_equity - 1.0) * 100.0,
                              records, sum(rejections.values()), dict(rejections), equity_curve)

    @staticmethod
    def _cancel_sibling_protection(position_id: str, filled_id: str, mapping: Dict[str, str],
                                   exchange: SimulatedExchange, orders: OrderManager) -> None:
        for order_id, owner_id in list(mapping.items()):
            if owner_id == position_id and order_id != filled_id:
                order = exchange.get_order_status(order_id, exchange.get_order_status(filled_id, exchange.orders[0].symbol).symbol)
                if order.status == OrderStatus.SUBMITTED:
                    exchange.cancel_order(order_id, order.symbol)
                    orders.update_order(order_id, status=OrderStatus.CANCELLED)
