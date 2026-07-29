"""Order construction.

Pure functions that translate a risk-approved trade into concrete
OrderRequest objects. Contains no I/O and no exchange access — it only
builds requests; execution/executor.py is what actually submits them.
"""

from typing import Optional

from execution.models import OrderRequest, OrderType
from risk.enums import OrderSide
from risk.models import ApprovedTrade


def opposite_side(side: OrderSide) -> OrderSide:
    """Return the opposite trade side.

    Used to derive the closing side for stop-loss/take-profit orders: a
    long (BUY) position is closed with a SELL order and vice versa.

    Args:
        side: The original side.

    Returns:
        The opposite OrderSide.

    Raises:
        TypeError: If side is not an OrderSide.
    """
    if not isinstance(side, OrderSide):
        raise TypeError(f"side must be an OrderSide, got {type(side)!r}")
    return OrderSide.SELL if side == OrderSide.BUY else OrderSide.BUY


def build_entry_order(
    trade: ApprovedTrade, order_type: OrderType = OrderType.MARKET, limit_price: Optional[float] = None
) -> OrderRequest:
    """Build the entry OrderRequest for a risk-approved trade.

    Args:
        trade: The ApprovedTrade to enter.
        order_type: MARKET (default) or LIMIT. Other order types are not
            valid entry order types.
        limit_price: Required if order_type is LIMIT; ignored otherwise.

    Returns:
        The entry OrderRequest.

    Raises:
        TypeError: If trade is not an ApprovedTrade, or order_type is not
            an OrderType.
        ValueError: If order_type is not MARKET or LIMIT, or LIMIT is
            requested without a limit_price.
    """
    if not isinstance(trade, ApprovedTrade):
        raise TypeError(f"trade must be an ApprovedTrade, got {type(trade)!r}")
    if not isinstance(order_type, OrderType):
        raise TypeError(f"order_type must be an OrderType, got {type(order_type)!r}")
    if order_type not in (OrderType.MARKET, OrderType.LIMIT):
        raise ValueError(f"order_type for an entry order must be MARKET or LIMIT, got {order_type}")
    if order_type == OrderType.LIMIT and limit_price is None:
        raise ValueError("limit_price is required when order_type is LIMIT")

    return OrderRequest(
        symbol=trade.symbol,
        side=trade.side,
        order_type=order_type,
        quantity=trade.position_size,
        price=limit_price if order_type == OrderType.LIMIT else None,
        reduce_only=False,
        client_order_id=f"entry-{trade.symbol.replace('/', '')}-{int(trade.timestamp.timestamp() * 1000)}",
    )


def build_stop_loss_order(trade: ApprovedTrade) -> OrderRequest:
    """Build the stop-loss OrderRequest for a risk-approved trade.

    The resulting order closes the position (opposite side, reduce_only)
    if price reaches trade.stop_loss_price.

    Args:
        trade: The ApprovedTrade to protect.

    Returns:
        The stop-loss OrderRequest.

    Raises:
        TypeError: If trade is not an ApprovedTrade.
    """
    if not isinstance(trade, ApprovedTrade):
        raise TypeError(f"trade must be an ApprovedTrade, got {type(trade)!r}")

    return OrderRequest(
        symbol=trade.symbol,
        side=opposite_side(trade.side),
        order_type=OrderType.STOP_MARKET,
        quantity=trade.position_size,
        stop_price=trade.stop_loss_price,
        reduce_only=True,
        client_order_id=f"sl-{trade.symbol.replace('/', '')}-{int(trade.timestamp.timestamp() * 1000)}",
    )


def build_take_profit_order(trade: ApprovedTrade) -> OrderRequest:
    """Build the take-profit OrderRequest for a risk-approved trade.

    The resulting order closes the position (opposite side, reduce_only)
    if price reaches trade.take_profit_price.

    Args:
        trade: The ApprovedTrade to take profit on.

    Returns:
        The take-profit OrderRequest.

    Raises:
        TypeError: If trade is not an ApprovedTrade.
    """
    if not isinstance(trade, ApprovedTrade):
        raise TypeError(f"trade must be an ApprovedTrade, got {type(trade)!r}")

    return OrderRequest(
        symbol=trade.symbol,
        side=opposite_side(trade.side),
        order_type=OrderType.TAKE_PROFIT_MARKET,
        quantity=trade.position_size,
        stop_price=trade.take_profit_price,
        reduce_only=True,
        client_order_id=f"tp-{trade.symbol.replace('/', '')}-{int(trade.timestamp.timestamp() * 1000)}",
    )