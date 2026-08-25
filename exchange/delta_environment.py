"""
exchange/delta_environment.py
==============================

Fail-closed guard for which Delta Exchange base URL this system is
allowed to talk to.

This module has exactly one job: make it structurally impossible for
this system to send a request to a production Delta Exchange endpoint
while it believes it is in demo mode. It does not read from config.config
or any other settings source — it validates whatever base_url string it
is handed, from wherever that string came from, against an explicit
allowlist. This is deliberate: a bug or misconfiguration elsewhere in the
settings/config layer must not be able to silently widen what this system
is allowed to connect to.

Per the project's safety requirement: if demo mode, ONLY the testnet URL
is permitted. If anything that looks like a production URL is detected,
raise immediately — do not warn, do not fall back, do not proceed.
"""

from __future__ import annotations

from urllib.parse import urlparse

from exchange.exceptions import ConfigurationError

# The ONLY base URL this system is permitted to use for demo/testnet
# trading. Exact match required — see validate_demo_base_url().
DEMO_BASE_URL: str = "https://cdn-ind.testnet.deltaex.org"

# Known production Delta Exchange hosts. Used only to produce a clearer
# error message when a caller accidentally supplies one of these — the
# actual safety check is the allowlist match against DEMO_BASE_URL, NOT
# this blocklist, so an unrecognized non-demo URL is rejected regardless
# of whether it appears here.
_KNOWN_PRODUCTION_HOSTS: frozenset[str] = frozenset(
    {
        "api.delta.exchange",
        "cdn-ind.delta.exchange",
        "www.delta.exchange",
    }
)


def validate_demo_base_url(base_url: str) -> str:
    """Validate that a base URL is exactly the permitted demo/testnet URL.

    This is an allowlist check, not a blocklist check: the URL must
    match DEMO_BASE_URL exactly. Anything else is rejected, including
    URLs that merely "look like" testnet URLs (e.g. a typo'd domain) —
    fail closed means only the one known-good value is ever accepted.

    Args:
        base_url: The base URL to validate.

    Returns:
        The validated base_url, unchanged, on success.

    Raises:
        ConfigurationError: If base_url is empty, is not a well-formed
            URL, matches a known production host, or does not exactly
            equal DEMO_BASE_URL.
    """
    if not isinstance(base_url, str) or not base_url.strip():
        raise ConfigurationError(
            "base_url must be a non-empty string; refusing to connect with no URL configured."
        )

    normalized = base_url.strip().rstrip("/")

    parsed = urlparse(normalized)
    if not parsed.scheme or not parsed.netloc:
        raise ConfigurationError(
            f"base_url {base_url!r} is not a well-formed URL; refusing to connect."
        )

    if parsed.scheme != "https":
        raise ConfigurationError(
            f"base_url {base_url!r} does not use https; refusing to connect over an insecure scheme."
        )

    host = parsed.netloc.lower()
    if host in _KNOWN_PRODUCTION_HOSTS:
        raise ConfigurationError(
            f"base_url {base_url!r} is a KNOWN DELTA EXCHANGE PRODUCTION HOST. "
            f"This system is configured for demo/testnet trading only. "
            f"Refusing to connect to production under any circumstances."
        )

    if normalized != DEMO_BASE_URL:
        raise ConfigurationError(
            f"base_url {base_url!r} is not the permitted demo/testnet URL. "
            f"Only {DEMO_BASE_URL!r} is allowed. Refusing to connect."
        )

    return normalized


def get_demo_base_url() -> str:
    """Return the one permitted demo/testnet base URL.

    Prefer this over hardcoding DEMO_BASE_URL at call sites, so every
    caller goes through the same, single source of truth.

    Returns:
        The demo/testnet base URL.
    """
    return DEMO_BASE_URL


__all__ = ["DEMO_BASE_URL", "validate_demo_base_url", "get_demo_base_url"]