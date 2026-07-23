"""
exchange/market_data.py
=======================

Market data wrapper for Delta Exchange.

This module provides a clean interface over the HTTP client so the rest
of the application doesn't need to know API endpoint details.
"""

from __future__ import annotations

import time
from typing import Any

from exchange.http_client import DeltaHTTPClient


class MarketData:
    """Provides access to Delta Exchange market data."""

    def __init__(self, client: DeltaHTTPClient) -> None:
        self.client = client

    def get_products(self) -> dict[str, Any]:
        """
        Get all available trading products.
        """
        return self.client.get("/v2/products")

    def get_ticker(
        self,
        symbol: str,
    ) -> dict[str, Any]:
        """
        Get ticker information for a single symbol.

        Uses the singular /v2/tickers/{symbol} endpoint (not the plural
        /v2/tickers list endpoint), since this always returns one ticker
        object directly instead of an array. This fixes the
        "Ticker result is not an object" error that occurred when this
        method called /v2/tickers with a `symbols` filter, which still
        returns a list even for a single symbol.
        """
        return self.client.get(f"/v2/tickers/{symbol}")

    def list_tickers(
        self,
        contract_type: str = "perpetual_futures",
    ) -> dict[str, Any]:
        """
        Get tickers for ALL products of a given contract type.

        Returns a list (this is the plural endpoint) - use get_ticker()
        instead if you only need one symbol.
        """
        return self.client.get(
            "/v2/tickers",
            params={"contract_types": contract_type},
        )

    def get_orderbook(
        self,
        symbol: str,
    ) -> dict[str, Any]:
        """
        Get order book for a symbol.
        """
        return self.client.get(f"/v2/l2orderbook/{symbol}")

    @staticmethod
    def _resolution_seconds(resolution: str) -> int:
        """Convert a Delta candle resolution to seconds."""
        if not resolution:
            raise ValueError("resolution must not be empty.")

        units = {"m": 60, "h": 3600, "d": 86400, "w": 604800}
        unit = resolution[-1].lower()

        if unit not in units:
            raise ValueError(f"Unsupported candle resolution: {resolution}")

        try:
            amount = int(resolution[:-1])
        except ValueError as exc:
            raise ValueError(
                f"Invalid candle resolution: {resolution}"
            ) from exc

        if amount <= 0:
            raise ValueError(f"Invalid candle resolution: {resolution}")

        return amount * units[unit]

    def get_candles(
        self,
        symbol: str,
        resolution: str = "1m",
        limit: int = 100,
        start: int | None = None,
        end: int | None = None,
    ) -> dict[str, Any]:
        """
        Get OHLC candles for a required time range.
        """
        if limit <= 0:
            raise ValueError("limit must be greater than zero.")

        resolved_end = int(time.time()) if end is None else end
        resolved_start = (
            resolved_end - self._resolution_seconds(resolution) * limit
            if start is None
            else start
        )

        if resolved_start >= resolved_end:
            raise ValueError("start must be earlier than end.")

        return self.client.get(
            "/v2/history/candles",
            params={
                "symbol": symbol,
                "resolution": resolution,
                "start": resolved_start,
                "end": resolved_end,
            },
        )