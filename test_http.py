"""
Test Delta Exchange HTTP Client
"""

from config.config import get_settings
from exchange.auth import DeltaAuth
from exchange.http_client import DeltaHTTPClient

settings = get_settings()

print("=" * 60)
print("AI Trading OS - Delta HTTP Client Test")
print("=" * 60)

print(f"Base URL : {settings.exchange.delta_base_url}")

auth = DeltaAuth()

client = DeltaHTTPClient(
    base_url=settings.exchange.delta_base_url,
    auth=auth,
)

try:
    print("\nFetching products...\n")

    response = client.get("/v2/products")

    print("SUCCESS")

    products = response["result"]

    print(f"\nTotal Products: {len(products)}\n")

    for product in products[:10]:
        print(
            f"{product['symbol']:20} "
            f"{product['contract_type']:20} "
            f"{product['state']}"
        )

except Exception as e:
    print("\nFAILED")
    print(type(e).__name__)
    print(e)