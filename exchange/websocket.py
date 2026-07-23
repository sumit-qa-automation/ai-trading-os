"""Async WebSocket streaming service for Delta Exchange."""

from __future__ import annotations

import asyncio
import inspect
import json
from collections.abc import Awaitable, Callable, Mapping, Sequence
from typing import Any, Protocol, TypeAlias

from exchange.exceptions import ConnectionError as ExchangeConnectionError
from exchange.exceptions import ValidationError


class WebSocketConnection(Protocol):
    """Protocol implemented by an asynchronous WebSocket connection."""

    async def send(self, data: str) -> None:
        """Send a text message to the remote endpoint."""
        ...

    async def recv(self) -> str | bytes:
        """Receive the next text or binary message."""
        ...

    async def close(self) -> None:
        """Close the connection."""
        ...


MessageCallback: TypeAlias = Callable[
    [Mapping[str, Any]],
    Awaitable[None] | None,
]
ConnectionFactory: TypeAlias = Callable[
    [str],
    Awaitable[WebSocketConnection],
]


class WebSocketService:
    """Manage resilient subscriptions to Delta Exchange WebSocket streams."""

    TICKER_CHANNEL = "v2/ticker"
    TRADES_CHANNEL = "v2/trades"
    ORDERBOOK_CHANNEL = "v2/l2_orderbook"
    ORDERS_CHANNEL = "orders"
    POSITIONS_CHANNEL = "positions"

    def __init__(
        self,
        endpoint: str,
        *,
        connection_factory: ConnectionFactory | None = None,
        reconnect_initial_delay: float = 1.0,
        reconnect_max_delay: float = 30.0,
        ping_interval: float = 20.0,
    ) -> None:
        """Initialize the WebSocket service.

        Args:
            endpoint: WebSocket endpoint URL.
            connection_factory: Optional injectable async connection factory.
                When omitted, the service loads the ``websockets`` package at
                connection time.
            reconnect_initial_delay: Initial automatic reconnect delay in
                seconds.
            reconnect_max_delay: Maximum automatic reconnect delay in seconds.
            ping_interval: Client heartbeat interval in seconds.

        Raises:
            ValidationError: If service configuration is invalid.
        """
        if not isinstance(endpoint, str) or not endpoint.strip():
            raise ValidationError("endpoint must be a non-empty string.")

        if reconnect_initial_delay <= 0:
            raise ValidationError("reconnect_initial_delay must be positive.")

        if reconnect_max_delay < reconnect_initial_delay:
            raise ValidationError(
                "reconnect_max_delay must be at least reconnect_initial_delay."
            )

        if ping_interval <= 0:
            raise ValidationError("ping_interval must be positive.")

        self._endpoint = endpoint.strip()
        self._connection_factory = (
            connection_factory or self._default_connection_factory
        )
        self._reconnect_initial_delay = reconnect_initial_delay
        self._reconnect_max_delay = reconnect_max_delay
        self._ping_interval = ping_interval

        self._connection: WebSocketConnection | None = None
        self._receive_task: asyncio.Task[None] | None = None
        self._heartbeat_task: asyncio.Task[None] | None = None
        self._stop_event = asyncio.Event()
        self._state_lock = asyncio.Lock()
        self._subscriptions: dict[str, tuple[str, ...] | None] = {}
        self._callbacks: dict[str, set[MessageCallback]] = {}

    @staticmethod
    async def _default_connection_factory(
        endpoint: str,
    ) -> WebSocketConnection:
        """Open a connection using the optional websockets package.

        Args:
            endpoint: WebSocket endpoint URL.

        Returns:
            An open asynchronous WebSocket connection.

        Raises:
            ExchangeConnectionError: If the dependency is unavailable.
        """
        try:
            import websockets  # type: ignore[import-not-found]
        except ImportError as exc:
            raise ExchangeConnectionError(
                "The 'websockets' package is required for WebSocketService."
            ) from exc

        connection = await websockets.connect(
            endpoint,
            ping_interval=None,
        )
        return connection

    @staticmethod
    def _validate_channel(channel: str) -> str:
        """Validate and normalize a subscription channel.

        Args:
            channel: Delta Exchange channel name.

        Returns:
            The normalized channel name.

        Raises:
            ValidationError: If the channel is empty or invalid.
        """
        if not isinstance(channel, str) or not channel.strip():
            raise ValidationError("channel must be a non-empty string.")

        return channel.strip()

    @staticmethod
    def _normalize_symbols(
        symbols: Sequence[str] | None,
    ) -> tuple[str, ...] | None:
        """Validate and normalize optional subscription symbols.

        Args:
            symbols: Symbols associated with a channel subscription.

        Returns:
            Normalized symbols, or None for an unfiltered subscription.

        Raises:
            ValidationError: If symbols contain invalid or empty values.
        """
        if symbols is None:
            return None

        normalized: list[str] = []

        for symbol in symbols:
            if not isinstance(symbol, str) or not symbol.strip():
                raise ValidationError(
                    "symbols must contain only non-empty strings."
                )
            normalized.append(symbol.strip())

        if not normalized:
            raise ValidationError("symbols must not be empty.")

        return tuple(dict.fromkeys(normalized))

    @staticmethod
    def _encode_message(message: Mapping[str, Any]) -> str:
        """Serialize a protocol message to JSON."""
        return json.dumps(message, separators=(",", ":"))

    async def _send(self, message: Mapping[str, Any]) -> None:
        """Send a protocol message on the active connection.

        Args:
            message: Message payload to serialize and send.

        Raises:
            ExchangeConnectionError: If no active connection exists.
        """
        connection = self._connection

        if connection is None:
            raise ExchangeConnectionError("WebSocket is not connected.")

        await connection.send(self._encode_message(message))

    async def _send_subscription(
        self,
        action: str,
        channel: str,
        symbols: tuple[str, ...] | None,
    ) -> None:
        """Send a subscribe or unsubscribe protocol message."""
        channel_payload: dict[str, Any] = {"name": channel}

        if symbols is not None:
            channel_payload["symbols"] = list(symbols)

        await self._send(
            {
                "type": action,
                "payload": {"channels": [channel_payload]},
            }
        )

    async def _restore_subscriptions(self) -> None:
        """Restore all desired subscriptions after reconnecting."""
        for channel, symbols in self._subscriptions.items():
            await self._send_subscription("subscribe", channel, symbols)

    async def _dispatch(self, message: Mapping[str, Any]) -> None:
        """Dispatch a received message to channel callbacks."""
        channel_value = message.get("channel")
        channel = channel_value if isinstance(channel_value, str) else None
        callbacks = set(self._callbacks.get("*", set()))

        if channel is not None:
            callbacks.update(self._callbacks.get(channel, set()))

        for callback in callbacks:
            try:
                result = callback(message)
                if inspect.isawaitable(result):
                    await result
            except Exception:
                continue

    async def _handle_message(self, raw_message: str | bytes) -> None:
        """Handle one received WebSocket message."""
        if isinstance(raw_message, bytes):
            raw_message = raw_message.decode("utf-8")

        try:
            message = json.loads(raw_message)
        except (TypeError, UnicodeDecodeError, json.JSONDecodeError):
            return

        if not isinstance(message, Mapping):
            return

        message_type = message.get("type")

        if message_type in {"ping", "heartbeat"}:
            await self._send({"type": "pong"})
            return

        await self._dispatch(message)

    async def _heartbeat_loop(self) -> None:
        """Send application-level heartbeat messages periodically."""
        while not self._stop_event.is_set():
            try:
                await asyncio.wait_for(
                    self._stop_event.wait(),
                    timeout=self._ping_interval,
                )
            except asyncio.TimeoutError:
                if self._connection is not None:
                    try:
                        await self._send({"type": "ping"})
                    except ExchangeConnectionError:
                        return

    async def _receive_loop(self) -> None:
        """Receive messages and reconnect after connection failures."""
        delay = self._reconnect_initial_delay

        while not self._stop_event.is_set():
            try:
                self._connection = await self._connection_factory(
                    self._endpoint
                )
                delay = self._reconnect_initial_delay
                await self._restore_subscriptions()

                while not self._stop_event.is_set():
                    connection = self._connection
                    if connection is None:
                        break
                    await self._handle_message(await connection.recv())

            except asyncio.CancelledError:
                raise
            except Exception:
                if self._stop_event.is_set():
                    break

                await asyncio.sleep(delay)
                delay = min(delay * 2, self._reconnect_max_delay)
            finally:
                active_connection = self._connection
                self._connection = None

                if active_connection is not None:
                    try:
                        await active_connection.close()
                    except Exception:
                        pass

    async def connect(self) -> None:
        """Connect to the WebSocket endpoint and start background tasks.

        Raises:
            ExchangeConnectionError: If the initial connection cannot be
                established.
        """
        async with self._state_lock:
            if self._receive_task is not None and not self._receive_task.done():
                return

            self._stop_event.clear()

            try:
                self._connection = await self._connection_factory(self._endpoint)
            except Exception as exc:
                self._connection = None
                if isinstance(exc, ExchangeConnectionError):
                    raise
                raise ExchangeConnectionError(
                    f"Unable to connect to {self._endpoint}."
                ) from exc

            try:
                await self._restore_subscriptions()
                self._receive_task = asyncio.create_task(
                    self._receive_loop(),
                    name="delta-websocket-receive",
                )
                self._heartbeat_task = asyncio.create_task(
                    self._heartbeat_loop(),
                    name="delta-websocket-heartbeat",
                )
            except Exception:
                connection = self._connection
                self._connection = None
                if connection is not None:
                    await connection.close()
                raise

    async def disconnect(self) -> None:
        """Stop background tasks, close the connection, and clear state."""
        async with self._state_lock:
            self._stop_event.set()
            receive_task = self._receive_task
            heartbeat_task = self._heartbeat_task
            self._receive_task = None
            self._heartbeat_task = None
            connection = self._connection
            self._connection = None

            for task in (receive_task, heartbeat_task):
                if task is not None and not task.done():
                    task.cancel()

            await asyncio.gather(
                *(task for task in (receive_task, heartbeat_task) if task),
                return_exceptions=True,
            )

            if connection is not None:
                try:
                    await connection.close()
                except Exception:
                    pass

    async def subscribe(
        self,
        channel: str,
        symbols: Sequence[str] | None = None,
    ) -> None:
        """Subscribe to a ticker, trades, order book, order, or position stream.

        Args:
            channel: Delta Exchange channel name. Use the channel constants on
                this class where possible.
            symbols: Optional symbols to filter public market streams.

        Raises:
            ValidationError: If channel or symbols are invalid.
            ExchangeConnectionError: If the service is not connected.
        """
        normalized_channel = self._validate_channel(channel)
        normalized_symbols = self._normalize_symbols(symbols)
        self._subscriptions[normalized_channel] = normalized_symbols

        if self._connection is not None:
            await self._send_subscription(
                "subscribe",
                normalized_channel,
                normalized_symbols,
            )

    async def unsubscribe(
        self,
        channel: str,
        symbols: Sequence[str] | None = None,
    ) -> None:
        """Unsubscribe from a previously registered stream.

        Args:
            channel: Delta Exchange channel name.
            symbols: Optional symbols associated with the subscription.

        Raises:
            ValidationError: If channel or symbols are invalid.
            ExchangeConnectionError: If the service is not connected.
        """
        normalized_channel = self._validate_channel(channel)
        normalized_symbols = self._normalize_symbols(symbols)
        self._subscriptions.pop(normalized_channel, None)

        if self._connection is not None:
            await self._send_subscription(
                "unsubscribe",
                normalized_channel,
                normalized_symbols,
            )

    def register_callback(
        self,
        channel: str,
        callback: MessageCallback,
    ) -> None:
        """Register a callback for a channel.

        Use ``*`` as the channel to receive all decoded data messages.

        Args:
            channel: Channel name or ``*`` for all channels.
            callback: Synchronous or asynchronous message callback.

        Raises:
            ValidationError: If the channel or callback is invalid.
        """
        normalized_channel = self._validate_channel(channel)

        if not callable(callback):
            raise ValidationError("callback must be callable.")

        self._callbacks.setdefault(normalized_channel, set()).add(callback)

    def unregister_callback(
        self,
        channel: str,
        callback: MessageCallback,
    ) -> None:
        """Remove a previously registered callback.

        Args:
            channel: Channel name or ``*``.
            callback: Callback to remove.

        Raises:
            ValidationError: If the channel is invalid.
        """
        normalized_channel = self._validate_channel(channel)
        callbacks = self._callbacks.get(normalized_channel)

        if callbacks is None:
            return

        callbacks.discard(callback)

        if not callbacks:
            self._callbacks.pop(normalized_channel, None)


__all__ = [
    "ConnectionFactory",
    "MessageCallback",
    "WebSocketConnection",
    "WebSocketService",
]
