"""Pure analytics calculations over persisted events."""

from analytics.event_store import EventStore
from analytics.models import AnalyticsMetrics


def calculate_metrics(store: EventStore) -> AnalyticsMetrics:
    """Calculate trade statistics and drawdown from the persistent journal."""
    pnls = [float(event.payload["realized_pnl"]) for event in store.read("trade")]
    wins = [pnl for pnl in pnls if pnl > 0]
    losses = [pnl for pnl in pnls if pnl < 0]
    snapshots = store.read("portfolio_snapshot")
    equities = [float(event.payload["equity"]) for event in snapshots]
    peak = 0.0
    max_drawdown = 0.0
    for equity in equities:
        peak = max(peak, equity)
        if peak:
            max_drawdown = max(max_drawdown, (peak - equity) / peak)
    gross_profit = sum(wins)
    gross_loss = abs(sum(losses))
    return AnalyticsMetrics(
        total_trades=len(pnls), winning_trades=len(wins), losing_trades=len(losses),
        win_rate=len(wins) / len(pnls) if pnls else 0.0, gross_profit=gross_profit,
        gross_loss=gross_loss, net_pnl=sum(pnls),
        profit_factor=gross_profit / gross_loss if gross_loss else (float("inf") if gross_profit else 0.0),
        max_drawdown_pct=max_drawdown, latest_equity=equities[-1] if equities else None,
    )
