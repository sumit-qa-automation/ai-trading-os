"""Symbol and product discovery operations for Delta Exchange."""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from exchange.exceptions import APIError, ValidationError
from exchange.market_data import MarketData
from exchange.models import Product


class SymbolService:
    """Provide reusable symbol and product discovery operations."""

    _ACTIVE_STATES = frozenset({"active", "live"})
    _FUTURES_CONTRACT_TYPES = frozenset(
        {
            "futures",
            "perpetual_futures",
        }
    )
    _OPTIONS_CONTRACT_TYPES = frozenset(
        {
            "options",
            "call_options",
            "put_options",
        }
    )
    _SPOT_CONTRACT_TYPES = frozenset({"spot"})

    def __init__(self, market_data: MarketData) -> None:
        """Initialize the symbol service.

        Args:
            market_data: Existing market-data service used to retrieve
                products from Delta Exchange.
        """
        self._market_data = market_data

    @staticmethod
    def _validate_text(value: str, field_name: str) -> str:
        """Validate and normalize a required text argument.

        Args:
            value: Text value to validate.
            field_name: Name of the argument being validated.

        Returns:
            The stripped text value.

        Raises:
            ValidationError: If the value is not a non-empty string.
        """
        if not isinstance(value, str):
            raise ValidationError(f"{field_name} must be a string.")

        normalized = value.strip()

        if not normalized:
            raise ValidationError(f"{field_name} must not be empty.")

        return normalized

    @staticmethod
    def _extract_product_items(response: Any) -> list[Mapping[str, Any]]:
        """Extract product objects from a market-data response.

        Args:
            response: Raw response returned by MarketData.get_products().

        Returns:
            A list of product response mappings.

        Raises:
            APIError: If the response does not contain valid product data.
        """
        if not isinstance(response, Mapping) or "result" not in response:
            raise APIError("Invalid response from /v2/products.")

        result = response["result"]

        if not isinstance(result, list) or not all(
            isinstance(item, Mapping) for item in result
        ):
            raise APIError("Invalid product result from /v2/products.")

        return result

    def get_all_symbols(self) -> list[Product]:
        """Fetch all products available from Delta Exchange.

        Returns:
            A list of parsed Product models.

        Raises:
            APIError: If the exchange response has an invalid structure.
        """
        response = self._market_data.get_products()
        items = self._extract_product_items(response)

        return [Product.from_api(item) for item in items]

    def get_active_symbols(self) -> list[Product]:
        """Return products currently available for trading.

        Returns:
            Products whose exchange state is ``active`` or ``live``.
        """
        return [
            product
            for product in self.get_all_symbols()
            if product.state is not None
            and product.state.strip().lower() in self._ACTIVE_STATES
        ]

    def get_symbol(self, symbol: str) -> Product | None:
        """Find a product by its exact symbol.

        Args:
            symbol: Exchange symbol to find.

        Returns:
            The matching Product, or None when no product matches.

        Raises:
            ValidationError: If symbol is empty or not a string.
        """
        normalized_symbol = self._validate_text(symbol, "symbol").casefold()

        for product in self.get_all_symbols():
            if (
                product.symbol is not None
                and product.symbol.casefold() == normalized_symbol
            ):
                return product

        return None

    def search_symbols(self, query: str) -> list[Product]:
        """Search products by symbol or description.

        The search is case-insensitive and matches partial text.

        Args:
            query: Text to search for in product symbols and descriptions.

        Returns:
            Products matching the query.

        Raises:
            ValidationError: If query is empty or not a string.
        """
        normalized_query = self._validate_text(query, "query").casefold()
        matches: list[Product] = []

        for product in self.get_all_symbols():
            symbol = product.symbol or ""
            description = product.description or ""

            if (
                normalized_query in symbol.casefold()
                or normalized_query in description.casefold()
            ):
                matches.append(product)

        return matches

    def get_futures(self) -> list[Product]:
        """Return futures and perpetual-futures products.

        Returns:
            Products whose contract type represents futures.
        """
        return [
            product
            for product in self.get_all_symbols()
            if product.contract_type is not None
            and product.contract_type.strip().lower()
            in self._FUTURES_CONTRACT_TYPES
        ]

    def get_options(self) -> list[Product]:
        """Return options products.

        Returns:
            Products whose contract type represents call, put, or generic
            options.
        """
        return [
            product
            for product in self.get_all_symbols()
            if product.contract_type is not None
            and product.contract_type.strip().lower()
            in self._OPTIONS_CONTRACT_TYPES
        ]

    def get_spot_products(self) -> list[Product]:
        """Return spot-trading products.

        Returns:
            Products whose contract type is ``spot``.
        """
        return [
            product
            for product in self.get_all_symbols()
            if product.contract_type is not None
            and product.contract_type.strip().lower()
            in self._SPOT_CONTRACT_TYPES
        ]


__all__ = ["SymbolService"]
