"""Read-only end-to-end integration checks for the Exchange SDK."""

from __future__ import annotations

import asyncio
import os
import time
from collections.abc import Awaitable, Callable, Mapping
from typing import Any, TypeAlias

from config.config import get_settings
from exchange.account import AccountService
from exchange.auth import DeltaAuth
from exchange.candles import CandleService
from exchange.http_client import DeltaHTTPClient
from exchange.market_data import MarketData
from exchange.orderbook import OrderBookService
from exchange.orders import OrderService
from exchange.portfolio import PortfolioService
from exchange.symbols import SymbolService
from exchange.websocket import WebSocketService
from utils.logger import get_logger


AsyncOperation: TypeAlias = Callable[[], Awaitable[Any]]


def _display_result(
    name: str,
    passed: bool,
    duration: float,
    detail: str = "",
) -> None:
    """Display one integration check result.

    Args:
        name: Human-readable check name.
        passed: Whether the check succeeded.
        duration: Check duration in seconds.
        detail: Optional failure or informational detail.
    """
    status = "PASS" if passed else "FAIL"
    suffix = f" - {detail}" if detail else ""
    print(f"[{status}] {name} ({duration:.2f}s){suffix}")


async def _run_check(
    name: str,
    operation: AsyncOperation,
    logger: Any,
) -> tuple[bool, Any | None]:
    """Execute one check while isolating its failures.

    Args:
        name: Human-readable check name.
        operation: Asynchronous operation to execute.
        logger: Configured project logger.

    Returns:
        A tuple containing the success state and operation result.
    """
    started_at = time.perf_counter()

    try:
        result = await operation()
        _display_result(name, True, time.perf_counter() - started_at)
        logger.info("Integration check passed: {}", name)
        return True, result
    except Exception as exc:
        _display_result(name, False, time.perf_counter() - started_at, str(exc))
        logger.exception("Integration check failed: {}", name)
        return False, None


def _require_result(response: Any, name: str) -> Any:
    """Validate and extract a Delta API response result.

    Args:
        response: Raw response returned by an exchange service.
        name: Name of the operation being validated.

    Returns:
        The response result.

    Raises:
        ValueError: If the response envelope is invalid.
    """
    if not isinstance(response, Mapping) or "result" not in response:
        raise ValueError(f"{name} returned an invalid response envelope.")

    return response["result"]


async def _check_authentication(auth: DeltaAuth) -> Mapping[str, str]:
    """Verify that the authentication object produces required headers.

    Args:
        auth: Initialized DeltaAuth instance.

    Returns:
        Generated authentication headers.

    Raises:
        ValueError: If required headers are missing.
    """
    headers = auth.get_headers(
        method="GET",
        request_path="/v2/products",
    )
    required_headers = {"api-key", "timestamp", "signature"}

    if not required_headers.issubset(headers):
        raise ValueError("Authentication headers are incomplete.")

    return headers


async def _check_products(market_data: MarketData) -> list[Mapping[str, Any]]:
    """Fetch and validate the products endpoint.

    Args:
        market_data: Market data service.

    Returns:
        Raw product response objects.
    """
    result = _require_result(market_data.get_products(), "Products")

    if not isinstance(result, list):
        raise ValueError("Products result is not a list.")

    products = [item for item in result if isinstance(item, Mapping)]

    if len(products) != len(result):
        raise ValueError("Products result contains invalid items.")

    return products


async def _check_symbols(symbols: SymbolService) -> list[Any]:
    """Exercise symbol discovery operations.

    Args:
        symbols: Symbol service.

    Returns:
        All parsed products.
    """
    products = symbols.get_all_symbols()
    symbols.get_active_symbols()
    symbols.get_futures()
    symbols.get_options()
    symbols.get_spot_products()

    if products and products[0].symbol:
        first_symbol = products[0].symbol
        symbols.get_symbol(first_symbol)
        symbols.search_symbols(first_symbol[:3])

    return products


