"""Reusable typed data models for Delta Exchange API responses."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation
from typing import Any


def _to_decimal(value: Any) -> Decimal | None:
    """Convert an API value to Decimal when possible."""
    if value is None or isinstance(value, bool):
        return None
    try:
        return Decimal(str(value))
    except (InvalidOperation, TypeError, ValueError):
        return None


def _to_int(value: Any) -> int | None:
    """Convert an API value to int when possible."""
    if value is None or isinstance(value, bool):
        return None
    try:
        return int(value)
    except (TypeError, ValueError):
        return None


def _to_bool(value: Any) -> bool | None:
    """Convert common API boolean representations safely."""
    if value is None:
        return None
    if isinstance(value, bool):
        return value
    if isinstance(value, str):
        normalized = value.strip().lower()
        if normalized in {"true", "1", "yes", "y"}:
            return True
        if normalized in {"false", "0", "no", "n"}:
            return False
        return None
    if isinstance(value, (int, float)):
        return bool(value)
    return None


def _to_datetime(value: Any) -> datetime | None:
    """Parse seconds, milliseconds, ISO-8601 timestamps, or datetimes."""
    if value is None:
        return None

    if isinstance(value, datetime):
        if value.tzinfo is None:
            return value.replace(tzinfo=timezone.utc)
        return value.astimezone(timezone.utc)

    if isinstance(value, (int, float, Decimal)) and not isinstance(value, bool):
        try:
            timestamp = float(value)
            if abs(timestamp) >= 10_000_000_000:
                timestamp /= 1000
            return datetime.fromtimestamp(timestamp, tz=timezone.utc)
        except (OverflowError, OSError, TypeError, ValueError):
            return None

    if isinstance(value, str):
        normalized = value.strip()
        if not normalized:
            return None
        try:
            parsed = datetime.fromisoformat(
                normalized.replace("Z", "+00:00")
            )
        except ValueError:
            try:
                return _to_datetime(float(normalized))
            except ValueError:
                return None
        if parsed.tzinfo is None:
            return parsed.replace(tzinfo=timezone.utc)
        return parsed.astimezone(timezone.utc)

    return None


def _mapping(value: Any) -> Mapping[str, Any]:
    """Return a mapping value or an empty mapping."""
    return value if isinstance(value, Mapping) else {}


def _sequence(value: Any) -> list[Any]:
    """Return a non-string sequence as a list."""
    if isinstance(value, Sequence) and not isinstance(value, (str, bytes)):
        return list(value)
    return []


def _first(data: Mapping[str, Any], *keys: str) -> Any:
    """Return the first non-None value for the supplied keys."""
    for key in keys:
        value = data.get(key)
        if value is not None:
            return value
    return None


def _symbol(data: Mapping[str, Any], *keys: str) -> str | None:
    """Read a direct symbol or a nested object's symbol."""
    for key in keys:
        value = data.get(key)
        if isinstance(value, str):
            return value
        if isinstance(value, Mapping) and isinstance(value.get("symbol"), str):
            return value["symbol"]
    return None


@dataclass(frozen=True, slots=True)
class Product:
    """Tradeable product or contract on Delta Exchange."""

    id: int | None = None
    symbol: str | None = None
    description: str | None = None
    contract_type: str | None = None
    contract_value: Decimal | None = None
    contract_unit_currency: str | None = None
    underlying_asset_symbol: str | None = None
    quoting_asset_symbol: str | None = None
    settling_asset_symbol: str | None = None
    tick_size: Decimal | None = None
    lot_size: Decimal | None = None
    maker_fee: Decimal | None = None
    taker_fee: Decimal | None = None
    state: str | None = None
    created_at: datetime | None = None
    updated_at: datetime | None = None

    @classmethod
    def from_api(cls, data: Mapping[str, Any]) -> Product:
        """Create a product from an API response mapping."""
        return cls(
            id=_to_int(data.get("id")),
            symbol=data.get("symbol"),
            description=data.get("description"),
            contract_type=data.get("contract_type"),
            contract_value=_to_decimal(data.get("contract_value")),
            contract_unit_currency=data.get("contract_unit_currency"),
            underlying_asset_symbol=_symbol(
                data, "underlying_asset_symbol", "underlying_asset"
            ),
            quoting_asset_symbol=_symbol(
                data, "quoting_asset_symbol", "quoting_asset"
            ),
            settling_asset_symbol=_symbol(
                data, "settling_asset_symbol", "settling_asset"
            ),
            tick_size=_to_decimal(data.get("tick_size")),
            lot_size=_to_decimal(data.get("lot_size")),
            maker_fee=_to_decimal(data.get("maker_fee")),
            taker_fee=_to_decimal(data.get("taker_fee")),
            state=data.get("state"),
            created_at=_to_datetime(data.get("created_at")),
            updated_at=_to_datetime(data.get("updated_at")),
        )


