"""Breakout strategy.

Combines the breakout-style signals (Bollinger, Keltner, Donchian) using a
confluence rule: breakouts are noisy individually, so this strategy only
calls BUY/SELL when at least `min_agreement` of the available breakout
signals agree on the same direction. Otherwise it holds.
"""

from typing import List

from signals.enums import SignalDirection
from signals.models import Signal
from strategies.base import Strategy
from strategies.enums import StrategyAction
from strategies.models import StrategyDecision
from strategies.utils import clamp, confluence_count, filter_by_indicator, validate_signals


class BreakoutStrategy(Strategy):
    """Trades a breakout only when multiple breakout indicators confirm it."""

    name = "BREAKOUT"
    REQUIRED_INDICATORS = frozenset({"BOLLINGER_BREAKOUT", "KELTNER_BREAKOUT", "DONCHIAN_BREAKOUT"})

    def __init__(self, min_agreement: int = 2) -> None:
        """Initialize the strategy.

        Args:
            min_agreement: Minimum number of breakout signals that must
                agree on the same direction before this strategy will call
                BUY or SELL instead of HOLD. Must be a positive integer.

        Raises:
            ValueError: If min_agreement is not a positive integer.
        """
        if not isinstance(min_agreement, int) or isinstance(min_agreement, bool) or min_agreement < 1:
            raise ValueError("min_agreement must be a positive integer")
        self.min_agreement = min_agreement

    def evaluate(self, signals: List[Signal]) -> StrategyDecision:
        """Evaluate breakout signals via a confluence rule.

        Args:
            signals: All signals available this cycle. Only signals whose
                indicator_name is in REQUIRED_INDICATORS are used.

        Returns:
            A StrategyDecision reflecting whether enough breakout
            indicators agree to act.

        Raises:
            TypeError: If signals is not a list of Signal objects.
            ValueError: If none of the required breakout indicators are
                present in signals.
        """
        validate_signals(signals)
        relevant = filter_by_indicator(signals, set(self.REQUIRED_INDICATORS))
        if not relevant:
            raise ValueError(
                f"{self.name} requires at least one signal from {sorted(self.REQUIRED_INDICATORS)}"
            )

        buy_votes = confluence_count(relevant, SignalDirection.BUY)
        sell_votes = confluence_count(relevant, SignalDirection.SELL)
        total = len(relevant)
        indicator_names = sorted(s.indicator_name for s in relevant)

        if buy_votes >= self.min_agreement and buy_votes > sell_votes:
            action = StrategyAction.BUY
            confidence = clamp(buy_votes / total)
            reason = (
                f"{buy_votes}/{total} breakout signal(s) confirm a bullish breakout "
                f"({', '.join(indicator_names)})"
            )
        elif sell_votes >= self.min_agreement and sell_votes > buy_votes:
            action = StrategyAction.SELL
            confidence = clamp(sell_votes / total)
            reason = (
                f"{sell_votes}/{total} breakout signal(s) confirm a bearish breakout "
                f"({', '.join(indicator_names)})"
            )
        else:
            action = StrategyAction.HOLD
            confidence = 0.0
            reason = (
                f"Insufficient confluence for a breakout (need >= {self.min_agreement} agreeing; "
                f"got BUY={buy_votes}, SELL={sell_votes} of {total})"
            )

        return StrategyDecision(
            action=action,
            strategy_name=self.name,
            confidence=confidence,
            contributing_signals=relevant,
            reason=reason,
        )