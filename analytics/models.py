"""Data shapes shared by the analytics module."""

from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any, Dict


@dataclass(frozen=True)
class AnalyticsEvent:
    """One immutable, timestamped event in the audit journal."""

    event_type: str
    payload: Dict[str, Any]
    timestamp: datetime = field(default_factory=lambda: datetime.now(timezone.utc))

    def __post_init__(self) -> None:
        if not isinstance(self.event_type, str) or not self.event_type.strip():
            raise ValueError("event_type must be a non-empty string")
        if not isinstance(self.payload, dict):
            raise TypeError("payload must be a dict")
        if not isinstance(self.timestamp, datetime):
            raise TypeError("timestamp must be a datetime")


@dataclass(frozen=True)
class AnalyticsMetrics:
    """Metrics derived from persisted trade and portfolio events."""

    total_trades: int
    winning_trades: int
    losing_trades: int
    win_rate: float
    gross_profit: float
    gross_loss: float
    net_pnl: float
    profit_factor: float
    max_drawdown_pct: float
    latest_equity: float | None
