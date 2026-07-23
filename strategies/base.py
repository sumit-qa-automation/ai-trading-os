"""Abstract base class for all strategies.

Defines the single contract every strategy in this layer must satisfy:
take a list of Signal objects in, return exactly one StrategyDecision out.
"""

from abc import ABC, abstractmethod
from typing import List

from signals.models import Signal
from strategies.models import StrategyDecision


class Strategy(ABC):
    """Base class for Strategies-layer strategies.

    A strategy's single responsibility is to combine one or more Signal
    objects into a single StrategyDecision. Strategies MUST NOT:
      - place, modify, or cancel orders
      - call the exchange, a broker, or any network service
      - call an AI/LLM
      - read or write a database
      - hold state across calls beyond simple, explicit configuration
        (e.g. thresholds or weights set at construction time)

    A strategy's output is advisory input to the AI Decision Layer, which
    itself does not have trading authority — only the deterministic Risk
    Management Engine has final authority to approve an order.
    """

    name: str = "BaseStrategy"

    @abstractmethod
    def evaluate(self, signals: List[Signal]) -> StrategyDecision:
        """Combine the given signals into a single StrategyDecision.

        Args:
            signals: Signal objects available for this decision cycle.
                Implementations decide which subset is relevant to them.

        Returns:
            A StrategyDecision summarizing this strategy's conclusion.

        Raises:
            ValueError: If the signals required by this strategy are not
                present in the input.
        """
        raise NotImplementedError