async def _check_ticker(market_data: MarketData, symbol: str) -> Any:
    """Fetch and validate a ticker response."""
    result = _require_result(market_data.get_ticker(symbol), "Ticker")

    if not isinstance(result, Mapping):
        raise ValueError("Ticker result is not an object.")

    return result


async def _check_candles(candles: CandleService, symbol: str) -> list[Any]:
    """Fetch historical and latest candle models."""
    result = candles.get_candles(symbol, resolution="1m", limit=5)
    candles.get_latest_candle(symbol, resolution="1m")
    return result


async def _check_orderbook(orderbook: OrderBookService, symbol: str) -> Any:
    """Fetch an order book and exercise derived market metrics."""
    result = orderbook.get_orderbook(symbol)
    orderbook.get_best_bid(symbol)
    orderbook.get_best_ask(symbol)
    orderbook.get_spread(symbol)
    orderbook.get_mid_price(symbol)
    return result


async def _check_websocket(symbol: str) -> None:
    """Connect to a public ticker stream and disconnect safely.

    Args:
        symbol: Trading symbol for the public ticker stream.
    """
    endpoint = os.getenv("DELTA_WS_URL", "wss://socket.delta.exchange")
    websocket = WebSocketService(endpoint)

    def on_ticker(message: Mapping[str, Any]) -> None:
        """Receive and intentionally discard a ticker message."""
        _ = message

    websocket.register_callback(WebSocketService.TICKER_CHANNEL, on_ticker)

    try:
        await asyncio.wait_for(websocket.connect(), timeout=15.0)
        await websocket.subscribe(
            WebSocketService.TICKER_CHANNEL,
            symbols=[symbol],
        )
        await asyncio.sleep(2.0)
        await websocket.unsubscribe(
            WebSocketService.TICKER_CHANNEL,
            symbols=[symbol],
        )
    finally:
        await websocket.disconnect()


async def _initialize_services(
    market_data: MarketData,
    account: AccountService,
    orders: OrderService,
    symbols: SymbolService,
    orderbook: OrderBookService,
    candles: CandleService,
    portfolio: PortfolioService,
) -> None:
    """Verify that all Exchange SDK service objects were initialized.

    Args:
        market_data: Market data service.
        account: Account service.
        orders: Order service.
        symbols: Symbol service.
        orderbook: Order book service.
        candles: Candle service.
        portfolio: Portfolio service.

    Raises:
        RuntimeError: If a service reference is missing.
    """
    services = (
        market_data,
        account,
        orders,
        symbols,
        orderbook,
        candles,
        portfolio,
    )

    if any(service is None for service in services):
        raise RuntimeError("One or more services failed to initialize.")


