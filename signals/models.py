"""Data models for the Signals layer."""

from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Union

from signals.enums import SignalDirection

# A signal's `value` may be a single scalar (e.g. the RSI reading that
# triggered it), a dict of related scalars (e.g. multiple Ichimoku lines),
# or None if the underlying indicator does not carry a single numeric
# representation.
SignalValue = Union[float, dict, None]


@dataclass(frozen=True)
class Signal:
    """A standardized output of the Signals layer.

    Signals are immutable, self-contained records describing what a single
    indicator is saying at a single point in time. They carry no knowledge
    of strategy, portfolio, risk, or execution concerns — those belong to
    higher layers.

    Attributes:
        direction: The signal's directional call (BUY, SELL, or HOLD).
        indicator_name: Name of the indicator/technique that produced this
            signal (e.g. "RSI", "EMA_CROSSOVER", "ICHIMOKU").
        signal_strength: Confidence/intensity of the signal, in the closed
            interval [0.0, 1.0]. 0.0 means negligible conviction, 1.0 means
            maximum conviction. This is NOT a probability of profit.
        value: The raw numeric value(s) that produced the signal. Can be a
            single float, a dict of named floats, or None.
        reason: Short, human-readable explanation of why this signal fired.
        timestamp: UTC timestamp the signal corresponds to.
    """

    direction: SignalDirection
    indicator_name: str
    signal_strength: float
    value: SignalValue
    reason: str
    timestamp: datetime = field(default_factory=lambda: datetime.now(timezone.utc))

    def __post_init__(self) -> None:
        if not isinstance(self.direction, SignalDirection):
            raise TypeError(
                f"direction must be a SignalDirection, got {type(self.direction)!r}"
            )
        if not isinstance(self.indicator_name, str) or not self.indicator_name.strip():
            raise ValueError("indicator_name must be a non-empty string")
        if not isinstance(self.signal_strength, (int, float)):
            raise TypeError("signal_strength must be numeric")
        if not (0.0 <= float(self.signal_strength) <= 1.0):
            raise ValueError(
                f"signal_strength must be within [0.0, 1.0], got {self.signal_strength}"
            )
        if not isinstance(self.reason, str) or not self.reason.strip():
            raise ValueError("reason must be a non-empty string")
        if not isinstance(self.timestamp, datetime):
            raise TypeError("timestamp must be a datetime instance")