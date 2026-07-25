"""Data models for the Risk Management layer."""

from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Optional

from risk.enums import OrderSide, RejectionReason


@dataclass(frozen=True)
class RiskConfig:
    """Deterministic risk limits the Risk Engine enforces.

    All percentages are fractions (0.01 == 1%), not whole numbers.

    Attributes:
        max_risk_per_trade_pct: Max fraction of equity that may be put at
            risk (entry-to-stop distance x size) on a single trade.
        max_daily_loss_pct: Max fraction of the day's starting equity that
            may be lost before new trades are blocked for the day.
        max_drawdown_pct: Max fraction drawdown from peak equity before
            new trades are blocked.
        max_open_trades: Max number of concurrently open trades.
        max_exposure_pct: Max fraction of equity that may be committed
            across all open trades combined, including the proposed one.
        default_stop_loss_pct: Fallback stop-loss distance (as a fraction
            of entry price) used only when a TradeRequest doesn't supply
            its own stop_loss_price.
        default_risk_reward_ratio: Fallback reward:risk ratio used only
            when a TradeRequest doesn't supply its own take_profit_price.
    """

    max_risk_per_trade_pct: float = 0.01
    max_daily_loss_pct: float = 0.03
    max_drawdown_pct: float = 0.15
    max_open_trades: int = 5
    max_exposure_pct: float = 0.5
    default_stop_loss_pct: float = 0.02
    default_risk_reward_ratio: float = 2.0

    def __post_init__(self) -> None:
        for name in (
            "max_risk_per_trade_pct",
            "max_daily_loss_pct",
            "max_drawdown_pct",
            "max_exposure_pct",
            "default_stop_loss_pct",
        ):
            value = getattr(self, name)
            if not isinstance(value, (int, float)) or not (0.0 < float(value) <= 1.0):
                raise ValueError(f"{name} must be within (0.0, 1.0], got {value}")

        if not isinstance(self.max_open_trades, int) or isinstance(self.max_open_trades, bool):
            raise TypeError("max_open_trades must be an int")
        if self.max_open_trades < 1:
            raise ValueError("max_open_trades must be a positive integer")

        if not isinstance(self.default_risk_reward_ratio, (int, float)):
            raise TypeError("default_risk_reward_ratio must be numeric")
        if self.default_risk_reward_ratio <= 0:
            raise ValueError("default_risk_reward_ratio must be positive")


@dataclass(frozen=True)
class AccountState:
    """Read-only snapshot of account/portfolio state for one decision cycle.

    This is supplied BY the Portfolio Engine TO the Risk Engine. The Risk
    Engine never mutates it and never fetches it itself.

    Attributes:
        equity: Current total account equity.
        peak_equity: Highest equity value ever observed (for drawdown calc).
        daily_starting_equity: Equity value at the start of the current
            trading day (for daily loss calc).
        daily_realized_pnl: Realized P&L so far today. Negative == a loss.
        open_trade_count: Number of currently open trades.
        current_exposure: Total notional value currently committed across
            all open trades, in the same currency as equity.
        kill_switch_active: Whether the kill switch is currently engaged.
        timestamp: UTC timestamp this snapshot was taken.
    """

    equity: float
    peak_equity: float
    daily_starting_equity: float
    daily_realized_pnl: float
    open_trade_count: int
    current_exposure: float
    kill_switch_active: bool
    timestamp: datetime = field(default_factory=lambda: datetime.now(timezone.utc))

    def __post_init__(self) -> None:
        for name in ("equity", "peak_equity", "daily_starting_equity", "current_exposure"):
            value = getattr(self, name)
            if not isinstance(value, (int, float)):
                raise TypeError(f"{name} must be numeric")
            if value < 0:
                raise ValueError(f"{name} must be non-negative, got {value}")

        if not isinstance(self.daily_realized_pnl, (int, float)):
            raise TypeError("daily_realized_pnl must be numeric")

        if not isinstance(self.open_trade_count, int) or isinstance(self.open_trade_count, bool):
            raise TypeError("open_trade_count must be an int")
        if self.open_trade_count < 0:
            raise ValueError("open_trade_count must be non-negative")

        if not isinstance(self.kill_switch_active, bool):
            raise TypeError("kill_switch_active must be a bool")

        if not isinstance(self.timestamp, datetime):
            raise TypeError("timestamp must be a datetime instance")


