"""Exposure and open-trade-count gate checks.

MaxOpenTradesCheck implements the standard RiskCheck interface (it only
needs the account snapshot). ExposureCheck deliberately does NOT
implement RiskCheck: it needs the proposed trade's notional value, which
is only known after position sizing has run — so the Risk Engine calls it
as a separate, explicit step rather than looping it in with the other
gate checks.
"""

from typing import Optional

from risk.base import RiskCheck
from risk.enums import RejectionReason
from risk.models import AccountState, RiskConfig, TradeRequest
from risk.utils import validate_positive


class MaxOpenTradesCheck(RiskCheck):
    """Blocks new trades once the open trade count hits the configured max."""

    name = "MAX_OPEN_TRADES"

    def check(self, request: TradeRequest, account: AccountState, config: RiskConfig) -> Optional[str]:
        """Check whether opening one more trade would breach the max.

        Args:
            request: The proposed trade (unused directly, present for
                interface consistency).
            account: Current account snapshot.
            config: Risk limits configuration.

        Returns:
            None if under the limit, otherwise a rejection message.
        """
        if account.open_trade_count >= config.max_open_trades:
            return (
                f"Open trade count ({account.open_trade_count}) already at or above "
                f"max_open_trades ({config.max_open_trades})"
            )
        return None


class ExposureCheck:
    """Blocks a trade if it would push total exposure past the configured max.

    Not a RiskCheck subclass — see module docstring for why.
    """

    name = "MAX_EXPOSURE"
    rejection_reason = RejectionReason.MAX_EXPOSURE_EXCEEDED

    def check(self, proposed_notional: float, account: AccountState, config: RiskConfig) -> Optional[str]:
        """Check whether adding this trade's notional would breach max exposure.

        Args:
            proposed_notional: Notional (currency) value of the proposed
                trade, i.e. position_size * entry_price. Must be positive.
            account: Current account snapshot.
            config: Risk limits configuration.

        Returns:
            None if under the limit, otherwise a rejection message.

        Raises:
            TypeError: If proposed_notional is not numeric.
            ValueError: If proposed_notional is non-positive.
        """
        proposed_notional = validate_positive(proposed_notional, "proposed_notional")

        if account.equity == 0:
            return "Account equity is zero; cannot evaluate exposure"

        projected_exposure = account.current_exposure + proposed_notional
        max_allowed = account.equity * config.max_exposure_pct

        if projected_exposure > max_allowed:
            return (
                f"Projected exposure ({projected_exposure:.2f}) would exceed max allowed "
                f"({max_allowed:.2f} = {config.max_exposure_pct:.2%} of equity {account.equity:.2f})"
            )
        return None