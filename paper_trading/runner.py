"""One-cycle Delta India Demo trading runner; dry-run is the default."""

from __future__ import annotations

from dataclasses import dataclass, replace
from typing import Callable, List, Optional

from analytics import EventStore, PerformanceLogger, SignalLogger, StrategyLogger, TradeLogger
from exchange.candles import CandleService
from execution import Executor, OrderStatus, OrderType
from portfolio import Portfolio
from risk import AccountState, ApprovedTrade, OrderSide, RejectedTrade, RiskConfig, RiskEngine, TradeRequest
from signals.momentum import macd_signal, rsi_signal
from strategies.enums import StrategyAction
from strategies.momentum_strategy import MomentumStrategy
from indicators.momentum import macd, rsi


@dataclass(frozen=True)
class CycleResult:
    symbol: str
    action: str
    risk_verdict: str
    submitted: bool
    message: str


class PaperTradingRunner:
    """Run a closed-candle strategy cycle and safely reconcile its local state."""

    def __init__(self, candles: CandleService, executor: Executor, portfolio: Portfolio,
                 account_state_provider: Optional[Callable[[], AccountState]] = None,
                 analytics_path: str = "data/paper_trading.jsonl", execute_demo_orders: bool = False,
                 trail_pct: float = 0.01, risk_config: Optional[RiskConfig] = None) -> None:
        self.candles, self.executor, self.portfolio = candles, executor, portfolio
        self.account_state_provider = account_state_provider
        self.execute_demo_orders, self.trail_pct = execute_demo_orders, trail_pct
        store = EventStore(analytics_path)
        self.signals, self.strategies = SignalLogger(store), StrategyLogger(store)
        self.trades, self.performance = TradeLogger(store), PerformanceLogger(store)
        self.risk, self.strategy = RiskEngine(risk_config or RiskConfig(max_open_trades=1)), MomentumStrategy()
        self._last_processed_candle: dict[str, object] = {}
        self._pending_entries: dict[str, ApprovedTrade] = {}

    def run_once(self, symbol: str, resolution: str = "5m", limit: int = 50) -> CycleResult:
        bars = self.candles.get_candles(symbol, resolution, limit)
        # The final exchange candle may still be forming. Analyse only the
        # previous, completed candle to prevent look-ahead and duplicate orders.
        completed_bars = [bar for bar in bars[:-1] if bar.close is not None]
        if len(completed_bars) < 15:
            raise ValueError("at least 35 completed candles are required for the RSI strategy")
        candle_time = completed_bars[-1].time
        if candle_time is not None and self._last_processed_candle.get(symbol) == candle_time:
            return CycleResult(symbol, "SKIPPED", "ALREADY_PROCESSED", False, "Latest completed candle was already analysed")
        if candle_time is not None:
            self._last_processed_candle[symbol] = candle_time
        closes: List[float] = [float(bar.close) for bar in completed_bars]
        current = closes[-1]
        self._reconcile_entry_orders(symbol)
        self._reconcile_protective_orders(symbol, current)
        self._maintain_trailing_stop(symbol, current)
        rsi_values = rsi(closes, period=14)
        macd_values = macd(closes)
        signals = [rsi_signal(rsi_values), macd_signal(macd_values["macd"], macd_values["signal"])]
        self.signals.log_indicator(symbol, "RSI", float(rsi_values.iloc[-1]), period=14, resolution=resolution)
        self.signals.log_indicator(symbol, "MACD", float(macd_values["macd"].iloc[-1]), resolution=resolution)
        for signal in signals:
            self.signals.log_signal(symbol, signal.direction.value, signal.signal_strength, signal.reason, indicator=signal.indicator_name)
        decision = self.strategy.evaluate(signals)
        self.strategies.log_decision(decision.strategy_name, symbol, decision.action.value, decision.confidence, decision.reason)
        self.performance.log_portfolio_snapshot(self.portfolio.get_equity({symbol: current}), 0.0, len(self.portfolio.position_manager.get_open_positions()), price=current)
        if decision.action == StrategyAction.HOLD:
            return CycleResult(symbol, "HOLD", "NOT_REQUESTED", False, decision.reason)
        side = OrderSide.BUY if decision.action == StrategyAction.BUY else OrderSide.SELL
        stop_pct = self.risk.config.default_stop_loss_pct
        risk_reward = self.risk.config.default_risk_reward_ratio
        if side == OrderSide.BUY:
            stop = current * (1 - stop_pct)
            target = current + (current - stop) * risk_reward
        else:
            stop = current * (1 + stop_pct)
            target = current - (stop - current) * risk_reward
        request = TradeRequest(symbol, side, current, decision.strategy_name, stop, target, decision.confidence)
        account = self.account_state_provider() if self.account_state_provider else self.portfolio.to_account_state({symbol: current})
        verdict = self.risk.evaluate(request, account)
        if isinstance(verdict, RejectedTrade):
            self.trades.log_risk_decision(symbol, side.value, "REJECTED", verdict.reason, rejection_reason=verdict.rejection_reason.value)
            return CycleResult(symbol, decision.action.value, "REJECTED", False, verdict.reason)
        self.trades.log_risk_decision(symbol, side.value, "APPROVED", verdict.reason, risk_amount=verdict.risk_amount)
        if not self.execute_demo_orders:
            return CycleResult(symbol, decision.action.value, "APPROVED_DRY_RUN", False, "Dry run: no Delta order submitted")
        known_orders = {order.order_id for order in self.executor.order_manager.get_all_orders()}
        result = self.executor.execute(verdict)
        if result.success and result.order and result.order.status == OrderStatus.FILLED:
            self._open_filled_position(verdict, result.order.quantity)
        elif result.success and result.order:
            self._pending_entries[result.order.order_id] = self._with_actual_quantity(verdict, result.order.quantity)
        self._log_execution_orders(symbol, known_orders, result.success, result.error)
        return CycleResult(symbol, decision.action.value, "APPROVED", result.success, result.error or "Delta Demo order submitted")

    def _with_actual_quantity(self, trade: ApprovedTrade, quantity: float) -> ApprovedTrade:
        """Use the adapter's contract-normalized base quantity in local state."""
        return replace(
            trade,
            position_size=quantity,
            risk_amount=quantity * abs(trade.entry_price - trade.stop_loss_price),
        )

    def _open_filled_position(self, trade: ApprovedTrade, quantity: float) -> None:
        if not self.portfolio.position_manager.get_open_positions(trade.symbol):
            self.portfolio.open_position(self._with_actual_quantity(trade, quantity))

    def _log_execution_orders(self, symbol: str, known_orders: set[str], success: bool, error: Optional[str]) -> None:
        new_orders = [order for order in self.executor.order_manager.get_all_orders() if order.order_id not in known_orders]
        if not new_orders and not success:
            self.trades.log_order("NONE", symbol, "FAILED", error=error)
        for order in new_orders:
            self.trades.log_order(
                order.order_id, symbol, order.status.value, side=order.side.value,
                order_type=order.order_type.value, quantity=order.quantity, price=order.price,
                stop_price=order.stop_price,
                reduce_only=order.order_type in {OrderType.STOP_MARKET, OrderType.TAKE_PROFIT_MARKET},
                error=error,
            )

    def _reconcile_entry_orders(self, symbol: str) -> None:
        for order_id, trade in list(self._pending_entries.items()):
            if trade.symbol != symbol:
                continue
            updated = self.executor.adapter.get_order_status(order_id, symbol)
            self.executor.order_manager.update_order(
                order_id, status=updated.status, filled_quantity=updated.filled_quantity,
                average_fill_price=updated.average_fill_price,
            )
            if updated.status == OrderStatus.FILLED:
                self._open_filled_position(trade, updated.filled_quantity or trade.position_size)
                self.trades.log_order(order_id, symbol, "FILLED", filled_quantity=updated.filled_quantity,
                                      average_fill_price=updated.average_fill_price)
                del self._pending_entries[order_id]
            elif updated.status in {OrderStatus.CANCELLED, OrderStatus.REJECTED, OrderStatus.FAILED}:
                self.trades.log_order(order_id, symbol, updated.status.value)
                del self._pending_entries[order_id]

    def _reconcile_protective_orders(self, symbol: str, current_price: float) -> None:
        position = next(iter(self.portfolio.position_manager.get_open_positions(symbol)), None)
        if position is None:
            return
        for order in self.executor.order_manager.get_all_orders():
            if order.symbol != symbol or order.order_type not in {OrderType.STOP_MARKET, OrderType.TAKE_PROFIT_MARKET}:
                continue
            updated = self.executor.adapter.get_order_status(order.order_id, symbol)
            self.executor.order_manager.update_order(order.order_id, status=updated.status, filled_quantity=updated.filled_quantity, average_fill_price=updated.average_fill_price)
            if updated.status == OrderStatus.FILLED:
                self.trades.log_order(order.order_id, symbol, "FILLED", filled_quantity=updated.filled_quantity,
                                      average_fill_price=updated.average_fill_price)
                for sibling in self.executor.order_manager.get_open_orders(symbol):
                    if sibling.order_id == order.order_id or sibling.order_type not in {OrderType.STOP_MARKET, OrderType.TAKE_PROFIT_MARKET}:
                        continue
                    try:
                        self.executor.cancel(sibling.order_id, symbol)
                        self.trades.log_order(sibling.order_id, symbol, "CANCELLED", reason="sibling_protective_order_filled")
                    except Exception as exc:  # Exit completed; record failed cleanup without masking it.
                        self.trades.log_order(sibling.order_id, symbol, "CANCEL_FAILED", error=str(exc))
                self.portfolio.close_position(position.position_id, updated.average_fill_price or current_price)
                self.trades.log_trade(position.position_id, symbol, position.realized_pnl or 0.0, exit_order_id=order.order_id)
                return

    def _maintain_trailing_stop(self, symbol: str, current_price: float) -> None:
        position = next(iter(self.portfolio.position_manager.get_open_positions(symbol)), None)
        if position is None:
            return
        for order in self.executor.order_manager.get_open_orders(symbol):
            if order.order_type == OrderType.STOP_MARKET:
                moved = self.executor.sl_tp_manager.update_trailing_stop(order, current_price, position.side, self.trail_pct)
                if moved:
                    self.trades.log_order(moved.order_id, symbol, "TRAILING_STOP_UPDATED", stop_price=moved.stop_price)
                return
