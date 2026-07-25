"""Daily loss limit gate check."""

from typing import Optional

from risk.base import RiskCheck
from risk.models import AccountState, RiskConfig, TradeRequest


class DailyLossCheck(RiskCheck):
    """Blocks new trades once today's realized loss hits the configured max."""

    name = "DAILY_LOSS_LIMIT"

    def check(self, request: TradeRequest, account: AccountState, config: RiskConfig) -> Optional[str]:
        """Check today's realized P&L against the configured daily loss limit.

        Args:
            request: The proposed trade (unused directly, present for
                interface consistency).
            account: Current account snapshot.
            config: Risk limits configuration.

        Returns:
            None if today's loss is within limits, otherwise a rejection
            message.
        """
        if account.daily_starting_equity == 0:
            return None

        if account.daily_realized_pnl >= 0:
            return None

        loss_pct = abs(account.daily_realized_pnl) / account.daily_starting_equity

        if loss_pct >= config.max_daily_loss_pct:
            return (
                f"Today's realized loss ({loss_pct:.2%} of starting equity "
                f"{account.daily_starting_equity:.2f}) has reached or exceeded "
                f"max_daily_loss_pct ({config.max_daily_loss_pct:.2%})"
            )
        return None