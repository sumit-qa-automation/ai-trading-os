from exchange.exceptions import (
    DeltaExchangeError,
    APIError,
    AuthenticationError,
)


def test_exception_inheritance():
    assert issubclass(APIError, DeltaExchangeError)
    assert issubclass(AuthenticationError, DeltaExchangeError)


def test_raise_api_error():
    try:
        raise APIError("Test Error")
    except DeltaExchangeError as e:
        assert str(e) == "Test Error"