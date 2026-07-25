"""Enumerations used throughout the Risk Management layer."""

from enum import Enum


class RiskDecisionType(Enum):
    """Final verdict the Risk Engine renders on a proposed trade."""

    APPROVED = "APPROVED"
    REJECTED = "REJECTED"

    def __str__(self) -> str:
        return self.value


class OrderSide(Enum):
    """Direction of the trade being risk-checked.

    Distinct from signals.SignalDirection and strategies.StrategyAction —
    this represents an actual proposed trade side, not an advisory
    reading. HOLD is deliberately excluded: nothing is risk-checked for a
    non-trade.
    """

    BUY = "BUY"
    SELL = "SELL"

    def __str__(self) -> str:
        return self.value


class RejectionReason(Enum):
    """Specific, machine-readable reason a trade was rejected.

    Kept as an enum (rather than free text) so downstream consumers
    (dashboard, logging, AI layer) can branch on rejection type without
    string parsing. RejectedTrade.reason still carries a human-readable
    message alongside this code.
    """

    KILL_SWITCH_ACTIVE = "KILL_SWITCH_ACTIVE"
    DAILY_LOSS_LIMIT_EXCEEDED = "DAILY_LOSS_LIMIT_EXCEEDED"
    MAX_DRAWDOWN_EXCEEDED = "MAX_DRAWDOWN_EXCEEDED"
    MAX_OPEN_TRADES_EXCEEDED = "MAX_OPEN_TRADES_EXCEEDED"
    MAX_EXPOSURE_EXCEEDED = "MAX_EXPOSURE_EXCEEDED"
    INVALID_POSITION_SIZE = "INVALID_POSITION_SIZE"
    INVALID_STOP_LOSS = "INVALID_STOP_LOSS"
    RISK_PER_TRADE_EXCEEDED = "RISK_PER_TRADE_EXCEEDED"

    def __str__(self) -> str:
        return self.value