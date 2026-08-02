"""Audit logging for strategy decisions."""

from typing import Any

from analytics.event_store import EventStore
from analytics.models import AnalyticsEvent


class StrategyLogger:
    def __init__(self, store: EventStore) -> None:
        self.store = store

    def log_decision(self, strategy: str, symbol: str, action: str, confidence: float, reason: str, **details: Any) -> AnalyticsEvent:
        payload = {"strategy": strategy, "symbol": symbol, "action": action, "confidence": float(confidence), "reason": reason, **details}
        return self.store.append(AnalyticsEvent("strategy_decision", payload))
