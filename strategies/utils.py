"""Shared, pure helper functions for the Strategies layer.

No function here performs I/O, touches an exchange, calls AI, or holds
state across calls. Everything is deterministic and unit-testable in
isolation. This module contains the generic "how do I combine several
Signals into one action" logic; individual strategy classes decide which
signals to feed in and which combinator to use.
"""

from collections import Counter
from typing import Dict, List, Tuple

from signals.enums import SignalDirection
from signals.models import Signal
from strategies.enums import StrategyAction

_DIRECTION_TO_ACTION: Dict[SignalDirection, StrategyAction] = {
    SignalDirection.BUY: StrategyAction.BUY,
    SignalDirection.SELL: StrategyAction.SELL,
    SignalDirection.HOLD: StrategyAction.HOLD,
}


def clamp(value: float, low: float = 0.0, high: float = 1.0) -> float:
    """Clamp a numeric value into a [low, high] range.

    Args:
        value: The value to clamp.
        low: Lower bound (inclusive).
        high: Upper bound (inclusive).

    Returns:
        The clamped float value.
    """
    return max(low, min(high, float(value)))


def validate_signals(signals: List[Signal], name: str = "signals", min_count: int = 1) -> List[Signal]:
    """Validate a list of Signal objects.

    Args:
        signals: The object to validate.
        name: Name used in error messages, for easier debugging.
        min_count: Minimum number of signals required.

    Returns:
        The validated list, unchanged.

    Raises:
        TypeError: If signals is not a list, or contains non-Signal items.
        ValueError: If signals has fewer than min_count elements.
    """
    if not isinstance(signals, list):
        raise TypeError(f"{name} must be a list, got {type(signals)!r}")
    if not all(isinstance(item, Signal) for item in signals):
        raise TypeError(f"every item in {name} must be a Signal")
    if len(signals) < min_count:
        raise ValueError(f"{name} must contain at least {min_count} signal(s), got {len(signals)}")
    return signals


def validate_weights(signals: List[Signal], weights: Dict[str, float]) -> Dict[str, float]:
    """Validate that every signal has a corresponding non-negative weight.

    Args:
        signals: Signals that will be scored using these weights.
        weights: Mapping of indicator_name -> weight.

    Returns:
        The validated weights dict, unchanged.

    Raises:
        TypeError: If weights is not a dict.
        ValueError: If any signal's indicator_name is missing from weights,
            or any weight is negative.
    """
    if not isinstance(weights, dict):
        raise TypeError(f"weights must be a dict, got {type(weights)!r}")

    missing = sorted({s.indicator_name for s in signals if s.indicator_name not in weights})
    if missing:
        raise ValueError(f"weights is missing entries for: {missing}")

    negative = [name for name, w in weights.items() if w < 0]
    if negative:
        raise ValueError(f"weights must be non-negative, got negative weight(s) for: {negative}")

    return weights


def majority_vote(signals: List[Signal]) -> Tuple[StrategyAction, float]:
    """Combine signals by simple majority vote on direction.

    Confidence is the winning action's vote share (votes / total signals).
    A tie between the top actions resolves to HOLD with confidence 0.0,
    since the signals are not in agreement.

    Args:
        signals: Non-empty list of Signal objects to combine.

    Returns:
        A (StrategyAction, confidence) tuple.

    Raises:
        TypeError: If signals is not a list of Signal objects.
        ValueError: If signals is empty.
    """
    validate_signals(signals)

    counts = Counter(signal.direction for signal in signals)
    total = len(signals)
    top_count = max(counts.values())
    leaders = [direction for direction, count in counts.items() if count == top_count]

    if len(leaders) > 1:
        return StrategyAction.HOLD, 0.0

    winning_direction = leaders[0]
    confidence = clamp(top_count / total)
    return _DIRECTION_TO_ACTION[winning_direction], confidence


def weighted_vote(signals: List[Signal], weights: Dict[str, float]) -> Tuple[StrategyAction, float]:
    """Combine signals via weighted scoring.

    Each signal contributes `weight[indicator_name] * signal.signal_strength`
    to its direction's running score. The action with the highest score
    wins; confidence is that score normalized by the total weight actually
    cast (i.e. total weight of signals whose direction contributed).
    A tie between the top-scoring actions, or zero total weight, resolves
    to HOLD with confidence 0.0.

    Args:
        signals: Non-empty list of Signal objects to combine.
        weights: Mapping of indicator_name -> non-negative weight. Must
            contain an entry for every signal's indicator_name.

    Returns:
        A (StrategyAction, confidence) tuple.

    Raises:
        TypeError: If signals or weights have the wrong type.
        ValueError: If signals is empty, weights is missing entries, or
            contains negative weights.
    """
    validate_signals(signals)
    validate_weights(signals, weights)

    scores: Dict[StrategyAction, float] = {action: 0.0 for action in StrategyAction}
    total_weight = 0.0

    for signal in signals:
        weight = weights[signal.indicator_name]
        contribution = weight * signal.signal_strength
        scores[_DIRECTION_TO_ACTION[signal.direction]] += contribution
        total_weight += weight

    if total_weight == 0:
        return StrategyAction.HOLD, 0.0

    top_score = max(scores.values())
    leaders = [action for action, score in scores.items() if score == top_score]

    if len(leaders) > 1 or top_score == 0.0:
        return StrategyAction.HOLD, 0.0

    winning_action = leaders[0]
    confidence = clamp(scores[winning_action] / total_weight)
    return winning_action, confidence


def confluence_count(signals: List[Signal], direction: SignalDirection) -> int:
    """Count how many signals agree on a given direction.

    Args:
        signals: Signals to inspect.
        direction: The SignalDirection to count agreement for.

    Returns:
        The number of signals whose direction matches `direction`.

    Raises:
        TypeError: If signals is not a list of Signal objects, or direction
            is not a SignalDirection.
        ValueError: If signals is empty.
    """
    validate_signals(signals)
    if not isinstance(direction, SignalDirection):
        raise TypeError(f"direction must be a SignalDirection, got {type(direction)!r}")
    return sum(1 for signal in signals if signal.direction == direction)


def filter_by_indicator(signals: List[Signal], indicator_names: set) -> List[Signal]:
    """Filter signals down to a set of indicator names.

    Args:
        signals: Signals to filter.
        indicator_names: Set of indicator_name values to keep.

    Returns:
        A new list containing only signals whose indicator_name is in
        indicator_names. May be empty if none match.

    Raises:
        TypeError: If signals is not a list of Signal objects, or
            indicator_names is not a set.
    """
    validate_signals(signals, min_count=0)
    if not isinstance(indicator_names, set):
        raise TypeError(f"indicator_names must be a set, got {type(indicator_names)!r}")
    return [signal for signal in signals if signal.indicator_name in indicator_names]