@dataclass(frozen=True, slots=True)
class Ticker:
    """Current market ticker for a product."""

    symbol: str | None = None
    product_id: int | None = None
    close: Decimal | None = None
    mark_price: Decimal | None = None
    spot_price: Decimal | None = None
    bid: Decimal | None = None
    ask: Decimal | None = None
    open: Decimal | None = None
    high: Decimal | None = None
    low: Decimal | None = None
    volume: Decimal | None = None
    turnover: Decimal | None = None
    open_interest: Decimal | None = None
    timestamp: datetime | None = None

    @classmethod
    def from_api(cls, data: Mapping[str, Any]) -> Ticker:
        """Create a ticker from an API response mapping."""
        return cls(
            symbol=data.get("symbol"),
            product_id=_to_int(data.get("product_id")),
            close=_to_decimal(data.get("close")),
            mark_price=_to_decimal(data.get("mark_price")),
            spot_price=_to_decimal(data.get("spot_price")),
            bid=_to_decimal(data.get("bid")),
            ask=_to_decimal(data.get("ask")),
            open=_to_decimal(data.get("open")),
            high=_to_decimal(data.get("high")),
            low=_to_decimal(data.get("low")),
            volume=_to_decimal(data.get("volume")),
            turnover=_to_decimal(data.get("turnover")),
            open_interest=_to_decimal(_first(data, "open_interest", "oi")),
            timestamp=_to_datetime(
                _first(data, "timestamp", "last_updated_at")
            ),
        )


@dataclass(frozen=True, slots=True)
class Candle:
    """OHLCV candlestick data."""

    time: datetime | None = None
    open: Decimal | None = None
    high: Decimal | None = None
    low: Decimal | None = None
    close: Decimal | None = None
    volume: Decimal | None = None
    turnover: Decimal | None = None

    @classmethod
    def from_api(
        cls,
        data: Mapping[str, Any] | Sequence[Any],
    ) -> Candle:
        """Create a candle from a mapping or positional API response."""
        if isinstance(data, Mapping):
            return cls(
                time=_to_datetime(_first(data, "time", "timestamp")),
                open=_to_decimal(data.get("open")),
                high=_to_decimal(data.get("high")),
                low=_to_decimal(data.get("low")),
                close=_to_decimal(data.get("close")),
                volume=_to_decimal(data.get("volume")),
                turnover=_to_decimal(data.get("turnover")),
            )

        values = _sequence(data)
        return cls(
            time=_to_datetime(values[0]) if len(values) > 0 else None,
            open=_to_decimal(values[1]) if len(values) > 1 else None,
            high=_to_decimal(values[2]) if len(values) > 2 else None,
            low=_to_decimal(values[3]) if len(values) > 3 else None,
            close=_to_decimal(values[4]) if len(values) > 4 else None,
            volume=_to_decimal(values[5]) if len(values) > 5 else None,
            turnover=_to_decimal(values[6]) if len(values) > 6 else None,
        )


@dataclass(frozen=True, slots=True)
class WalletBalance:
    """Wallet balance for a single asset."""

    asset_id: int | None = None
    asset_symbol: str | None = None
    balance: Decimal | None = None
    available_balance: Decimal | None = None
    reserved_balance: Decimal | None = None
    unrealized_pnl: Decimal | None = None
    wallet_balance: Decimal | None = None
    timestamp: datetime | None = None

    @classmethod
    def from_api(cls, data: Mapping[str, Any]) -> WalletBalance:
        """Create a wallet balance from an API response mapping."""
        return cls(
            asset_id=_to_int(data.get("asset_id")),
            asset_symbol=data.get("asset_symbol"),
            balance=_to_decimal(data.get("balance")),
            available_balance=_to_decimal(data.get("available_balance")),
            reserved_balance=_to_decimal(data.get("reserved_balance")),
            unrealized_pnl=_to_decimal(data.get("unrealized_pnl")),
            wallet_balance=_to_decimal(data.get("wallet_balance")),
            timestamp=_to_datetime(_first(data, "timestamp", "updated_at")),
        )


