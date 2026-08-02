"""Persistent counterpart to agents.ai_logger.AILogger."""

from typing import Any, Optional

from analytics.event_store import EventStore
from analytics.models import AnalyticsEvent


class AIAnalyticsLogger:
    def __init__(self, store: EventStore) -> None:
        self.store = store

    def log_recommendation(self, category: str, recommendation: str, summary: str, model: Optional[str] = None, **details: Any) -> AnalyticsEvent:
        payload = {"category": category, "recommendation": recommendation, "summary": summary, "model": model, **details}
        return self.store.append(AnalyticsEvent("ai_recommendation", payload))
