import re
import time

import pytest

from exchange.auth import DeltaAuth
from exchange.exceptions import ConfigurationError


def test_auth_object_creation():
    """
    DeltaAuth should initialize successfully
    when API credentials are present.
    """
    auth = DeltaAuth()

    assert auth.api_key != ""
    assert auth.api_secret != ""


def test_timestamp_is_numeric():
    """
    Timestamp should be a numeric Unix timestamp.
    """
    timestamp = DeltaAuth.get_timestamp()

    assert timestamp.isdigit()
    assert len(timestamp) >= 10


def test_timestamp_changes():
    """
    Timestamp should change over time.
    """
    ts1 = DeltaAuth.get_timestamp()

    time.sleep(1)

    ts2 = DeltaAuth.get_timestamp()

    assert ts1 != ts2


def test_signature_is_hex():
    """
    Signature should be a 64-character hexadecimal string.
    """
    auth = DeltaAuth()

    signature = auth.create_signature(
        method="GET",
        request_path="/v2/products",
        timestamp="1720000000",
    )

    assert len(signature) == 64

    assert re.fullmatch(r"[a-f0-9]{64}", signature)


def test_signature_is_deterministic():
    """
    Same inputs must generate identical signatures.
    """
    auth = DeltaAuth()

    sig1 = auth.create_signature(
        method="GET",
        request_path="/v2/products",
        timestamp="1720000000",
    )

    sig2 = auth.create_signature(
        method="GET",
        request_path="/v2/products",
        timestamp="1720000000",
    )

    assert sig1 == sig2


def test_signature_changes_when_timestamp_changes():
    """
    Different timestamps should generate different signatures.
    """
    auth = DeltaAuth()

    sig1 = auth.create_signature(
        method="GET",
        request_path="/v2/products",
        timestamp="1720000000",
    )

    sig2 = auth.create_signature(
        method="GET",
        request_path="/v2/products",
        timestamp="1720000001",
    )

    assert sig1 != sig2


def test_get_headers():
    """
    Verify required authentication headers exist.
    """
    auth = DeltaAuth()

    headers = auth.get_headers(
        method="GET",
        request_path="/v2/products",
    )

    assert "api-key" in headers
    assert "signature" in headers
    assert "timestamp" in headers
    assert "Content-Type" in headers
    assert "Accept" in headers

    assert headers["Content-Type"] == "application/json"
    assert headers["Accept"] == "application/json"


def test_missing_api_key(monkeypatch):
    """
    Missing API key should raise ConfigurationError.
    """

    class DummyExchange:
        delta_api_key = ""
        delta_api_secret = "secret"

    class DummySettings:
        exchange = DummyExchange()

    monkeypatch.setattr(
        "exchange.auth.get_settings",
        lambda: DummySettings(),
    )

    with pytest.raises(ConfigurationError):
        DeltaAuth()


def test_missing_api_secret(monkeypatch):
    """
    Missing API secret should raise ConfigurationError.
    """

    class DummyExchange:
        delta_api_key = "apikey"
        delta_api_secret = ""

    class DummySettings:
        exchange = DummyExchange()

    monkeypatch.setattr(
        "exchange.auth.get_settings",
        lambda: DummySettings(),
    )

    with pytest.raises(ConfigurationError):
        DeltaAuth()