@dataclass(frozen=True)
class TradeRequest:
    """A proposed trade awaiting risk approval.

    This is the input the AI Decision Layer (or a Strategy directly, in a
    non-AI pipeline) hands to the Risk Engine. It carries no authority of
    its own — it is only a request.

    Attributes:
        symbol: Trading pair/instrument, e.g. "BTC/USDT".
        side: BUY or SELL.
        entry_price: Proposed entry price.
        strategy_name: Name of the strategy (or AI) that produced this
            request, for traceability.
        stop_loss_price: Optional explicit stop-loss price. If omitted,
            the Risk Engine derives one from RiskConfig.default_stop_loss_pct.
        take_profit_price: Optional explicit take-profit price. If
            omitted, the Risk Engine derives one from
            RiskConfig.default_risk_reward_ratio.
        confidence: Optional upstream confidence (e.g. from a
            StrategyDecision or AI advisor), in [0.0, 1.0]. Informational
            only — the Risk Engine's checks are deterministic and do not
            change behavior based on this value.
        timestamp: UTC timestamp this request was created.
    """

    symbol: str
    side: OrderSide
    entry_price: float
    strategy_name: str
    stop_loss_price: Optional[float] = None
    take_profit_price: Optional[float] = None
    confidence: Optional[float] = None
    timestamp: datetime = field(default_factory=lambda: datetime.now(timezone.utc))

    def __post_init__(self) -> None:
        if not isinstance(self.symbol, str) or not self.symbol.strip():
            raise ValueError("symbol must be a non-empty string")
        if not isinstance(self.side, OrderSide):
            raise TypeError(f"side must be an OrderSide, got {type(self.side)!r}")
        if not isinstance(self.entry_price, (int, float)) or self.entry_price <= 0:
            raise ValueError("entry_price must be a positive number")
        if not isinstance(self.strategy_name, str) or not self.strategy_name.strip():
            raise ValueError("strategy_name must be a non-empty string")

        if self.stop_loss_price is not None:
            if not isinstance(self.stop_loss_price, (int, float)) or self.stop_loss_price <= 0:
                raise ValueError("stop_loss_price must be a positive number when provided")

        if self.take_profit_price is not None:
            if not isinstance(self.take_profit_price, (int, float)) or self.take_profit_price <= 0:
                raise ValueError("take_profit_price must be a positive number when provided")

        if self.confidence is not None:
            if not isinstance(self.confidence, (int, float)) or not (0.0 <= self.confidence <= 1.0):
                raise ValueError("confidence must be within [0.0, 1.0] when provided")

        if not isinstance(self.timestamp, datetime):
            raise TypeError("timestamp must be a datetime instance")


@dataclass(frozen=True)
class ApprovedTrade:
    """A trade the Risk Engine has cleared for execution.

    This is the only object type the Execution Engine is allowed to act
    on. It carries the fully computed, final numbers — the Execution
    Engine must not recompute sizing, stops, or targets itself.

    Attributes:
        symbol: Trading pair/instrument.
        side: BUY or SELL.
        entry_price: Approved entry price.
        stop_loss_price: Final stop-loss price (explicit or derived).
        take_profit_price: Final take-profit price (explicit or derived).
        position_size: Approved position size, in base-asset units.
        risk_amount: Dollar (or quote-currency) amount at risk on this
            trade, i.e. position_size * |entry_price - stop_loss_price|.
        risk_reward_ratio: Reward-to-risk ratio of this trade as approved.
        strategy_name: Strategy/AI that originated the request.
        reason: Human-readable summary of why this was approved.
        timestamp: UTC timestamp of approval.
    """

    symbol: str
    side: OrderSide
    entry_price: float
    stop_loss_price: float
    take_profit_price: float
    position_size: float
    risk_amount: float
    risk_reward_ratio: float
    strategy_name: str
    reason: str
    timestamp: datetime = field(default_factory=lambda: datetime.now(timezone.utc))

    def __post_init__(self) -> None:
        if not isinstance(self.symbol, str) or not self.symbol.strip():
            raise ValueError("symbol must be a non-empty string")
        if not isinstance(self.side, OrderSide):
            raise TypeError(f"side must be an OrderSide, got {type(self.side)!r}")
        for name in ("entry_price", "stop_loss_price", "take_profit_price", "position_size", "risk_amount"):
            value = getattr(self, name)
            if not isinstance(value, (int, float)) or value <= 0:
                raise ValueError(f"{name} must be a positive number, got {value}")
        if not isinstance(self.risk_reward_ratio, (int, float)) or self.risk_reward_ratio <= 0:
            raise ValueError("risk_reward_ratio must be positive")
        if not isinstance(self.strategy_name, str) or not self.strategy_name.strip():
            raise ValueError("strategy_name must be a non-empty string")
        if not isinstance(self.reason, str) or not self.reason.strip():
            raise ValueError("reason must be a non-empty string")
        if not isinstance(self.timestamp, datetime):
            raise TypeError("timestamp must be a datetime instance")


@dataclass(frozen=True)
class RejectedTrade:
    """A trade the Risk Engine has blocked.

    Attributes:
        symbol: Trading pair/instrument.
        side: BUY or SELL.
        rejection_reason: Machine-readable rejection code.
        reason: Human-readable explanation.
        strategy_name: Strategy/AI that originated the request.
        timestamp: UTC timestamp of rejection.
    """

    symbol: str
    side: OrderSide
    rejection_reason: RejectionReason
    reason: str
    strategy_name: str
    timestamp: datetime = field(default_factory=lambda: datetime.now(timezone.utc))

    def __post_init__(self) -> None:
        if not isinstance(self.symbol, str) or not self.symbol.strip():
            raise ValueError("symbol must be a non-empty string")
        if not isinstance(self.side, OrderSide):
            raise TypeError(f"side must be an OrderSide, got {type(self.side)!r}")
        if not isinstance(self.rejection_reason, RejectionReason):
            raise TypeError("rejection_reason must be a RejectionReason")
        if not isinstance(self.reason, str) or not self.reason.strip():
            raise ValueError("reason must be a non-empty string")
        if not isinstance(self.strategy_name, str) or not self.strategy_name.strip():
            raise ValueError("strategy_name must be a non-empty string")
        if not isinstance(self.timestamp, datetime):
            raise TypeError("timestamp must be a datetime instance")