async def _run_demo() -> int:
    """Run all read-only Exchange SDK integration checks.

    Returns:
        Zero when all checks pass, otherwise one.
    """
    started_at = time.perf_counter()
    results: list[bool] = []

    print("=" * 72)
    print("AI Trading OS - Exchange SDK Integration Demo")
    print("=" * 72)

    try:
        settings = get_settings()
        logger = get_logger(__name__)
        logger.info("Loaded application configuration.")

        print(f"Environment: {settings.app.app_env}")
        print(f"Trading symbol: {settings.trading_scope.symbol}")
        print()

        auth: DeltaAuth | None = None

        async def authentication_check() -> Any:
            nonlocal auth
            auth = DeltaAuth()
            return await _check_authentication(auth)

        passed, _ = await _run_check(
            "Authentication",
            authentication_check,
            logger,
        )
        results.append(passed)

        client = DeltaHTTPClient(
            base_url=settings.exchange.delta_base_url,
            auth=auth,
        )
        market_data = MarketData(client)
        account = AccountService(client)
        orders = OrderService(client)
        symbols = SymbolService(market_data)
        orderbook = OrderBookService(market_data)
        candles = CandleService(market_data)
        portfolio = PortfolioService(account)

        passed, _ = await _run_check(
            "Service initialization",
            lambda: _initialize_services(
                market_data,
                account,
                orders,
                symbols,
                orderbook,
                candles,
                portfolio,
            ),
            logger,
        )
        results.append(passed)

        symbol = settings.trading_scope.symbol

        passed, product_data = await _run_check(
            "Products",
            lambda: _check_products(market_data),
            logger,
        )
        results.append(passed)

        passed, symbol_data = await _run_check(
            "Symbols",
            lambda: _check_symbols(symbols),
            logger,
        )
        results.append(passed)

        passed, _ = await _run_check(
            "Ticker",
            lambda: _check_ticker(market_data, symbol),
            logger,
        )
        results.append(passed)

        passed, _ = await _run_check(
            "Candles",
            lambda: _check_candles(candles, symbol),
            logger,
        )
        results.append(passed)

        passed, _ = await _run_check(
            "OrderBook",
            lambda: _check_orderbook(orderbook, symbol),
            logger,
        )
        results.append(passed)

        passed, _ = await _run_check(
            "Wallet",
            lambda: _run_account_call(account.get_wallet_balances),
            logger,
        )
        results.append(passed)

        passed, _ = await _run_check(
            "Positions",
            lambda: _run_account_call(account.get_positions),
            logger,
        )
        results.append(passed)

        passed, _ = await _run_check(
            "Portfolio",
            lambda: _run_account_call(portfolio.get_portfolio_summary),
            logger,
        )
        results.append(passed)

        passed, _ = await _run_check(
            "Orders - Open Orders",
            lambda: _run_account_call(orders.get_open_orders),
            logger,
        )
        results.append(passed)

        history_passed, history = await _run_check(
            "Orders - History",
            lambda: _run_account_call(
                lambda: orders.get_order_history(page_size=10)
            ),
            logger,
        )
        results.append(history_passed)

        async def get_known_order() -> Any:
            if not history:
                return None

            order_id = getattr(history[0], "id", None)
            if order_id is None:
                return None

            return orders.get_order(order_id)

        passed, _ = await _run_check(
            "Orders - Get Order",
            get_known_order,
            logger,
        )
        results.append(passed)

        passed, _ = await _run_check(
            "WebSocket connection",
            lambda: _check_websocket(symbol),
            logger,
        )
        results.append(passed)

        if product_data is not None and symbol_data is not None:
            logger.info(
                "Loaded {} raw products and {} parsed products.",
                len(product_data),
                len(symbol_data),
            )

    except Exception as exc:
        duration = time.perf_counter() - started_at
        _display_result("Demo setup", False, duration, str(exc))
        results.append(False)

        try:
            get_logger(__name__).exception("Unhandled integration demo failure.")
        except Exception:
            pass

    duration = time.perf_counter() - started_at
    passed_count = sum(results)
    failed_count = len(results) - passed_count

    print()
    print("=" * 72)
    print("Final Summary")
    print("=" * 72)
    print(f"Total checks : {len(results)}")
    print(f"Passed       : {passed_count}")
    print(f"Failed       : {failed_count}")
    print(f"Execution    : {duration:.2f}s")
    print("=" * 72)

    try:
        get_logger(__name__).info(
            "Integration demo completed: {} passed, {} failed in {:.2f}s.",
            passed_count,
            failed_count,
            duration,
        )
    except Exception:
        pass

    return 0 if failed_count == 0 else 1


async def _run_account_call(call: Callable[[], Any]) -> Any:
    """Run a synchronous service call from the async demo context.

    Args:
        call: Synchronous SDK operation.

    Returns:
        The operation result.
    """
    return call()


def main() -> None:
    """Run the integration demo without uncaught program errors."""
    try:
        exit_code = asyncio.run(_run_demo())
    except Exception as exc:
        print(f"[FAIL] Fatal demo error - {exc}")
        try:
            get_logger(__name__).exception("Fatal integration demo error.")
        except Exception:
            pass
        exit_code = 1

    raise SystemExit(exit_code)


if __name__ == "__main__":
    main()
