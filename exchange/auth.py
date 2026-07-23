"""
exchange/auth.py
================

Delta Exchange authentication helper.

Responsibilities:
- Validate API credentials.
- Generate Unix timestamp.
- Generate HMAC SHA256 signature.
- Build authenticated request headers.

This module DOES NOT send HTTP requests.
"""

from __future__ import annotations

import hashlib
import hmac
import time

from config.config import get_settings
from exchange.exceptions import ConfigurationError


class DeltaAuth:
    """
    Handles authentication for Delta Exchange REST API.
    """

    def __init__(self) -> None:
        settings = get_settings()

        self.api_key = settings.exchange.delta_api_key
        self.api_secret = settings.exchange.delta_api_secret

        if not self.api_key:
            raise ConfigurationError(
                "DELTA_API_KEY is missing. Please configure it in your .env file."
            )

        if not self.api_secret:
            raise ConfigurationError(
                "DELTA_API_SECRET is missing. Please configure it in your .env file."
            )

    @staticmethod
    def get_timestamp() -> str:
        """
        Returns current Unix timestamp in seconds.

        Example:
            "1721712325"
        """
        return str(int(time.time()))

    def create_signature(
        self,
        method: str,
        request_path: str,
        timestamp: str,
        query_string: str = "",
        body: str = "",
    ) -> str:
        """
        Generate Delta Exchange HMAC SHA256 signature.

        Signature format:

            METHOD + TIMESTAMP + REQUEST_PATH + QUERY_STRING + BODY

        Example:

            GET1721712325/v2/orders?state=open

        Reference:
        Delta Exchange REST API authentication. :contentReference[oaicite:0]{index=0}
        """

        payload = (
            method.upper()
            + timestamp
            + request_path
            + query_string
            + body
        )

        signature = hmac.new(
            self.api_secret.encode("utf-8"),
            payload.encode("utf-8"),
            hashlib.sha256,
        ).hexdigest()

        return signature

    def get_headers(
        self,
        method: str,
        request_path: str,
        query_string: str = "",
        body: str = "",
    ) -> dict[str, str]:
        """
        Generate authenticated HTTP headers.

        Returns:
            Dictionary of headers required by Delta Exchange.
        """

        timestamp = self.get_timestamp()

        signature = self.create_signature(
            method=method,
            request_path=request_path,
            timestamp=timestamp,
            query_string=query_string,
            body=body,
        )

        return {
            "api-key": self.api_key,
            "timestamp": timestamp,
            "signature": signature,
            "Content-Type": "application/json",
            "Accept": "application/json",
        }