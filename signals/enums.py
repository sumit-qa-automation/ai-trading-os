"""Enumerations used throughout the Signals layer."""

from enum import Enum


class SignalDirection(Enum):
    """Standardized trading signal direction.

    This is the only vocabulary the Signals layer is allowed to speak.
    Strategy-level concepts (position sizing, entry/exit rules, conviction
    tiers, etc.) do NOT belong here.
    """

    BUY = "BUY"
    SELL = "SELL"
    HOLD = "HOLD"

    def __str__(self) -> str:
        return self.value