"""Abstract base class for risk gate checks.

A RiskCheck answers exactly one yes/no question about whether a trade is
allowed to proceed. It must not compute position sizing, stop-loss, or
take-profit values — those live in position_sizing.py / stop_loss.py /
take_profit.py as pure calculator functions instead. Keeping "may this
trade happen" (checks) separate from "what should the numbers be"
(calculators) is what lets the Risk Engine compose them independently.
"""

from abc import ABC, abstractmethod
from typing import Optional

from risk.models import AccountState, RiskConfig, TradeRequest


class RiskCheck(ABC):
    """Base class for a single deterministic gate the Risk Engine runs.

    Implementations MUST be pure and deterministic: given the same
    request/account/config, always return the same verdict. No I/O, no
    exchange calls, no randomness, no hidden state.
    """

    name: str = "BaseRiskCheck"

    @abstractmethod
    def check(
        self, request: TradeRequest, account: AccountState, config: RiskConfig
    ) -> Optional[str]:
        """Evaluate whether the trade request passes this check.

        Args:
            request: The proposed trade.
            account: Current account/portfolio snapshot.
            config: Risk limits configuration.

        Returns:
            None if the check passes. A human-readable rejection reason
            string if it fails.
        """
        raise NotImplementedError