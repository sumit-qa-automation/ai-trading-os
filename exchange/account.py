"""Authenticated account operations for Delta Exchange."""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from exchange.exceptions import APIError
from exchange.http_client import DeltaHTTPClient
from exchange.models import Position, WalletBalance


class AccountService:
    """Provide read-only access to authenticated account information."""

    _WALLET_BALANCES_ENDPOINT = "/v2/wallet/balances"

    # /v2/positions/margined - lists ALL open positions (optionally
    # filtered). This is the correct endpoint when no single product_id
    # is specified.
    _POSITIONS_MARGINED_ENDPOINT = "/v2/positions/margined"

    # /v2/positions - real-time data for a SINGLE product. Delta's docs
    # show this endpoint always called with product_id; calling it
    # without one is what caused the "HTTP 500: Something went wrong"
    # error, since it isn't designed to list every position.
    _POSITION_ENDPOINT = "/v2/positions"

    def __init__(self, client: DeltaHTTPClient) -> None:
        """Initialize the account service.

        Args:
            client: Configured DeltaHTTPClient instance. The client must have
                authentication configured because all account endpoints are
                private.
        """
        self._client = client

    @staticmethod
    def _extract_result(response: Any, endpoint: str) -> Any:
        """Extract the result field from a Delta API response.

        Args:
            response: Raw response returned by DeltaHTTPClient.
            endpoint: Endpoint used for the request.

        Returns:
            The API response result.

        Raises:
            APIError: If the response does not contain a valid result field.
        """
        if not isinstance(response, Mapping) or "result" not in response:
            raise APIError(f"Invalid response from {endpoint}.")

        return response["result"]

    @classmethod
    def _extract_items(
        cls,
        response: Any,
        endpoint: str,
    ) -> list[Mapping[str, Any]]:
        """Normalize a Delta result into a list of mappings.

        Args:
            response: Raw response returned by DeltaHTTPClient.
            endpoint: Endpoint used for the request.

        Returns:
            A list of API result objects.

        Raises:
            APIError: If the result is neither an object nor a list of
                objects.
        """
        result = cls._extract_result(response, endpoint)

        if isinstance(result, Mapping):
            return [result]

        if isinstance(result, list) and all(
            isinstance(item, Mapping) for item in result
        ):
            return result

        raise APIError(f"Invalid result from {endpoint}.")

    def get_wallet_balances(self) -> list[WalletBalance]:
        """Fetch wallet balances for the authenticated account.

        Returns:
            A list of WalletBalance model objects.

        Raises:
            APIError: If the exchange response has an invalid structure.
            AuthenticationError: If authentication is missing or fails.
            ConnectionError: If the exchange cannot be reached.
        """
        response = self._client.get(
            self._WALLET_BALANCES_ENDPOINT,
            auth_required=True,
        )

        items = self._extract_items(
            response,
            self._WALLET_BALANCES_ENDPOINT,
        )

        return [WalletBalance.from_api(item) for item in items]

    def get_positions(
        self,
        product_id: int | None = None,
    ) -> list[Position]:
        """Fetch open positions for the authenticated account.

        Args:
            product_id: Optional Delta Exchange product ID. If given,
                fetches real-time data for that single product via
                GET /v2/positions. If omitted, fetches ALL open
                positions via GET /v2/positions/margined (this list
                may lag real-time data by up to ~10 seconds per
                Delta's docs).

        Returns:
            A list of Position model objects.

        Raises:
            APIError: If the exchange response has an invalid structure.
            AuthenticationError: If authentication is missing or fails.
            ConnectionError: If the exchange cannot be reached.
        """
        if product_id is not None:
            response = self._client.get(
                self._POSITION_ENDPOINT,
                params={"product_id": product_id},
                auth_required=True,
            )
            items = self._extract_items(response, self._POSITION_ENDPOINT)
        else:
            response = self._client.get(
                self._POSITIONS_MARGINED_ENDPOINT,
                auth_required=True,
            )
            items = self._extract_items(
                response, self._POSITIONS_MARGINED_ENDPOINT
            )

        return [Position.from_api(item) for item in items]

    def get_position(self, product_id: int) -> Position | None:
        """Fetch the position for a specific product.

        Args:
            product_id: Delta Exchange product ID.

        Returns:
            The matching Position model, or None when no position exists.

        Raises:
            APIError: If the exchange response has an invalid structure.
            AuthenticationError: If authentication is missing or fails.
            ConnectionError: If the exchange cannot be reached.
        """
        positions = self.get_positions(product_id=product_id)

        if not positions:
            return None

        return positions[0]


__all__ = ["AccountService"]