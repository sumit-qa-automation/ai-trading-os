"""Multi-factor strategy.

Combines every signal category (trend, momentum, volatility, volume,
support & resistance) into one overall consensus decision via weighted
voting. This is the broadest strategy in the layer — useful as a single
top-level "what is everything saying right now" read, complementary to the
narrower single-category strategies.
"""

from typing import Dict, List

from signals.models import Signal
from strategies.base import Strategy
from strategies.models import StrategyDecision
from strategies.utils import validate_signals, weighted_vote

# Default weight per indicator. Values reflect a modest, defensible prior:
# trend and momentum indicators carry the most weight since they are
# directly directional; volume indicators are treated as confirmation
# (lower weight) rather than primary signals.
DEFAULT_WEIGHTS: Dict[str, float] = {
    "EMA_CROSSOVER": 1.2,
    "SMA_CROSSOVER": 1.0,
    "ICHIMOKU": 1.2,
    "RSI": 1.0,
    "MACD": 1.2,
    "STOCHASTIC": 0.8,
    "CCI": 0.8,
    "BOLLINGER_BREAKOUT": 1.0,
    "KELTNER_BREAKOUT": 1.0,
    "VWAP": 0.6,
    "OBV_TREND": 0.6,
    "CMF": 0.6,
    "DONCHIAN_BREAKOUT": 1.0,
    "PIVOT_REVERSAL": 0.8,
    "FIBONACCI_REACTION": 0.8,
}


class MultiFactorStrategy(Strategy):
    """Trades in the direction favored by a weighted vote across all indicator categories."""

    name = "MULTI_FACTOR"

    def __init__(self, weights: Dict[str, float] = None) -> None:
        """Initialize the strategy.

        Args:
            weights: Optional override for indicator weights. Any
                indicator not present in this mapping falls back to its
                DEFAULT_WEIGHTS entry (or 1.0 if entirely unknown).
                Defaults to DEFAULT_WEIGHTS.
        """
        self.weights = dict(DEFAULT_WEIGHTS)
        if weights is not None:
            self.weights.update(weights)

    def evaluate(self, signals: List[Signal]) -> StrategyDecision:
        """Evaluate all available signals via weighted vote.

        Unlike the category-specific strategies, this strategy places no
        restriction on which indicators must be present — it simply scores
        whatever signals it is given. Any signal whose indicator_name is
        not already covered by self.weights is assigned a default weight
        of 1.0 so this strategy never raises on an unrecognized indicator.

        Args:
            signals: All signals available this cycle.

        Returns:
            A StrategyDecision reflecting the full weighted consensus.

        Raises:
            TypeError: If signals is not a list of Signal objects.
            ValueError: If signals is empty.
        """
        validate_signals(signals)

        effective_weights = dict(self.weights)
        for signal in signals:
            effective_weights.setdefault(signal.indicator_name, 1.0)

        action, confidence = weighted_vote(signals, effective_weights)
        indicator_names = sorted({s.indicator_name for s in signals})
        reason = (
            f"Weighted vote across {len(signals)} signal(s) spanning "
            f"{len(indicator_names)} indicator(s) ({', '.join(indicator_names)}) -> {action}"
        )

        return StrategyDecision(
            action=action,
            strategy_name=self.name,
            confidence=confidence,
            contributing_signals=list(signals),
            reason=reason,
        )