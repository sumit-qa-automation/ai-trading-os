"""Portfolio snapshots and equity-curve extraction."""

from typing import Any, List, Tuple

from analytics.event_store import EventStore
from analytics.models import AnalyticsEvent


class PerformanceLogger:
    def __init__(self, store: EventStore) -> None:
        self.store = store

    def log_portfolio_snapshot(self, equity: float, exposure: float, open_trade_count: int, **details: Any) -> AnalyticsEvent:
        payload = {"equity": float(equity), "exposure": float(exposure), "open_trade_count": int(open_trade_count), **details}
        return self.store.append(AnalyticsEvent("portfolio_snapshot", payload))


def equity_curve(store: EventStore) -> List[Tuple[str, float]]:
    """Return persisted portfolio equity points in event order."""
    return [(event.timestamp.isoformat(), float(event.payload["equity"])) for event in store.read("portfolio_snapshot")]
