"""The Risk Engine: deterministic final authority over every proposed trade.

Per the system's design principles, the Risk Engine is the only component
with final say over whether a trade proceeds. It is fully deterministic —
same inputs always produce the same ApprovedTrade or RejectedTrade — and
has no dependency on AI, the exchange, or any I/O. It only reads the
AccountState snapshot it's given; it never fetches state itself.

Pipeline for each TradeRequest:
  1. Kill switch check (cheapest, and has final say over everything else).
  2. Daily loss limit check.
  3. Max drawdown check.
  4. Max open trades check.
  5. Resolve stop-loss (explicit or default) and validate it sits on the
     correct side of entry for the requested side.
  6. Resolve take-profit (explicit or default via risk:reward ratio).
  7. Size the position so its risk equals config.max_risk_per_trade_pct
     of equity.
  8. Exposure check against the resulting notional value.
  9. Return an ApprovedTrade with final numbers, or a RejectedTrade with
     a specific RejectionReason.
"""

from typing import List, Union

from risk.base import RiskCheck
from risk.daily_loss import DailyLossCheck
from risk.drawdown import DrawdownCheck
from risk.enums import OrderSide, RejectionReason
from risk.exposure import ExposureCheck, MaxOpenTradesCheck
from risk.kill_switch import KillSwitchCheck
from risk.models import AccountState, ApprovedTrade, RejectedTrade, RiskConfig, TradeRequest
from risk.position_sizing import calculate_notional_value, calculate_position_size, calculate_risk_amount
from risk.stop_loss import calculate_fixed_stop_loss
from risk.take_profit import calculate_risk_reward_ratio, calculate_take_profit_from_rr

# Map each gate-check's name to the RejectionReason it produces. Kept as a
# lookup so the loop over pre-sizing checks doesn't need a long if/elif
# chain to translate "which check failed" into a machine-readable code.
_CHECK_REJECTION_REASONS = {
    "KILL_SWITCH": RejectionReason.KILL_SWITCH_ACTIVE,
    "DAILY_LOSS_LIMIT": RejectionReason.DAILY_LOSS_LIMIT_EXCEEDED,
    "MAX_DRAWDOWN": RejectionReason.MAX_DRAWDOWN_EXCEEDED,
    "MAX_OPEN_TRADES": RejectionReason.MAX_OPEN_TRADES_EXCEEDED,
}


