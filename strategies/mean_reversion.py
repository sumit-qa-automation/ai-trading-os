"""Mean-reversion strategy.

Combines the reversion-oriented signals (RSI, CCI, pivot-level reversal,
Fibonacci reaction) via majority vote. These signals already encode
contrarian logic individually (e.g. RSI fires BUY on oversold, expecting a
bounce), so this strategy simply looks for agreement among them rather than
re-deriving reversion logic itself.
"""

from typing import List

from signals.models import Signal
from strategies.base import Strategy
from strategies.models import StrategyDecision
from strategies.utils import filter_by_indicator, majority_vote, validate_signals


class MeanReversionStrategy(Strategy):
    """Trades a reversion back toward the mean when reversion indicators agree."""

    name = "MEAN_REVERSION"
    REQUIRED_INDICATORS = frozenset({"RSI", "CCI", "PIVOT_REVERSAL", "FIBONACCI_REACTION"})

    def evaluate(self, signals: List[Signal]) -> StrategyDecision:
        """Evaluate reversion signals via majority vote.

        Args:
            signals: All signals available this cycle. Only signals whose
                indicator_name is in REQUIRED_INDICATORS are used.

        Returns:
            A StrategyDecision reflecting the reversion indicators'
            consensus.

        Raises:
            TypeError: If signals is not a list of Signal objects.
            ValueError: If none of the required reversion indicators are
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
            f"Majority vote across {len(relevant)} reversion signal(s) "
            f"({', '.join(indicator_names)}) -> {action}"
        )

        return StrategyDecision(
            action=action,
            strategy_name=self.name,
            confidence=confidence,
            contributing_signals=relevant,
            reason=reason,
        )