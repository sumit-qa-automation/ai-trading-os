"""Run a small persistent-analytics demonstration: python -m analytics.analytics_demo."""

from pathlib import Path

from analytics import AIAnalyticsLogger, EventStore, PerformanceLogger, SignalLogger, StrategyLogger, TradeLogger
from analytics.exporter import export_events_csv
from analytics.metrics import calculate_metrics
from analytics.reports import generate_performance_report


def main() -> None:
    path = Path("data/analytics_demo.jsonl")
    if path.exists():
        path.unlink()
    store = EventStore(path)
    signals, strategies, ai = SignalLogger(store), StrategyLogger(store), AIAnalyticsLogger(store)
    trades, performance = TradeLogger(store), PerformanceLogger(store)

    performance.log_portfolio_snapshot(10_000, 0, 0)
    signals.log_indicator("BTC/USDT", "RSI", 28.5, period=14)
    signals.log_signal("BTC/USDT", "BUY", 0.8, "RSI oversold")
    strategies.log_decision("MEAN_REVERSION", "BTC/USDT", "BUY", 0.8, "Signal confluence")
    ai.log_recommendation("strategy_advice", "BUY", "Momentum supports the setup", model="demo-model")
    trades.log_risk_decision("BTC/USDT", "BUY", "APPROVED", "Passed all limits")
    trades.log_order("SIM-1", "BTC/USDT", "FILLED", side="BUY", quantity=1.0)
    trades.log_trade("POS-1", "BTC/USDT", 250.0, exit_reason="TAKE_PROFIT")
    performance.log_portfolio_snapshot(10_250, 0, 0)

    print(generate_performance_report(store))
    print(f"\nRecorded events: {len(store.read())}")
    print(f"CSV export: {export_events_csv(store, 'reports/analytics_demo.csv')}")
    print(f"Journal: {path}")
    print(f"Net P&L: {calculate_metrics(store).net_pnl:.2f}")


if __name__ == "__main__":
    main()
