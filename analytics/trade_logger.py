"""Audit logging for risk verdicts, orders, and completed trades."""

from typing import Any

from analytics.event_store import EventStore
from analytics.models import AnalyticsEvent


class TradeLogger:
    """Writes the execution-side events needed for a complete trade audit trail."""

    def __init__(self, store: EventStore) -> None:
        self.store = store

    def log_risk_decision(self, symbol: str, side: str, decision: str, reason: str, **details: Any) -> AnalyticsEvent:
        return self._log("risk_decision", symbol=symbol, side=side, decision=decision, reason=reason, **details)

    def log_order(self, order_id: str, symbol: str, status: str, **details: Any) -> AnalyticsEvent:
        return self._log("order", order_id=order_id, symbol=symbol, status=status, **details)

    def log_trade(self, position_id: str, symbol: str, realized_pnl: float, **details: Any) -> AnalyticsEvent:
        return self._log("trade", position_id=position_id, symbol=symbol, realized_pnl=float(realized_pnl), **details)

    def _log(self, event_type: str, **payload: Any) -> AnalyticsEvent:
        return self.store.append(AnalyticsEvent(event_type, payload))
