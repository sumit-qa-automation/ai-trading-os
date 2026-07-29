"""Position tracking.

Position is intentionally mutable (like execution.models.Order) — it
represents live state (open -> closed) that legitimately changes over its
lifetime. PositionManager is the in-memory bookkeeper, following the same
pattern as execution.order_manager.OrderManager: no I/O, no exchange
access, pure bookkeeping.
"""

from dataclasses import dataclass, field
from datetime import datetime, timezone
from enum import Enum
from typing import Dict, List, Optional

from risk.enums import OrderSide
from risk.models import ApprovedTrade


class PositionStatus(Enum):
    """Lifecycle state of a position."""

    OPEN = "OPEN"
    CLOSED = "CLOSED"

    def __str__(self) -> str:
        return self.value


@dataclass
class Position:
    """A single tracked position, open or closed.

    Attributes:
        position_id: Locally-assigned unique identifier.
        symbol: Trading pair/instrument.
        side: BUY (long) or SELL (short).
        entry_price: Price the position was opened at.
        quantity: Position size in base-asset units.
        stop_loss_price: Stop-loss price attached to this position, if any.
        take_profit_price: Take-profit price attached to this position, if any.
        strategy_name: Strategy/AI that originated the trade.
        status: OPEN or CLOSED.
        opened_at: UTC timestamp the position was opened.
        exit_price: Price the position was closed at, if closed.
        closed_at: UTC timestamp the position was closed, if closed.
        realized_pnl: Realized profit/loss, set only once closed.
    """

    position_id: str
    symbol: str
    side: OrderSide
    entry_price: float
    quantity: float
    stop_loss_price: Optional[float]
    take_profit_price: Optional[float]
    strategy_name: str
    status: PositionStatus = PositionStatus.OPEN
    opened_at: datetime = field(default_factory=lambda: datetime.now(timezone.utc))
    exit_price: Optional[float] = None
    closed_at: Optional[datetime] = None
    realized_pnl: Optional[float] = None

    def __post_init__(self) -> None:
        if not isinstance(self.position_id, str) or not self.position_id.strip():
            raise ValueError("position_id must be a non-empty string")
        if not isinstance(self.symbol, str) or not self.symbol.strip():
            raise ValueError("symbol must be a non-empty string")
        if not isinstance(self.side, OrderSide):
            raise TypeError(f"side must be an OrderSide, got {type(self.side)!r}")
        if not isinstance(self.entry_price, (int, float)) or self.entry_price <= 0:
            raise ValueError("entry_price must be a positive number")
        if not isinstance(self.quantity, (int, float)) or self.quantity <= 0:
            raise ValueError("quantity must be a positive number")
        if not isinstance(self.strategy_name, str) or not self.strategy_name.strip():
            raise ValueError("strategy_name must be a non-empty string")
        if not isinstance(self.status, PositionStatus):
            raise TypeError(f"status must be a PositionStatus, got {type(self.status)!r}")

    @property
    def notional_value(self) -> float:
        """Notional (currency) value of this position at its entry price."""
        return self.entry_price * self.quantity

    def current_notional_value(self, current_price: float) -> float:
        """Notional (currency) value of this position at a given price.

        Args:
            current_price: Price to value the position at. Must be positive.

        Returns:
            current_price * quantity.

        Raises:
            ValueError: If current_price is non-positive.
        """
        if current_price <= 0:
            raise ValueError("current_price must be positive")
        return current_price * self.quantity


def _next_position_id(counter: int) -> str:
    """Build a locally-unique position id from a monotonically increasing counter."""
    return f"POS-{counter}"


class PositionManager:
    """Tracks the local state of every position, open and closed."""

    def __init__(self) -> None:
        self._positions: Dict[str, Position] = {}
        self._counter = 0

    def open_position(self, trade: ApprovedTrade) -> Position:
        """Open a new position from a risk-approved trade.

        Args:
            trade: The ApprovedTrade to open a position for.

        Returns:
            The newly opened Position.

        Raises:
            TypeError: If trade is not an ApprovedTrade.
        """
        if not isinstance(trade, ApprovedTrade):
            raise TypeError(f"trade must be an ApprovedTrade, got {type(trade)!r}")

        self._counter += 1
        position = Position(
            position_id=_next_position_id(self._counter),
            symbol=trade.symbol,
            side=trade.side,
            entry_price=trade.entry_price,
            quantity=trade.position_size,
            stop_loss_price=trade.stop_loss_price,
            take_profit_price=trade.take_profit_price,
            strategy_name=trade.strategy_name,
        )
        self._positions[position.position_id] = position
        return position

    def close_position(self, position_id: str, exit_price: float) -> Position:
        """Close an open position.

        Args:
            position_id: The position to close.
            exit_price: Price the position was closed at. Must be positive.

        Returns:
            The now-closed Position, with realized_pnl set.

        Raises:
            KeyError: If no position with this id is tracked.
            ValueError: If the position is already closed, or exit_price
                is non-positive.
        """
        position = self.get_position(position_id)
        if position.status == PositionStatus.CLOSED:
            raise ValueError(f"position '{position_id}' is already closed")
        if not isinstance(exit_price, (int, float)) or exit_price <= 0:
            raise ValueError("exit_price must be a positive number")

        # Local import: pnl.py imports Position from this module, so a
        # top-level import here would be circular. This is the only place
        # PositionManager needs pnl.py, so the cost is negligible.
        from portfolio.pnl import calculate_realized_pnl

        position.exit_price = exit_price
        position.closed_at = datetime.now(timezone.utc)
        position.realized_pnl = calculate_realized_pnl(position, exit_price)
        position.status = PositionStatus.CLOSED
        return position

    def get_position(self, position_id: str) -> Position:
        """Retrieve a tracked position by id.

        Args:
            position_id: The position to retrieve.

        Returns:
            The tracked Position.

        Raises:
            KeyError: If no position with this id is tracked.
        """
        if position_id not in self._positions:
            raise KeyError(f"position_id '{position_id}' is not tracked")
        return self._positions[position_id]

    def get_open_positions(self, symbol: Optional[str] = None) -> List[Position]:
        """List all currently open positions.

        Args:
            symbol: If provided, restrict results to this symbol.

        Returns:
            A list of open Position objects.
        """
        positions = [p for p in self._positions.values() if p.status == PositionStatus.OPEN]
        if symbol is not None:
            positions = [p for p in positions if p.symbol == symbol]
        return positions

    def get_closed_positions(self, symbol: Optional[str] = None) -> List[Position]:
        """List all closed positions.

        Args:
            symbol: If provided, restrict results to this symbol.

        Returns:
            A list of closed Position objects.
        """
        positions = [p for p in self._positions.values() if p.status == PositionStatus.CLOSED]
        if symbol is not None:
            positions = [p for p in positions if p.symbol == symbol]
        return positions

    def get_all_positions(self) -> List[Position]:
        """List every tracked position, regardless of status.

        Returns:
            A list of all tracked Position objects.
        """
        return list(self._positions.values())