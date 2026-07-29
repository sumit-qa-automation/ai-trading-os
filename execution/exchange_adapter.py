"""Exchange adapter interface and exchange-level exceptions.

ExchangeAdapter is the seam between this Execution layer and the
system's Exchange Layer (Phase 1). It intentionally exposes only the
handful of operations Execution needs (place/cancel/modify/status) rather
than the full exchange surface, so a concrete implementation just needs to
wrap the broker-independent Exchange abstraction already built in
`exchange/` for order-related calls.

The two exception classes let the Executor's retry logic distinguish
"try again" from "give up now" without inspecting error strings.
"""

from abc import ABC, abstractmethod
from typing import Optional

from execution.models import Order, OrderRequest


class ExchangeError(Exception):
    """Base exception for any exchange adapter failure."""


class TransientExchangeError(ExchangeError):
    """A retryable failure: timeout, rate limit, temporary network issue.

    The Executor's retry logic catches specifically this type (and its
    subclasses) and retries. Any other exception is treated as fatal.
    """


class NonRetryableExchangeError(ExchangeError):
    """A permanent failure: invalid symbol, insufficient balance, etc.

    Retrying would not help — the Executor fails immediately on this
    exception type without consuming retry attempts.
    """


class ExchangeAdapter(ABC):
    """Minimal interface Execution needs from an exchange connection.

    Implementations MUST translate exchange-specific transient failures
    (HTTP 429/5xx, timeouts, connection resets) into
    TransientExchangeError, and exchange-specific permanent failures
    (invalid symbol, insufficient balance, invalid price) into
    NonRetryableExchangeError, so the Executor's retry logic behaves
    correctly regardless of which broker is behind this adapter.
    """

    @abstractmethod
    def place_order(self, request: OrderRequest) -> Order:
        """Submit an order to the exchange.

        Args:
            request: The order to submit.

        Returns:
            The resulting Order, including exchange-assigned order_id.

        Raises:
            TransientExchangeError: On a retryable failure.
            NonRetryableExchangeError: On a permanent failure.
        """
        raise NotImplementedError

    @abstractmethod
    def cancel_order(self, order_id: str, symbol: str) -> bool:
        """Cancel an existing order.

        Args:
            order_id: Exchange-assigned order identifier.
            symbol: Trading pair/instrument the order belongs to.

        Returns:
            True if the cancellation was accepted.

        Raises:
            TransientExchangeError: On a retryable failure.
            NonRetryableExchangeError: On a permanent failure (e.g. order
                already filled/cancelled).
        """
        raise NotImplementedError

    @abstractmethod
    def modify_order(
        self,
        order_id: str,
        symbol: str,
        price: Optional[float] = None,
        stop_price: Optional[float] = None,
        quantity: Optional[float] = None,
    ) -> Order:
        """Modify an existing order's price, stop price, and/or quantity.

        Args:
            order_id: Exchange-assigned order identifier.
            symbol: Trading pair/instrument the order belongs to.
            price: New limit price, if changing.
            stop_price: New trigger price, if changing.
            quantity: New order size, if changing.

        Returns:
            The updated Order.

        Raises:
            TransientExchangeError: On a retryable failure.
            NonRetryableExchangeError: On a permanent failure.
        """
        raise NotImplementedError

    @abstractmethod
    def get_order_status(self, order_id: str, symbol: str) -> Order:
        """Fetch the current state of an order from the exchange.

        Args:
            order_id: Exchange-assigned order identifier.
            symbol: Trading pair/instrument the order belongs to.

        Returns:
            The current Order state.

        Raises:
            TransientExchangeError: On a retryable failure.
            NonRetryableExchangeError: On a permanent failure (e.g. order
                not found).
        """
        raise NotImplementedError