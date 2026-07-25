"""Max-drawdown gate check."""

from typing import Optional

from risk.base import RiskCheck
from risk.models import AccountState, RiskConfig, TradeRequest


class DrawdownCheck(RiskCheck):
    """Blocks new trades once equity has fallen too far from its peak."""

    name = "MAX_DRAWDOWN"

    def check(self, request: TradeRequest, account: AccountState, config: RiskConfig) -> Optional[str]:
        """Check current drawdown from peak equity against the configured max.

        Args:
            request: The proposed trade (unused directly, present for
                interface consistency).
            account: Current account snapshot.
            config: Risk limits configuration.

        Returns:
            None if drawdown is within limits, otherwise a rejection
            message.
        """
        if account.peak_equity == 0:
            return None

        drawdown_pct = (account.peak_equity - account.equity) / account.peak_equity

        if drawdown_pct >= config.max_drawdown_pct:
            return (
                f"Current drawdown ({drawdown_pct:.2%}) has reached or exceeded "
                f"max_drawdown_pct ({config.max_drawdown_pct:.2%}); peak_equity="
                f"{account.peak_equity:.2f}, equity={account.equity:.2f}"
            )
        return None