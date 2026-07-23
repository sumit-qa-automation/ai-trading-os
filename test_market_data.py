from config.config import get_settings
from exchange.auth import DeltaAuth
from exchange.http_client import DeltaHTTPClient
from exchange.market_data import MarketData

settings = get_settings()

client = DeltaHTTPClient(
    base_url=settings.exchange.delta_base_url,
    auth=DeltaAuth(),
)

market = MarketData(client)

print("=" * 60)
print("Testing MarketData")
print("=" * 60)

print("\nLoading products...\n")

products = market.get_products()["result"]

print(f"Products Found : {len(products)}")

print("\nFirst 5 Products\n")

for p in products[:5]:
    print(
        f"{p['symbol']:20}"
        f"{p['contract_type']:20}"
        f"{p['state']}"
    )