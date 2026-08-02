"""Immutable input and result models for the backtesting layer."""

from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import List

from risk.enums import RejectionReason


@dataclass(frozen=True)
class Candle:
    """One completed OHLCV bar used by the simulator."""

    timestamp: datetime
    symbol: str
    open: float
    high: float
    low: float
    close: float
    volume: float = 0.0

    def __post_init__(self) -> None:
        if not isinstance(self.timestamp, datetime):
            raise TypeError("timestamp must be a datetime")
        if not isinstance(self.symbol, str) or not self.symbol.strip():
            raise ValueError("symbol must be a non-empty string")
        for name in ("open", "high", "low", "close"):
            value = getattr(self, name)
            if not isinstance(value, (int, float)) or value <= 0:
                raise ValueError(f"{name} must be a positive number")
        if self.high < max(self.open, self.close) or self.low > min(self.open, self.close):
            raise ValueError("high/low must contain open and close")
        if self.low > self.high:
            raise ValueError("low cannot exceed high")
        if not isinstance(self.volume, (int, float)) or self.volume < 0:
            raise ValueError("volume must be non-negative")


@dataclass(frozen=True)
class BacktestConfig:
    """Simulation assumptions kept separate from live execution configuration."""

    starting_equity: float = 10_000.0
    slippage_bps: float = 0.0
    commission_bps: float = 0.0
    close_open_positions_at_end: bool = True

    def __post_init__(self) -> None:
        if not isinstance(self.starting_equity, (int, float)) or self.starting_equity <= 0:
            raise ValueError("starting_equity must be a positive number")
        for name in ("slippage_bps", "commission_bps"):
            value = getattr(self, name)
            if not isinstance(value, (int, float)) or value < 0:
                raise ValueError(f"{name} must be a non-negative number")


@dataclass(frozen=True)
class TradeRecord:
    """Auditable result for one closed position in a backtest."""

    position_id: str
    symbol: str
    entry_price: float
    exit_price: float
    quantity: float
    realized_pnl: float
    exit_reason: str
    opened_at: datetime
    closed_at: datetime


@dataclass(frozen=True)
class BacktestResult:
    """Aggregate outcome plus all risk and trade decisions."""

    starting_equity: float
    ending_equity: float
    total_return_pct: float
    trade_records: List[TradeRecord]
    rejected_trades: int
    rejections_by_reason: dict[RejectionReason, int]
    equity_curve: List[tuple[datetime, float]]
    started_at: datetime = field(default_factory=lambda: datetime.now(timezone.utc))
    finished_at: datetime = field(default_factory=lambda: datetime.now(timezone.utc))
