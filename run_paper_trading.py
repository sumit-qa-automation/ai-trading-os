"""Run safe Delta Demo decision cycles.

Default: one dry-run cycle. Use --loop for continuous monitoring; it only
runs inside the configured IST trading window. Demo order submission remains
blocked unless DEMO_EXECUTION_ENABLED=true is explicitly set locally.
"""

import argparse
import os
import time
from datetime import datetime
from zoneinfo import ZoneInfo

from config.config import get_settings
from exchange.account import AccountService
from exchange.candles import CandleService
from exchange.delta_client_factory import create_demo_http_client
from exchange.delta_exchange_adapter import DeltaExchangeAdapter
from exchange.delta_products import ProductResolver
from exchange.market_data import MarketData
from exchange.orders import OrderService
from exchange.symbols import SymbolService
from execution import Executor, OrderManager, SLTPManager
from paper_trading.delta_state import DeltaAccountStateProvider
from paper_trading.file_kill_switch import FileKillSwitch
from paper_trading.runner import PaperTradingRunner
from paper_trading.recovery import DeltaStartupRecovery
from paper_trading.schedule import is_within_trading_window
from portfolio import Portfolio
from risk import KillSwitch, RiskConfig


def build_runner(execute_demo_orders: bool, risk_config: RiskConfig) -> tuple[PaperTradingRunner, FileKillSwitch]:
    client = create_demo_http_client()
    market = MarketData(client)
    products = ProductResolver(SymbolService(market))
    adapter = DeltaExchangeAdapter(OrderService(client), products)
    account_state = DeltaAccountStateProvider(AccountService(client), products)
    manager = OrderManager()
    kill_switch = KillSwitch()
    executor = Executor(adapter, manager, SLTPManager(adapter, manager), kill_switch, retry_delay_seconds=0)
    portfolio = Portfolio(10_000)
    runner = PaperTradingRunner(CandleService(market), executor, portfolio, account_state_provider=lambda: account_state.snapshot()[0], execute_demo_orders=execute_demo_orders, risk_config=risk_config)
    symbol = get_settings().trading_scope.symbol
    recovery = DeltaStartupRecovery(AccountService(client), products, adapter, manager, portfolio)
    recovered = recovery.recover(symbol)
    print(f"Startup recovery: position_recovered={recovered.position_recovered}, active_orders_recovered={recovered.active_orders_recovered}")
    return runner, FileKillSwitch(kill_switch)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--loop", action="store_true", help="Run continuously during the configured trading window")
    parser.add_argument("--poll-seconds", type=int, default=60, help="Delay between checks in loop mode")
    args = parser.parse_args()
    if args.poll_seconds < 30:
        parser.error("--poll-seconds must be at least 30")

    settings = get_settings()
    enabled = os.getenv("DEMO_EXECUTION_ENABLED", "false").strip().lower() == "true"
    risk_config = RiskConfig(
        max_risk_per_trade_pct=settings.risk.max_risk_per_trade_percent / 100,
        max_daily_loss_pct=settings.risk.max_daily_loss_percent / 100,
        max_open_trades=settings.risk.max_open_positions,
        max_exposure_pct=settings.risk.max_exposure_percent / 100,
        default_stop_loss_pct=settings.risk.default_stop_loss_percent / 100,
        default_risk_reward_ratio=settings.risk.default_take_profit_percent / settings.risk.default_stop_loss_percent,
    )
    runner, file_kill_switch = build_runner(enabled, risk_config)
    symbol = settings.trading_scope.symbol

    while True:
        now = datetime.now(ZoneInfo(settings.trading_window.timezone))
        active = is_within_trading_window(
            now, settings.trading_window.start_time, settings.trading_window.end_time, settings.trading_window.timezone
        )
        halted = file_kill_switch.refresh()
        if halted:
            print("KILL SWITCH ACTIVE: no new order can be submitted.")
        elif active:
            result = runner.run_once(symbol)
            print(result)
        else:
            print(f"Outside trading window ({now:%H:%M %Z}); no analysis or order submission.")
        print("DEMO EXECUTION ENABLED" if enabled else "DRY RUN: no order can be submitted")
        if not args.loop:
            return
        time.sleep(args.poll_seconds)


if __name__ == "__main__":
    main()
