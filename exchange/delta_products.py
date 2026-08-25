"""
exchange/delta_products.py
============================

Dynamic product resolution and symbol allowlist for Delta Exchange demo
trading.

Per project safety requirements:
- Only BTCUSD and ETHUSD are ever tradeable through this system.
- Product IDs are NEVER hardcoded — always resolved live via
  exchange.symbols.SymbolService (GET /v2/products), since product IDs
  can differ between environments (demo vs prod) and can change over
  time even within one environment.

This module reuses exchange.symbols.SymbolService and exchange.models.
Product exactly as they are; it adds no new HTTP logic of its own.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Dict, Optional

from exchange.exceptions import ValidationError
from exchange.models import Product
from exchange.symbols import SymbolService

# The ONLY symbols this system is permitted to trade. Case-normalized to
# uppercase — see ProductResolver._normalize_symbol().
ALLOWED_SYMBOLS: frozenset = frozenset({"BTCUSD", "ETHUSD"})


@dataclass(frozen=True, slots=True)
class ResolvedProduct:
    """An allowlisted symbol, resolved to a live Delta product.

    Attributes:
        symbol: The normalized (uppercase) symbol, e.g. "BTCUSD".
        product_id: Delta's live numeric product identifier for this
            symbol, resolved dynamically — never hardcoded.
        product: The full Product model, for callers that need
            contract_value/lot_size/tick_size (e.g. order sizing).
    """

    symbol: str
    product_id: int
    product: Product


class ProductResolver:
    """Resolves allowlisted symbols to live Delta product IDs, with caching.

    Caching exists purely to avoid re-fetching all products on every
    single order — call resolve(force_refresh=True) if you specifically
    need to bypass a stale cache (e.g. after a long-running process
    suspects Delta's product configuration changed).
    """

    def __init__(self, symbol_service: SymbolService) -> None:
        """Initialize the resolver.

        Args:
            symbol_service: Existing SymbolService instance to resolve
                products through.
        """
        self._symbol_service = symbol_service
        self._cache: Dict[str, ResolvedProduct] = {}

    @staticmethod
    def _normalize_symbol(symbol: str) -> str:
        """Validate and uppercase a symbol string.

        Args:
            symbol: Symbol to normalize.

        Returns:
            The stripped, uppercased symbol.

        Raises:
            ValidationError: If symbol is not a non-empty string.
        """
        if not isinstance(symbol, str) or not symbol.strip():
            raise ValidationError("symbol must be a non-empty string")
        return symbol.strip().upper()

    @staticmethod
    def _check_allowlist(normalized_symbol: str) -> None:
        """Raise if a normalized symbol is not on the allowlist.

        Args:
            normalized_symbol: Already-normalized (uppercase) symbol.

        Raises:
            ValidationError: If the symbol is not in ALLOWED_SYMBOLS.
        """
        if normalized_symbol not in ALLOWED_SYMBOLS:
            raise ValidationError(
                f"symbol '{normalized_symbol}' is not permitted for trading. "
                f"Only {sorted(ALLOWED_SYMBOLS)} may be traded through this system."
            )

    def is_allowed(self, symbol: str) -> bool:
        """Check whether a symbol is on the allowlist, without raising.

        Args:
            symbol: Symbol to check, any case.

        Returns:
            True if the symbol (case-insensitively) is allowed, False
            otherwise — including if symbol is empty or not a string.
        """
        try:
            normalized = self._normalize_symbol(symbol)
        except ValidationError:
            return False
        return normalized in ALLOWED_SYMBOLS

    def resolve(self, symbol: str, force_refresh: bool = False) -> ResolvedProduct:
        """Resolve an allowlisted symbol to its live Delta product_id.

        Args:
            symbol: Symbol to resolve, e.g. "BTCUSD" or "btcusd"
                (case-insensitive).
            force_refresh: If True, bypass the cache and re-fetch product
                data from Delta.

        Returns:
            A ResolvedProduct.

        Raises:
            ValidationError: If symbol is empty/invalid, is not on the
                allowlist, or is on the allowlist but was not found on
                Delta (e.g. not listed on this environment), or Delta
                returned a product with no numeric id.
            exchange.exceptions.APIError: If Delta's product data has an
                invalid structure.
        """
        normalized = self._normalize_symbol(symbol)
        self._check_allowlist(normalized)

        if not force_refresh and normalized in self._cache:
            return self._cache[normalized]

        product = self._symbol_service.get_symbol(normalized)
        if product is None:
            raise ValidationError(
                f"symbol '{normalized}' is on the allowlist but was not found on Delta "
                f"Exchange (checked via GET /v2/products). It may not be listed on this "
                f"environment, or the symbol string may not match Delta's exact naming."
            )
        if product.id is None:
            raise ValidationError(
                f"Delta returned a product for '{normalized}' with no numeric product id; "
                f"cannot place orders against it."
            )

        resolved = ResolvedProduct(symbol=normalized, product_id=product.id, product=product)
        self._cache[normalized] = resolved
        return resolved

    def resolve_all_allowed(self, force_refresh: bool = False) -> Dict[str, ResolvedProduct]:
        """Resolve every allowlisted symbol at once, e.g. at startup.

        Args:
            force_refresh: If True, bypass the cache for every symbol.

        Returns:
            A mapping of symbol -> ResolvedProduct for every symbol in
            ALLOWED_SYMBOLS.

        Raises:
            ValidationError: If any allowlisted symbol cannot be found on
                Delta (propagated from resolve()).
        """
        return {
            symbol: self.resolve(symbol, force_refresh=force_refresh)
            for symbol in sorted(ALLOWED_SYMBOLS)
        }

    def get_cached(self, symbol: str) -> Optional[ResolvedProduct]:
        """Look up an already-resolved product without triggering a fetch.

        Args:
            symbol: Symbol to look up, any case.

        Returns:
            The cached ResolvedProduct, or None if not yet resolved (or
            not allowed — an unresolvable symbol is never cached).
        """
        try:
            normalized = self._normalize_symbol(symbol)
        except ValidationError:
            return None
        return self._cache.get(normalized)


__all__ = ["ALLOWED_SYMBOLS", "ResolvedProduct", "ProductResolver"]