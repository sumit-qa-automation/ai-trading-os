"""Order request validation.

OrderRequest's own __post_init__ only enforces basic types and "positive
if provided" — it has no idea which order types require which fields.
That order-type-specific validation lives here as a pure function, kept
separate so it can be run again defensively right before submission
(e.g. after a request has passed through several hands) without coupling
OrderRequest's construction to it.
"""

from execution.models import OrderRequest, OrderType

_PRICE_REQUIRED_TYPES = frozenset({OrderType.LIMIT, OrderType.STOP_LIMIT, OrderType.TAKE_PROFIT_LIMIT})
_STOP_PRICE_REQUIRED_TYPES = frozenset(
    {OrderType.STOP_MARKET, OrderType.STOP_LIMIT, OrderType.TAKE_PROFIT_MARKET, OrderType.TAKE_PROFIT_LIMIT}
)

_MAX_QUANTITY = 1_000_000_000  # sanity ceiling; catches unit/decimal errors upstream


def validate_order_request(request: OrderRequest) -> OrderRequest:
    """Validate that an OrderRequest is internally consistent for its order type.

    Args:
        request: The order request to validate.

    Returns:
        The same request, unchanged, if valid.

    Raises:
        TypeError: If request is not an OrderRequest.
        ValueError: If a required field for this order_type is missing,
            or quantity exceeds a sane ceiling.
    """
    if not isinstance(request, OrderRequest):
        raise TypeError(f"request must be an OrderRequest, got {type(request)!r}")

    if request.order_type in _PRICE_REQUIRED_TYPES and request.price is None:
        raise ValueError(f"price is required for order_type {request.order_type}")

    if request.order_type in _STOP_PRICE_REQUIRED_TYPES and request.stop_price is None:
        raise ValueError(f"stop_price is required for order_type {request.order_type}")

    if request.order_type == OrderType.MARKET and request.price is not None:
        raise ValueError("price must not be set for a MARKET order")

    if request.quantity > _MAX_QUANTITY:
        raise ValueError(
            f"quantity ({request.quantity}) exceeds sane ceiling ({_MAX_QUANTITY}); "
            "check for a unit or decimal error"
        )

    return request