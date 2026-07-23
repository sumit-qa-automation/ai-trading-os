"""Candle retrieval operations for Delta Exchange."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from typing import Any

from exchange.exceptions import APIError, ValidationError
from exchange.market_data import MarketData
from exchange.models import Candle


class CandleService:
    """Provide typed access to historical market candles."""

    _CANDLES_ENDPOINT = "/v2/history/candles"

    def __init__(self, market_data: MarketData) -> None:
        """Initialize the candle service.

        Args:
            market_data: Existing market-data service used to retrieve candle
                responses from Delta Exchange.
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
    def _validate_resolution(resolution: str) -> str:
        """Validate and normalize a candle resolution.

        Args:
            resolution: Delta Exchange candle resolution.

        Returns:
            The stripped resolution.

        Raises:
            ValidationError: If the resolution is not a non-empty string.
        """
        if not isinstance(resolution, str):
            raise ValidationError("resolution must be a string.")

        normalized = resolution.strip()

        if not normalized:
            raise ValidationError("resolution must not be empty.")

        return normalized

    @staticmethod
    def _validate_limit(limit: int) -> int:
        """Validate a requested candle count.

        Args:
            limit: Number of candles to request.

        Returns:
            The validated limit.

        Raises:
            ValidationError: If limit is not a positive integer.
        """
        if isinstance(limit, bool) or not isinstance(limit, int):
            raise ValidationError("limit must be an integer.")

        if limit <= 0:
            raise ValidationError("limit must be greater than zero.")

        return limit

    @classmethod
    def _extract_candles(
        cls,
        response: Any,
    ) -> list[Mapping[str, Any] | Sequence[Any]]:
        """Extract candle values from a Delta API response.

        Args:
            response: Raw response returned by MarketData.get_candles().

        Returns:
            Supported mapping or positional candle values.

        Raises:
            APIError: If the response envelope or result is invalid.
        """
        if not isinstance(response, Mapping):
            raise APIError(f"Invalid response from {cls._CANDLES_ENDPOINT}.")

        result = response.get("result")

        if not isinstance(result, list):
            raise APIError(
                f"Invalid candle result from {cls._CANDLES_ENDPOINT}."
            )

        candles: list[Mapping[str, Any] | Sequence[Any]] = []

        for item in result:
            if isinstance(item, Mapping):
                candles.append(item)
            elif isinstance(item, Sequence) and not isinstance(
                item,
                (str, bytes),
            ):
                candles.append(item)
            else:
                raise APIError(
                    f"Invalid candle item from {cls._CANDLES_ENDPOINT}."
                )

        return candles

    def get_candles(
        self,
        symbol: str,
        resolution: str = "1m",
        limit: int = 100,
    ) -> list[Candle]:
        """Fetch historical candles for a trading symbol.

        Args:
            symbol: Exchange trading symbol.
            resolution: Candle interval accepted by Delta Exchange.
            limit: Number of candles to request.

        Returns:
            Parsed Candle models in the order returned by the exchange.

        Raises:
            ValidationError: If any request parameter is invalid.
            APIError: If the exchange response has an invalid structure.
        """
        normalized_symbol = self._validate_symbol(symbol)
        normalized_resolution = self._validate_resolution(resolution)
        normalized_limit = self._validate_limit(limit)

        response = self._market_data.get_candles(
            normalized_symbol,
            resolution=normalized_resolution,
            limit=normalized_limit,
        )

        return [
            Candle.from_api(item)
            for item in self._extract_candles(response)
        ]

    def get_latest_candle(
        self,
        symbol: str,
        resolution: str = "1m",
    ) -> Candle | None:
        """Fetch the latest available candle for a trading symbol.

        Args:
            symbol: Exchange trading symbol.
            resolution: Candle interval accepted by Delta Exchange.

        Returns:
            The latest Candle model, or None when no candles are available.

        Raises:
            ValidationError: If a request parameter is invalid.
            APIError: If the exchange response has an invalid structure.
        """
        candles = self.get_candles(
            symbol,
            resolution=resolution,
            limit=1,
        )

        if not candles:
            return None

        return candles[-1]


__all__ = ["CandleService"]
