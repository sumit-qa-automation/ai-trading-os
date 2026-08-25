"""
exchange/delta_client_factory.py
=================================

Builds a fully-configured, demo-mode-only DeltaHTTPClient.

Reuses the existing exchange.auth.DeltaAuth and exchange.http_client.
DeltaHTTPClient exactly as they are â€” this module adds no new HTTP or
auth logic. Its only job is to sit between config.config.get_settings()
and DeltaHTTPClient's constructor, forcing every base_url that comes out
of settings through exchange.delta_environment.validate_demo_base_url()
before it can be used.

IMPORTANT: config.config.ExchangeSettings.delta_base_url currently
defaults to "https://api.delta.exchange" (production) when DELTA_BASE_URL
is not set in .env. That default will FAIL validation here and raise
ConfigurationError â€” by design. This factory only succeeds once
DELTA_BASE_URL is explicitly set to the testnet URL in .env. There is no
fallback path; a missing or wrong .env value is a hard startup failure,
not a silent default to production.
"""

from __future__ import annotations

from typing import Any

from exchange.auth import DeltaAuth
from exchange.delta_environment import validate_demo_base_url
from exchange.http_client import DeltaHTTPClient


def create_demo_http_client(
    timeout: int = 30,
    settings: Any | None = None,
) -> DeltaHTTPClient:
    """Build a DeltaHTTPClient that can only ever point at the demo/testnet URL.

    Args:
        timeout: Request timeout in seconds, passed through to
            DeltaHTTPClient unchanged.
        settings: Optional pre-built settings object exposing
            `.exchange.delta_base_url` (matching config.config.Settings'
            shape). Primarily for tests; production callers should omit
            this and let it default to config.config.get_settings().

    Returns:
        A DeltaHTTPClient configured with a validated demo base_url and
        a real DeltaAuth instance.

    Raises:
        exchange.exceptions.ConfigurationError: If DELTA_BASE_URL (from
            .env, via config.config) is not exactly the permitted
            demo/testnet URL, or if DELTA_API_KEY/DELTA_API_SECRET are
            missing (raised by DeltaAuth itself).
    """
    if settings is None:
        from config.config import get_settings

        settings = get_settings()

    raw_base_url = settings.exchange.delta_base_url
    validated_base_url = validate_demo_base_url(raw_base_url)

    # DeltaAuth reads DELTA_API_KEY / DELTA_API_SECRET from
    # config.config.get_settings() internally â€” not parameterized here,
    # by that module's own design. It raises ConfigurationError itself
    # if either credential is missing, which we deliberately do not
    # catch: a missing credential should fail startup just as hard as a
    # wrong base_url does.
    auth = DeltaAuth()

    return DeltaHTTPClient(base_url=validated_base_url, auth=auth, timeout=timeout)


__all__ = ["create_demo_http_client"]