"""Portfolio aggregation operations for Delta Exchange accounts."""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal

from exchange.account import AccountService
from exchange.models import Position, WalletBalance


@dataclass(frozen=True, slots=True)
class PortfolioSummary:
    """Aggregated account balances and open-position metrics."""

    wallet_balances: tuple[WalletBalance, ...]
    positions: tuple[Position, ...]
    total_equity: Decimal
    total_margin: Decimal
    total_unrealized_pnl: Decimal


class PortfolioService:
    """Provide read-only portfolio aggregation for an account."""

    def __init__(self, account: AccountService) -> None:
        """Initialize the portfolio service.

        Args:
            account: Existing account service used to retrieve wallet balances
                and open positions.
        """
        self._account = account

    @staticmethod
    def _sum_values(values: list[Decimal | None]) -> Decimal:
        """Sum optional Decimal values while treating missing values as zero.

        Args:
            values: Decimal values to aggregate.

        Returns:
            The aggregate Decimal total.
        """
        return sum(
            (value for value in values if value is not None),
            Decimal("0"),
        )

    def _load_account_data(
        self,
    ) -> tuple[tuple[WalletBalance, ...], tuple[Position, ...]]:
        """Load wallet balances and open positions once.

        Returns:
            A tuple containing immutable wallet-balance and position
            collections.
        """
        balances = tuple(self._account.get_wallet_balances())
        positions = tuple(self._account.get_positions())
        return balances, positions

    @staticmethod
    def _calculate_total_equity(
        balances: tuple[WalletBalance, ...],
    ) -> Decimal:
        """Calculate total wallet equity from account balances.

        Args:
            balances: Wallet balances to aggregate.

        Returns:
            The total balance across all wallet assets.
        """
        return PortfolioService._sum_values(
            [balance.balance for balance in balances]
        )

    @staticmethod
    def _calculate_total_margin(
        positions: tuple[Position, ...],
    ) -> Decimal:
        """Calculate total margin committed to open positions.

        Args:
            positions: Open positions to aggregate.

        Returns:
            The total reported position margin.
        """
        return PortfolioService._sum_values(
            [position.margin for position in positions]
        )

    @staticmethod
    def _calculate_total_unrealized_pnl(
        positions: tuple[Position, ...],
    ) -> Decimal:
        """Calculate total unrealized PnL across open positions.

        Args:
            positions: Open positions to aggregate.

        Returns:
            The total reported unrealized PnL.
        """
        return PortfolioService._sum_values(
            [position.unrealized_pnl for position in positions]
        )

    def get_portfolio_summary(self) -> PortfolioSummary:
        """Return an aggregated snapshot of the account portfolio.

        Returns:
            A PortfolioSummary containing wallet balances, open positions,
            total equity, total margin, and total unrealized PnL.
        """
        balances, positions = self._load_account_data()

        return PortfolioSummary(
            wallet_balances=balances,
            positions=positions,
            total_equity=self._calculate_total_equity(balances),
            total_margin=self._calculate_total_margin(positions),
            total_unrealized_pnl=self._calculate_total_unrealized_pnl(
                positions
            ),
        )

    def get_total_equity(self) -> Decimal:
        """Return total wallet equity across all account assets.

        Returns:
            Total wallet balance as a Decimal.
        """
        balances, _ = self._load_account_data()
        return self._calculate_total_equity(balances)

    def get_total_margin(self) -> Decimal:
        """Return total margin reported for open positions.

        Returns:
            Total open-position margin as a Decimal.
        """
        _, positions = self._load_account_data()
        return self._calculate_total_margin(positions)

    def get_total_unrealized_pnl(self) -> Decimal:
        """Return total unrealized PnL across open positions.

        Returns:
            Total unrealized position PnL as a Decimal.
        """
        _, positions = self._load_account_data()
        return self._calculate_total_unrealized_pnl(positions)


__all__ = ["PortfolioService", "PortfolioSummary"]
