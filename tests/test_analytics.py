from pathlib import Path

from analytics import EventStore, PerformanceLogger, TradeLogger
from analytics.exporter import export_events_csv
from analytics.metrics import calculate_metrics
from analytics.reports import generate_performance_report


def test_persistent_journal_metrics_report_and_export():
    journal = Path("data/analytics_test.jsonl")
    journal.unlink(missing_ok=True)
    store = EventStore(journal)
    performance = PerformanceLogger(store)
    trades = TradeLogger(store)
    performance.log_portfolio_snapshot(1_000, 0, 0)
    trades.log_trade("POS-1", "BTC/USDT", 100)
    performance.log_portfolio_snapshot(1_100, 0, 0)
    trades.log_trade("POS-2", "BTC/USDT", -50)
    performance.log_portfolio_snapshot(1_050, 0, 0)

    metrics = calculate_metrics(store)
    assert metrics.total_trades == 2
    assert metrics.win_rate == 0.5
    assert metrics.net_pnl == 50
    assert metrics.max_drawdown_pct == (1_100 - 1_050) / 1_100
    assert "Total trades: 2" in generate_performance_report(store)
    assert export_events_csv(store, "reports/analytics_test.csv").exists()