@dataclass(frozen=True, slots=True)
class Position:
    """Open or closed position for a product."""

    product_id: int | None = None
    product_symbol: str | None = None
    size: Decimal | None = None
    entry_price: Decimal | None = None
    mark_price: Decimal | None = None
    liquidation_price: Decimal | None = None
    bankruptcy_price: Decimal | None = None
    margin: Decimal | None = None
    initial_margin: Decimal | None = None
    maintenance_margin: Decimal | None = None
    unrealized_pnl: Decimal | None = None
    realized_pnl: Decimal | None = None
    timestamp: datetime | None = None

    @classmethod
    def from_api(cls, data: Mapping[str, Any]) -> Position:
        """Create a position from an API response mapping."""
        product = _mapping(data.get("product"))
        return cls(
            product_id=_to_int(
                _first(data, "product_id") or product.get("id")
            ),
            product_symbol=(
                _first(data, "product_symbol") or product.get("symbol")
            ),
            size=_to_decimal(data.get("size")),
            entry_price=_to_decimal(data.get("entry_price")),
            mark_price=_to_decimal(data.get("mark_price")),
            liquidation_price=_to_decimal(data.get("liquidation_price")),
            bankruptcy_price=_to_decimal(data.get("bankruptcy_price")),
            margin=_to_decimal(data.get("margin")),
            initial_margin=_to_decimal(data.get("initial_margin")),
            maintenance_margin=_to_decimal(data.get("maintenance_margin")),
            unrealized_pnl=_to_decimal(data.get("unrealized_pnl")),
            realized_pnl=_to_decimal(data.get("realized_pnl")),
            timestamp=_to_datetime(_first(data, "timestamp", "updated_at")),
        )


@dataclass(frozen=True, slots=True)
class Order:
    """Order submitted to Delta Exchange."""

    id: int | str | None = None
    client_order_id: str | None = None
    product_id: int | None = None
    product_symbol: str | None = None
    side: str | None = None
    order_type: str | None = None
    stop_order_type: str | None = None
    time_in_force: str | None = None
    size: Decimal | None = None
    unfilled_size: Decimal | None = None
    filled_size: Decimal | None = None
    limit_price: Decimal | None = None
    stop_price: Decimal | None = None
    average_fill_price: Decimal | None = None
    reduce_only: bool | None = None
    post_only: bool | None = None
    state: str | None = None
    commission: Decimal | None = None
    created_at: datetime | None = None
    updated_at: datetime | None = None
    placed_at: datetime | None = None
    closed_at: datetime | None = None

    @classmethod
    def from_api(cls, data: Mapping[str, Any]) -> Order:
        """Create an order from an API response mapping."""
        product = _mapping(data.get("product"))
        return cls(
            id=data.get("id"),
            client_order_id=data.get("client_order_id"),
            product_id=_to_int(
                _first(data, "product_id") or product.get("id")
            ),
            product_symbol=(
                _first(data, "product_symbol") or product.get("symbol")
            ),
            side=data.get("side"),
            order_type=_first(data, "order_type", "type"),
            stop_order_type=data.get("stop_order_type"),
            time_in_force=data.get("time_in_force"),
            size=_to_decimal(data.get("size")),
            unfilled_size=_to_decimal(data.get("unfilled_size")),
            filled_size=_to_decimal(data.get("filled_size")),
            limit_price=_to_decimal(_first(data, "limit_price", "price")),
            stop_price=_to_decimal(data.get("stop_price")),
            average_fill_price=_to_decimal(
                data.get("average_fill_price")
            ),
            reduce_only=_to_bool(data.get("reduce_only")),
            post_only=_to_bool(data.get("post_only")),
            state=data.get("state"),
            commission=_to_decimal(data.get("commission")),
            created_at=_to_datetime(data.get("created_at")),
            updated_at=_to_datetime(data.get("updated_at")),
            placed_at=_to_datetime(data.get("placed_at")),
            closed_at=_to_datetime(data.get("closed_at")),
        )


