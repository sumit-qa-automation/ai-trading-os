"""
exchange/exceptions.py
======================

Custom exception hierarchy for the Exchange Layer.

Every exception raised inside the exchange package should inherit from
DeltaExchangeError so callers can catch either specific failures or
handle all exchange-related errors together.
"""


class DeltaExchangeError(Exception):
    """Base exception for all Exchange Layer errors."""


class ConfigurationError(DeltaExchangeError):
    """Raised when exchange configuration is invalid."""


class AuthenticationError(DeltaExchangeError):
    """Raised when API authentication fails."""


class AuthorizationError(DeltaExchangeError):
    """Raised when the API key lacks required permissions."""


class ConnectionError(DeltaExchangeError):
    """Raised when the exchange cannot be reached."""


class TimeoutError(DeltaExchangeError):
    """Raised when a request exceeds the configured timeout."""


class RateLimitError(DeltaExchangeError):
    """Raised when the API rate limit has been exceeded."""


class APIError(DeltaExchangeError):
    """Raised when the exchange returns an unexpected error."""


class ValidationError(DeltaExchangeError):
    """Raised when invalid request data is supplied."""


class OrderError(DeltaExchangeError):
    """Raised when order placement or modification fails."""


class MarketDataError(DeltaExchangeError):
    """Raised when market data cannot be retrieved."""


class AccountError(DeltaExchangeError):
    """Raised when account information cannot be retrieved."""