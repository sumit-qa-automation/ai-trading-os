"""Order book access and market-depth calculations for Delta Exchange."""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from decimal import Decimal
from typing import Any

from exchange.exceptions import APIError, ValidationError
from exchange.market_data import MarketData
from exchange.models import OrderBook, OrderBookLevel


class OrderBookService:
    """Provide order book access and derived market metrics."""

    _ORDERBOOK_ENDPOINT = "/v2/l2orderbook"

    def __init__(self, market_data: MarketData) -> None:
        """Initialize the order book service.

        Args:
            market_data: Existing market-data service used to retrieve order
                book responses from Delta Exchange.
        """
        self._market_data = market_data

    @staticmethod
    def _validate_symbol(symbol: str) -> str:
        """Validate and normalize a trading symbol.

        Args:
            symbol: Exchange trading symbol.

        Returns:
            The stripped trading symbol.

        Raises:
            ValidationError: If the symbol is not a non-empty string.
        """
        if not isinstance(symbol, str):
            raise ValidationError("symbol must be a string.")

        normalized = symbol.strip()

        if not normalized:
            raise ValidationError("symbol must not be empty.")

        return normalized

    @staticmethod
    def _priced_levels(
        levels: Iterable[OrderBookLevel],
    ) -> tuple[OrderBookLevel, ...]:
        """Return order book levels containing prices.

        Args:
            levels: Order book levels to filter.

        Returns:
            Levels whose price is available.
        """
        return tuple(level for level in levels if level.price is not None)

    @staticmethod
    def _price(level: OrderBookLevel) -> Decimal:
        """Return a validated level price for comparisons."""
        if level.price is None:
            raise ValueError("Order book level has no price.")

        return level.price

    @classmethod
    def _best_level(
        cls,
        levels: Iterable[OrderBookLevel],
        *,
        highest: bool,
    ) -> OrderBookLevel | None:
        """Find the highest or lowest priced order book level.

        Args:
            levels: Order book levels to inspect.
            highest: Whether to select the highest price. When false, selects
                the lowest price.

        Returns:
            The best priced level, or None when no priced levels exist.
        """
        priced_levels = cls._priced_levels(levels)

        if not priced_levels:
            return None

        if highest:
            return max(priced_levels, key=cls._price)

        return min(priced_levels, key=cls._price)

    @classmethod
    def _parse_orderbook(cls, response: Any) -> OrderBook:
        """Parse an order book response returned by MarketData.

        Args:
            response: Raw response returned by MarketData.get_orderbook().

        Returns:
            Parsed OrderBook model.

        Raises:
            APIError: If the response envelope or result is invalid.
        """
        if not isinstance(response, Mapping):
            raise APIError(f"Invalid response from {cls._ORDERBOOK_ENDPOINT}.")

        result = response.get("result")

        if not isinstance(result, Mapping):
            raise APIError(
                f"Invalid order book result from {cls._ORDERBOOK_ENDPOINT}."
            )

        return OrderBook.from_api(result)

    def get_orderbook(self, symbol: str) -> OrderBook:
        """Fetch and parse the order book for a trading symbol.

        Args:
            symbol: Exchange trading symbol.

        Returns:
            Parsed OrderBook model.

        Raises:
            ValidationError: If symbol is empty or invalid.
            APIError: If the market-data response has an invalid structure.
        """
        normalized_symbol = self._validate_symbol(symbol)
        response = self._market_data.get_orderbook(normalized_symbol)
        return self._parse_orderbook(response)

    def get_best_bid(self, symbol: str) -> OrderBookLevel | None:
        """Return the highest bid level for a trading symbol.

        Args:
            symbol: Exchange trading symbol.

        Returns:
            The best bid level, or None when no valid bids exist.
        """
        orderbook = self.get_orderbook(symbol)
        return self._best_level(orderbook.bids, highest=True)

    def get_best_ask(self, symbol: str) -> OrderBookLevel | None:
        """Return the lowest ask level for a trading symbol.

        Args:
            symbol: Exchange trading symbol.

        Returns:
            The best ask level, or None when no valid asks exist.
        """
        orderbook = self.get_orderbook(symbol)
        return self._best_level(orderbook.asks, highest=False)

    def get_spread(self, symbol: str) -> Decimal | None:
        """Calculate the difference between best ask and best bid prices.

        Args:
            symbol: Exchange trading symbol.

        Returns:
            The ask-minus-bid spread, or None when either side is unavailable.
        """
        orderbook = self.get_orderbook(symbol)
        best_bid = self._best_level(orderbook.bids, highest=True)
        best_ask = self._best_level(orderbook.asks, highest=False)

        if best_bid is None or best_ask is None:
            return None

        return self._price(best_ask) - self._price(best_bid)

    def get_mid_price(self, symbol: str) -> Decimal | None:
        """Calculate the midpoint between the best bid and best ask.

        Args:
            symbol: Exchange trading symbol.

        Returns:
            The midpoint price, or None when either side is unavailable.
        """
        orderbook = self.get_orderbook(symbol)
        best_bid = self._best_level(orderbook.bids, highest=True)
        best_ask = self._best_level(orderbook.asks, highest=False)

        if best_bid is None or best_ask is None:
            return None

        return (self._price(best_bid) + self._price(best_ask)) / Decimal("2")


__all__ = ["OrderBookService"]
