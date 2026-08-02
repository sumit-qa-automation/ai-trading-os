"""Audit logging for indicator values and normalized signals."""

from typing import Any

from analytics.event_store import EventStore
from analytics.models import AnalyticsEvent


class SignalLogger:
    def __init__(self, store: EventStore) -> None:
        self.store = store

    def log_indicator(self, symbol: str, indicator: str, value: Any, **details: Any) -> AnalyticsEvent:
        return self.store.append(AnalyticsEvent("indicator", {"symbol": symbol, "indicator": indicator, "value": value, **details}))

    def log_signal(self, symbol: str, signal: str, confidence: float, reason: str, **details: Any) -> AnalyticsEvent:
        return self.store.append(AnalyticsEvent("signal", {"symbol": symbol, "signal": signal, "confidence": float(confidence), "reason": reason, **details}))
