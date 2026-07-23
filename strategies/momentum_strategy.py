"""Momentum strategy.

Combines the momentum family of signals (RSI, MACD, Stochastic, CCI) via
weighted voting, so stronger and more-trusted oscillators carry more
influence than a single noisy reading.
"""

from typing import Dict, List

from signals.models import Signal
from strategies.base import Strategy
from strategies.models import StrategyDecision
from strategies.utils import filter_by_indicator, validate_signals, weighted_vote

DEFAULT_WEIGHTS: Dict[str, float] = {
    "RSI": 1.0,
    "MACD": 1.2,
    "STOCHASTIC": 0.8,
    "CCI": 1.0,
}


class MomentumStrategy(Strategy):
    """Trades in the direction favored by a weighted vote of momentum indicators.

    MACD is weighted slightly higher by default since it reflects both
    trend and momentum; Stochastic is weighted slightly lower since it is
    the most prone to noise in choppy markets. Weights are overridable at
    construction time.
    """

    name = "MOMENTUM"
    REQUIRED_INDICATORS = frozenset(DEFAULT_WEIGHTS.keys())

    def __init__(self, weights: Dict[str, float] = None) -> None:
        """Initialize the strategy.

        Args:
            weights: Optional override for indicator weights. Must cover
                every indicator this strategy uses. Defaults to
                DEFAULT_WEIGHTS.

        Raises:
            ValueError: If weights is provided but missing any required
                indicator.
        """
        self.weights = dict(DEFAULT_WEIGHTS if weights is None else weights)
        missing = self.REQUIRED_INDICATORS - self.weights.keys()
        if missing:
            raise ValueError(f"weights is missing entries for: {sorted(missing)}")

    def evaluate(self, signals: List[Signal]) -> StrategyDecision:
        """Evaluate momentum signals via weighted vote.

        Args:
            signals: All signals available this cycle. Only signals whose
                indicator_name is in REQUIRED_INDICATORS are used.

        Returns:
            A StrategyDecision reflecting the momentum indicators' weighted
            consensus.

        Raises:
            TypeError: If signals is not a list of Signal objects.
            ValueError: If none of the required momentum indicators are
                present in signals.
        """
        validate_signals(signals)
        relevant = filter_by_indicator(signals, set(self.REQUIRED_INDICATORS))
        if not relevant:
            raise ValueError(
                f"{self.name} requires at least one signal from {sorted(self.REQUIRED_INDICATORS)}"
            )

        action, confidence = weighted_vote(relevant, self.weights)
        indicator_names = sorted(s.indicator_name for s in relevant)
        reason = (
            f"Weighted vote across {len(relevant)} momentum signal(s) "
            f"({', '.join(indicator_names)}) -> {action}"
        )

        return StrategyDecision(
            action=action,
            strategy_name=self.name,
            confidence=confidence,
            contributing_signals=relevant,
            reason=reason,
        )