class RiskEngine:
    """Deterministic orchestrator that turns a TradeRequest into a verdict."""

    def __init__(self, config: RiskConfig = None) -> None:
        """Initialize the Risk Engine.

        Args:
            config: Risk limits to enforce. Defaults to RiskConfig()'s
                defaults if not provided.
        """
        self.config = config if config is not None else RiskConfig()

        # Order matters: kill switch first (cheapest, final say), then the
        # account-level gates that don't require any trade-specific math.
        self._pre_sizing_checks: List[RiskCheck] = [
            KillSwitchCheck(),
            DailyLossCheck(),
            DrawdownCheck(),
            MaxOpenTradesCheck(),
        ]
        self._exposure_check = ExposureCheck()

    def evaluate(self, request: TradeRequest, account: AccountState) -> Union[ApprovedTrade, RejectedTrade]:
        """Evaluate a proposed trade and return a final verdict.

        Args:
            request: The proposed trade.
            account: Current account/portfolio snapshot.

        Returns:
            An ApprovedTrade if every check passes, otherwise a
            RejectedTrade describing the first check that failed.

        Raises:
            TypeError: If request is not a TradeRequest or account is not
                an AccountState.
        """
        if not isinstance(request, TradeRequest):
            raise TypeError(f"request must be a TradeRequest, got {type(request)!r}")
        if not isinstance(account, AccountState):
            raise TypeError(f"account must be an AccountState, got {type(account)!r}")

        # --- Stage 1: account-level gate checks -----------------------------
        for check in self._pre_sizing_checks:
            failure_reason = check.check(request, account, self.config)
            if failure_reason is not None:
                return self._reject(request, check.name, failure_reason)

        # --- Stage 2: resolve stop-loss --------------------------------------
        try:
            stop_loss_price = self._resolve_stop_loss(request)
        except ValueError as exc:
            return self._build_rejection(
                request, RejectionReason.INVALID_STOP_LOSS, f"Invalid stop-loss: {exc}"
            )

        # --- Stage 3: resolve take-profit --------------------------------------
        take_profit_price = self._resolve_take_profit(request, stop_loss_price)

        # --- Stage 4: position sizing --------------------------------------
        try:
            risk_amount = calculate_risk_amount(account.equity, self.config.max_risk_per_trade_pct)
            position_size = calculate_position_size(request.entry_price, stop_loss_price, risk_amount)
        except ValueError as exc:
            return self._build_rejection(
                request, RejectionReason.INVALID_POSITION_SIZE, f"Invalid position size: {exc}"
            )

        # --- Stage 5: exposure check --------------------------------------
        notional_value = calculate_notional_value(position_size, request.entry_price)
        exposure_failure = self._exposure_check.check(notional_value, account, self.config)
        if exposure_failure is not None:
            return self._build_rejection(request, RejectionReason.MAX_EXPOSURE_EXCEEDED, exposure_failure)

        # --- Stage 6: approve --------------------------------------
        risk_reward_ratio = calculate_risk_reward_ratio(
            request.entry_price, stop_loss_price, take_profit_price
        )

        reason = (
            f"Passed all risk checks (kill switch, daily loss, drawdown, open trades, "
            f"exposure). Sized to risk {self.config.max_risk_per_trade_pct:.2%} of equity "
            f"({risk_amount:.2f})."
        )

        return ApprovedTrade(
            symbol=request.symbol,
            side=request.side,
            entry_price=request.entry_price,
            stop_loss_price=stop_loss_price,
            take_profit_price=take_profit_price,
            position_size=position_size,
            risk_amount=risk_amount,
            risk_reward_ratio=risk_reward_ratio,
            strategy_name=request.strategy_name,
            reason=reason,
        )

    def _resolve_stop_loss(self, request: TradeRequest) -> float:
        """Determine the final stop-loss price and validate its side.

        Args:
            request: The proposed trade.

        Returns:
            The resolved stop-loss price.

        Raises:
            ValueError: If an explicit stop-loss is on the wrong side of
                entry for the requested trade side.
        """
        if request.stop_loss_price is not None:
            stop_loss_price = request.stop_loss_price
        else:
            stop_loss_price = calculate_fixed_stop_loss(
                request.entry_price, request.side, self.config.default_stop_loss_pct
            )

        if request.side == OrderSide.BUY and stop_loss_price >= request.entry_price:
            raise ValueError(
                f"stop_loss_price ({stop_loss_price}) must be below entry_price "
                f"({request.entry_price}) for a BUY"
            )
        if request.side == OrderSide.SELL and stop_loss_price <= request.entry_price:
            raise ValueError(
                f"stop_loss_price ({stop_loss_price}) must be above entry_price "
                f"({request.entry_price}) for a SELL"
            )

        return stop_loss_price

    def _resolve_take_profit(self, request: TradeRequest, stop_loss_price: float) -> float:
        """Determine the final take-profit price.

        Args:
            request: The proposed trade.
            stop_loss_price: The already-resolved stop-loss price.

        Returns:
            The resolved take-profit price.
        """
        if request.take_profit_price is not None:
            return request.take_profit_price
        return calculate_take_profit_from_rr(
            request.entry_price, stop_loss_price, request.side, self.config.default_risk_reward_ratio
        )

    @staticmethod
    def _reject(request: TradeRequest, check_name: str, failure_reason: str) -> RejectedTrade:
        """Build a RejectedTrade for a failed pre-sizing gate check."""
        rejection_reason = _CHECK_REJECTION_REASONS.get(check_name, RejectionReason.INVALID_POSITION_SIZE)
        return RiskEngine._build_rejection(request, rejection_reason, failure_reason)

    @staticmethod
    def _build_rejection(request: TradeRequest, rejection_reason: RejectionReason, message: str) -> RejectedTrade:
        """Build a RejectedTrade from a request and a specific reason/message."""
        return RejectedTrade(
            symbol=request.symbol,
            side=request.side,
            rejection_reason=rejection_reason,
            reason=message,
            strategy_name=request.strategy_name,
        )