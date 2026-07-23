"""Enumerations used throughout the Strategies layer."""

from enum import Enum


class StrategyAction(Enum):
    """Standardized output action of a strategy.

    This mirrors `signals.enums.SignalDirection` in vocabulary, but is a
    distinct type on purpose: a Signal describes what one indicator is
    saying, while a StrategyAction describes what a strategy has decided
    after combining potentially many signals. Keeping them separate types
    stops a Signal from ever being passed downstream as if it were already
    a strategy-level decision.
    """

    BUY = "BUY"
    SELL = "SELL"
    HOLD = "HOLD"

    def __str__(self) -> str:
        return self.value