@dataclass(frozen=True, slots=True)
class Trade:
    """Executed trade or order fill."""

    id: int | str | None = None
    order_id: int | str | None = None
    product_id: int | None = None
    product_symbol: str | None = None
    side: str | None = None
    size: Decimal | None = None
    price: Decimal | None = None
    fee: Decimal | None = None
    fee_asset_symbol: str | None = None
    role: str | None = None
    created_at: datetime | None = None
    executed_at: datetime | None = None

    @classmethod
    def from_api(cls, data: Mapping[str, Any]) -> Trade:
        """Create a trade from an API response mapping."""
        product = _mapping(data.get("product"))
        return cls(
            id=data.get("id"),
            order_id=data.get("order_id"),
            product_id=_to_int(
                _first(data, "product_id") or product.get("id")
            ),
            product_symbol=(
                _first(data, "product_symbol") or product.get("symbol")
            ),
            side=data.get("side"),
            size=_to_decimal(data.get("size")),
            price=_to_decimal(data.get("price")),
            fee=_to_decimal(data.get("fee")),
            fee_asset_symbol=_first(
                data,
                "fee_asset_symbol",
                "commission_asset_symbol",
            ),
            role=data.get("role"),
            created_at=_to_datetime(data.get("created_at")),
            executed_at=_to_datetime(
                _first(data, "executed_at", "timestamp")
            ),
        )


@dataclass(frozen=True, slots=True)
class OrderBookLevel:
    """One bid or ask level in an order book."""

    price: Decimal | None = None
    size: Decimal | None = None
    order_count: int | None = None

    @classmethod
    def from_api(
        cls,
        data: Mapping[str, Any] | Sequence[Any],
    ) -> OrderBookLevel:
        """Create an order book level from an API response value."""
        if isinstance(data, Mapping):
            return cls(
                price=_to_decimal(data.get("price")),
                size=_to_decimal(data.get("size")),
                order_count=_to_int(_first(data, "order_count", "orders")),
            )

        values = _sequence(data)
        return cls(
            price=_to_decimal(values[0]) if len(values) > 0 else None,
            size=_to_decimal(values[1]) if len(values) > 1 else None,
            order_count=_to_int(values[2]) if len(values) > 2 else None,
        )


@dataclass(frozen=True, slots=True)
class OrderBook:
    """Order book snapshot containing bid and ask levels."""

    symbol: str | None = None
    product_id: int | None = None
    bids: tuple[OrderBookLevel, ...] = ()
    asks: tuple[OrderBookLevel, ...] = ()
    timestamp: datetime | None = None
    sequence: int | None = None

    @classmethod
    def from_api(cls, data: Mapping[str, Any]) -> OrderBook:
        """Create an order book from an API response mapping."""
        bid_values = _first(data, "bids", "buy") or []
        ask_values = _first(data, "asks", "sell") or []

        bids = tuple(
            OrderBookLevel.from_api(item)
            for item in _valid_levels(bid_values)
        )
        asks = tuple(
            OrderBookLevel.from_api(item)
            for item in _valid_levels(ask_values)
        )

        return cls(
            symbol=data.get("symbol"),
            product_id=_to_int(data.get("product_id")),
            bids=bids,
            asks=asks,
            timestamp=_to_datetime(
                _first(data, "timestamp", "last_updated_at")
            ),
            sequence=_to_int(data.get("sequence")),
        )


def _valid_levels(
    value: Any,
) -> list[Mapping[str, Any] | Sequence[Any]]:
    """Filter a collection to supported order book level values."""
    levels: list[Mapping[str, Any] | Sequence[Any]] = []

    for item in _sequence(value):
        if isinstance(item, Mapping):
            levels.append(item)
        elif isinstance(item, Sequence) and not isinstance(item, (str, bytes)):
            levels.append(item)

    return levels


__all__ = [
    "Candle",
    "Order",
    "OrderBook",
    "OrderBookLevel",
    "Position",
    "Product",
    "Ticker",
    "Trade",
    "WalletBalance",
]
