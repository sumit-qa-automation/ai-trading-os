"""Trend-following strategy.

Combines the trend family of signals (EMA crossover, SMA crossover,
Ichimoku Cloud) into a single directional call via majority vote: trade
with the trend only when a majority of trend indicators agree.
"""

from typing import List

from signals.models import Signal
from strategies.base import Strategy
from strategies.models import StrategyDecision
from strategies.utils import filter_by_indicator, majority_vote, validate_signals


class TrendFollowingStrategy(Strategy):
    """Trades in the direction the majority of trend indicators agree on."""

    name = "TREND_FOLLOWING"
    REQUIRED_INDICATORS = frozenset({"EMA_CROSSOVER", "SMA_CROSSOVER", "ICHIMOKU"})

    def evaluate(self, signals: List[Signal]) -> StrategyDecision:
        """Evaluate trend signals via majority vote.

        Args:
            signals: All signals available this cycle. Only signals whose
                indicator_name is in REQUIRED_INDICATORS are used.

        Returns:
            A StrategyDecision reflecting the trend indicators' consensus.

        Raises:
            TypeError: If signals is not a list of Signal objects.
            ValueError: If none of the required trend indicators are
                present in signals.
        """
        validate_signals(signals)
        relevant = filter_by_indicator(signals, set(self.REQUIRED_INDICATORS))
        if not relevant:
            raise ValueError(
                f"{self.name} requires at least one signal from {sorted(self.REQUIRED_INDICATORS)}"
            )

        action, confidence = majority_vote(relevant)
        indicator_names = sorted(s.indicator_name for s in relevant)
        reason = (
            f"Majority vote across {len(relevant)} trend signal(s) "
            f"({', '.join(indicator_names)}) -> {action}"
        )

        return StrategyDecision(
            action=action,
            strategy_name=self.name,
            confidence=confidence,
            contributing_signals=relevant,
            reason=reason,
        )