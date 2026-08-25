"""Authenticated order operations for Delta Exchange."""

from __future__ import annotations

from collections.abc import Mapping
from decimal import Decimal
from typing import Any

from exchange.exceptions import APIError, ValidationError
from exchange.http_client import DeltaHTTPClient
from exchange.models import Order


class OrderService:
    """Provide authenticated order operations for Delta Exchange."""

    _ORDERS_ENDPOINT = "/v2/orders"
    _ORDER_HISTORY_ENDPOINT = "/v2/orders/history"

    _VALID_SIDES = frozenset({"buy", "sell"})
    _VALID_ORDER_TYPES = frozenset(
        {
            "limit_order",
            "market_order",
            "stop_limit_order",
            "stop_market_order",
        }
    )
    _VALID_TIME_IN_FORCE = frozenset({"gtc", "ioc", "fok"})

    def __init__(self, client: DeltaHTTPClient) -> None:
        """Initialize the order service.

        Args:
            client: Configured DeltaHTTPClient instance. The client must have
                authentication configured because order endpoints are private.
        """
        self._client = client

    @staticmethod
    def _validate_positive_decimal(
        value: Decimal,
        field_name: str,
    ) -> None:
        """Validate that a Decimal value is greater than zero.

        Args:
            value: Value to validate.
            field_name: Name of the request field.

        Raises:
            ValidationError: If the value is not positive.
        """
        if not isinstance(value, Decimal) or value <= 0:
            raise ValidationError(
                f"{field_name} must be a Decimal greater than zero."
            )

    @staticmethod
    def _validate_order_id(order_id: int | str) -> str:
        """Validate and normalize an order ID.

        Args:
            order_id: Exchange order identifier.

        Returns:
            The normalized order ID as a string.

        Raises:
            ValidationError: If the order ID is empty or invalid.
        """
        if isinstance(order_id, bool):
            raise ValidationError(
                "order_id must be a non-empty integer or string."
            )

        normalized = str(order_id).strip()

        if not normalized:
            raise ValidationError(
                "order_id must be a non-empty integer or string."
            )

        return normalized

    @classmethod
    def _validate_order_type(cls, order_type: str) -> None:
        """Validate an order type supported by the exchange.

        Args:
            order_type: Delta Exchange order type.

        Raises:
            ValidationError: If the order type is unsupported.
        """
        if order_type not in cls._VALID_ORDER_TYPES:
            allowed = ", ".join(sorted(cls._VALID_ORDER_TYPES))
            raise ValidationError(
                f"Unsupported order_type {order_type!r}. "
                f"Expected one of: {allowed}."
            )

    @classmethod
    def _validate_side(cls, side: str) -> None:
        """Validate an order side.

        Args:
            side: Order side.

        Raises:
            ValidationError: If the side is unsupported.
        """
        if side not in cls._VALID_SIDES:
            raise ValidationError("side must be either 'buy' or 'sell'.")

    @classmethod
    def _validate_time_in_force(
        cls,
        time_in_force: str | None,
    ) -> None:
        """Validate an optional time-in-force value.

        Args:
            time_in_force: Time-in-force policy.

        Raises:
            ValidationError: If the policy is unsupported.
        """
        if (
            time_in_force is not None
            and time_in_force not in cls._VALID_TIME_IN_FORCE
        ):
            allowed = ", ".join(sorted(cls._VALID_TIME_IN_FORCE))
            raise ValidationError(
                f"Unsupported time_in_force {time_in_force!r}. "
                f"Expected one of: {allowed}."
            )

    @staticmethod
    def _serialize_decimal(value: Decimal | None) -> str | None:
        """Serialize a Decimal for the JSON request body.

        Args:
            value: Decimal value to serialize.

        Returns:
            A string representation or None.
        """
        return str(value) if value is not None else None

    @staticmethod
    def _extract_result(response: Any, endpoint: str) -> Any:
        """Extract the result field from a Delta API response.

        Args:
            response: Raw response returned by DeltaHTTPClient.
            endpoint: Endpoint used for the request.

        Returns:
            The response result.

        Raises:
            APIError: If the response does not contain a result mapping.
        """
        if not isinstance(response, Mapping) or "result" not in response:
            raise APIError(f"Invalid response from {endpoint}.")

        return response["result"]

    @classmethod
    def _parse_order(cls, response: Any, endpoint: str) -> Order:
        """Parse a single order API response.

        Args:
            response: Raw response returned by DeltaHTTPClient.
            endpoint: Endpoint used for the request.

        Returns:
            Parsed Order model.

        Raises:
            APIError: If the result is not an object.
        """
        result = cls._extract_result(response, endpoint)

        if not isinstance(result, Mapping):
            raise APIError(f"Invalid order result from {endpoint}.")

        return Order.from_api(result)

    @classmethod
    def _parse_orders(
        cls,
        response: Any,
        endpoint: str,
    ) -> list[Order]:
        """Parse a collection of order API responses.

        Args:
            response: Raw response returned by DeltaHTTPClient.
            endpoint: Endpoint used for the request.

        Returns:
            Parsed Order models.

        Raises:
            APIError: If the result is not an order object or list of objects.
        """
        result = cls._extract_result(response, endpoint)

        if isinstance(result, Mapping):
            items: list[Mapping[str, Any]] = [result]
        elif isinstance(result, list) and all(
            isinstance(item, Mapping) for item in result
        ):
            items = result
        else:
            raise APIError(f"Invalid order list result from {endpoint}.")

        return [Order.from_api(item) for item in items]

    def place_order(
        self,
        product_id: int,
        size: Decimal,
        side: str,
        order_type: str = "market_order",
        *,
        limit_price: Decimal | None = None,
        stop_price: Decimal | None = None,
        stop_order_type: str | None = None,
        client_order_id: str | None = None,
        time_in_force: str | None = None,
        reduce_only: bool | None = None,
        post_only: bool | None = None,
    ) -> Order:
        """Place a new order.

        Args:
            product_id: Delta Exchange product identifier.
            size: Positive order quantity.
            side: Order side, either ``buy`` or ``sell``.
            order_type: Delta Exchange order type.
            limit_price: Required price for limit order types.
            stop_price: Required trigger price for stop order types.
            client_order_id: Optional client-generated order identifier.
            time_in_force: Optional execution policy.
            reduce_only: Whether the order may only reduce a position.
            post_only: Whether the order must provide liquidity.

        Returns:
            The created Order model.

        Raises:
            ValidationError: If request parameters are invalid.
            APIError: If the response has an invalid structure.
        """
        if product_id <= 0:
            raise ValidationError("product_id must be greater than zero.")

        self._validate_positive_decimal(size, "size")
        self._validate_side(side)
        self._validate_order_type(order_type)
        self._validate_time_in_force(time_in_force)

        requires_limit_price = order_type in {
            "limit_order",
            "stop_limit_order",
        }
        requires_stop_price = order_type in {
            "stop_limit_order",
            "stop_market_order",
        }

        if requires_limit_price and limit_price is None:
            raise ValidationError(
                f"limit_price is required for {order_type}."
            )

        if not requires_limit_price and limit_price is not None:
            raise ValidationError(
                f"limit_price is not allowed for {order_type}."
            )

        if requires_stop_price and stop_price is None:
            raise ValidationError(
                f"stop_price is required for {order_type}."
            )

        if stop_order_type is not None and stop_order_type not in {"stop_loss_order", "take_profit_order"}:
            raise ValidationError("stop_order_type must be stop_loss_order or take_profit_order.")
        if stop_order_type is not None and not requires_stop_price:
            raise ValidationError("stop_order_type is only valid for stop orders.")

        if not requires_stop_price and stop_price is not None:
            raise ValidationError(
                f"stop_price is not allowed for {order_type}."
            )

        if limit_price is not None:
            self._validate_positive_decimal(limit_price, "limit_price")

        if stop_price is not None:
            self._validate_positive_decimal(stop_price, "stop_price")

        body: dict[str, Any] = {
            "product_id": product_id,
            "size": self._serialize_decimal(size),
            "side": side,
            "order_type": order_type,
        }

        optional_fields = {
            "limit_price": self._serialize_decimal(limit_price),
            "stop_price": self._serialize_decimal(stop_price),
            "stop_order_type": stop_order_type,
            "client_order_id": client_order_id,
            "time_in_force": time_in_force,
            "reduce_only": reduce_only,
            "post_only": post_only,
        }

        body.update(
            {
                key: value
                for key, value in optional_fields.items()
                if value is not None
            }
        )

        response = self._client.post(
            self._ORDERS_ENDPOINT,
            body=body,
            auth_required=True,
        )

        return self._parse_order(response, self._ORDERS_ENDPOINT)

    def cancel_order(self, order_id: int | str) -> Order:
        """Cancel an existing order.

        Args:
            order_id: Exchange order identifier.

        Returns:
            The cancelled Order model.

        Raises:
            ValidationError: If order_id is invalid.
            APIError: If the response has an invalid structure.
        """
        normalized_order_id = self._validate_order_id(order_id)
        endpoint = f"{self._ORDERS_ENDPOINT}/{normalized_order_id}"

        response = self._client.delete(
            endpoint,
            auth_required=True,
        )

        return self._parse_order(response, endpoint)

    def modify_order(
        self,
        order_id: int | str,
        *,
        size: Decimal | None = None,
        limit_price: Decimal | None = None,
        stop_price: Decimal | None = None,
        stop_order_type: str | None = None,
    ) -> Order:
        """Modify an existing order.

        Args:
            order_id: Exchange order identifier.
            size: Replacement positive order quantity.
            limit_price: Replacement positive limit price.
            stop_price: Replacement positive stop price.

        Returns:
            The modified Order model.

        Raises:
            ValidationError: If order_id or modification fields are invalid.
            APIError: If the response has an invalid structure.
        """
        normalized_order_id = self._validate_order_id(order_id)

        if size is None and limit_price is None and stop_price is None:
            raise ValidationError(
                "At least one order field must be provided for modification."
            )

        if size is not None:
            self._validate_positive_decimal(size, "size")

        if limit_price is not None:
            self._validate_positive_decimal(limit_price, "limit_price")

        if stop_price is not None:
            self._validate_positive_decimal(stop_price, "stop_price")

        body: dict[str, Any] = {}

        if size is not None:
            body["size"] = self._serialize_decimal(size)

        if limit_price is not None:
            body["limit_price"] = self._serialize_decimal(limit_price)

        if stop_price is not None:
            body["stop_price"] = self._serialize_decimal(stop_price)

        endpoint = f"{self._ORDERS_ENDPOINT}/{normalized_order_id}"

        response = self._client.put(
            endpoint,
            body=body,
            auth_required=True,
        )

        return self._parse_order(response, endpoint)

    def get_order(self, order_id: int | str) -> Order:
        """Fetch one order by its exchange identifier.

        Args:
            order_id: Exchange order identifier.

        Returns:
            The requested Order model.

        Raises:
            ValidationError: If order_id is invalid.
            APIError: If the response has an invalid structure.
        """
        normalized_order_id = self._validate_order_id(order_id)
        endpoint = f"{self._ORDERS_ENDPOINT}/{normalized_order_id}"

        response = self._client.get(
            endpoint,
            auth_required=True,
        )

        return self._parse_order(response, endpoint)

    def get_open_orders(
        self,
        *,
        product_id: int | None = None,
        state: str = "open",
    ) -> list[Order]:
        """Fetch currently open orders.

        Args:
            product_id: Optional product identifier filter.

        Returns:
            Open Order models.

        Raises:
            ValidationError: If product_id is invalid.
            APIError: If the response has an invalid structure.
        """
        if product_id is not None and product_id <= 0:
            raise ValidationError("product_id must be greater than zero.")

        if state not in {"open", "pending"}:
            raise ValidationError("state must be 'open' or 'pending'.")

        params: dict[str, Any] = {"state": state}

        if product_id is not None:
            params["product_id"] = product_id

        response = self._client.get(
            self._ORDERS_ENDPOINT,
            params=params,
            auth_required=True,
        )

        return self._parse_orders(response, self._ORDERS_ENDPOINT)

    def get_order_history(
        self,
        *,
        product_id: int | None = None,
        page_size: int | None = None,
        after: str | None = None,
        before: str | None = None,
    ) -> list[Order]:
        """Fetch historical orders.

        Args:
            product_id: Optional product identifier filter.
            page_size: Optional number of records to request.
            after: Optional pagination cursor.
            before: Optional pagination cursor.

        Returns:
            Historical Order models.

        Raises:
            ValidationError: If pagination or product parameters are invalid.
            APIError: If the response has an invalid structure.
        """
        if product_id is not None and product_id <= 0:
            raise ValidationError("product_id must be greater than zero.")

        if page_size is not None and not 1 <= page_size <= 100:
            raise ValidationError("page_size must be between 1 and 100.")

        if after is not None and not after.strip():
            raise ValidationError("after must not be empty.")

        if before is not None and not before.strip():
            raise ValidationError("before must not be empty.")

        params: dict[str, Any] = {}

        if product_id is not None:
            params["product_id"] = product_id

        if page_size is not None:
            params["page_size"] = page_size

        if after is not None:
            params["after"] = after

        if before is not None:
            params["before"] = before

        response = self._client.get(
            self._ORDER_HISTORY_ENDPOINT,
            params=params or None,
            auth_required=True,
        )

        return self._parse_orders(response, self._ORDER_HISTORY_ENDPOINT)


__all__ = ["OrderService"]
