"""Human-readable reports generated from the durable analytics journal."""

from analytics.event_store import EventStore
from analytics.metrics import calculate_metrics


def generate_performance_report(store: EventStore) -> str:
    metrics = calculate_metrics(store)
    profit_factor = "infinite" if metrics.profit_factor == float("inf") else f"{metrics.profit_factor:.2f}"
    return "\n".join([
        "# Analytics Performance Report", "", f"- Total trades: {metrics.total_trades}",
        f"- Win rate: {metrics.win_rate:.2%}", f"- Net P&L: {metrics.net_pnl:.2f}",
        f"- Profit factor: {profit_factor}", f"- Maximum drawdown: {metrics.max_drawdown_pct:.2%}",
        f"- Latest equity: {metrics.latest_equity if metrics.latest_equity is not None else 'N/A'}",
    ])
