"""Data models for the Strategies layer."""

from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import List

from signals.models import Signal
from strategies.enums import StrategyAction


@dataclass(frozen=True)
class StrategyDecision:
    """The standardized output of the Strategies layer.

    A StrategyDecision is what a single strategy concluded after combining
    one or more Signal objects. It carries no knowledge of AI, risk limits,
    position sizing, or execution — those belong to layers further down the
    pipeline. In particular, a StrategyDecision is advisory: it is an input
    to the AI Decision Layer, not an order.

    Attributes:
        action: The strategy's directional call (BUY, SELL, or HOLD).
        strategy_name: Name of the strategy that produced this decision
            (e.g. "TREND_FOLLOWING", "MOMENTUM", "MULTI_FACTOR").
        confidence: How strongly the underlying signals agreed, in the
            closed interval [0.0, 1.0]. This is NOT a probability of
            profit — it reflects signal agreement/strength only.
        contributing_signals: The Signal objects this decision was derived
            from. Must contain at least one signal.
        reason: Short, human-readable explanation of how the decision was
            reached.
        timestamp: UTC timestamp the decision corresponds to.
    """

    action: StrategyAction
    strategy_name: str
    confidence: float
    contributing_signals: List[Signal]
    reason: str
    timestamp: datetime = field(default_factory=lambda: datetime.now(timezone.utc))

    def __post_init__(self) -> None:
        if not isinstance(self.action, StrategyAction):
            raise TypeError(f"action must be a StrategyAction, got {type(self.action)!r}")
        if not isinstance(self.strategy_name, str) or not self.strategy_name.strip():
            raise ValueError("strategy_name must be a non-empty string")
        if not isinstance(self.confidence, (int, float)):
            raise TypeError("confidence must be numeric")
        if not (0.0 <= float(self.confidence) <= 1.0):
            raise ValueError(f"confidence must be within [0.0, 1.0], got {self.confidence}")
        if not isinstance(self.contributing_signals, list) or not self.contributing_signals:
            raise ValueError("contributing_signals must be a non-empty list")
        if not all(isinstance(s, Signal) for s in self.contributing_signals):
            raise TypeError("every item in contributing_signals must be a Signal")
        if not isinstance(self.reason, str) or not self.reason.strip():
            raise ValueError("reason must be a non-empty string")
        if not isinstance(self.timestamp, datetime):
            raise TypeError("timestamp must be a datetime instance")