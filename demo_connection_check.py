"""Validate Delta India Demo connectivity without placing an order.

Add Delta *demo* API credentials to .env, then run:
    python demo_connection_check.py
"""

from exchange.account import AccountService
from exchange.delta_client_factory import create_demo_http_client
from exchange.delta_products import ProductResolver
from exchange.market_data import MarketData
from exchange.symbols import SymbolService


def main() -> None:
    client = create_demo_http_client()
    products = ProductResolver(SymbolService(MarketData(client))).resolve_all_allowed()
    balances = AccountService(client).get_wallet_balances()
    print("Delta India Demo connection verified.")
    print("Allowed futures:")
    for symbol, product in products.items():
        print(f"  {symbol}: product_id={product.product_id}, contract_value={product.product.contract_value}")
    print(f"Wallet balances returned: {len(balances)}")
    print("No order was placed.")


if __name__ == "__main__":
    main()