"""Read-only Delta Demo account state for risk reconciliation."""

from dataclasses import dataclass
from datetime import date, datetime
from zoneinfo import ZoneInfo

from exchange.account import AccountService
from exchange.delta_products import ProductResolver
from risk.models import AccountState


@dataclass(frozen=True)
class DeltaAccountSnapshot:
    equity: float
    open_trade_count: int
    current_exposure: float


class DeltaAccountStateProvider:
    """Build a Risk ``AccountState`` from the authenticated Demo account.

    Delta India futures balances are USD-denominated. The provider fails if a
    positive USD wallet balance is unavailable rather than silently sizing
    orders from a guessed account value.
    """

    def __init__(self, account: AccountService, products: ProductResolver) -> None:
        self.account = account
        self.products = products
        self._peak_equity: float | None = None
        self._daily_start_equity: float | None = None
        self._daily_start_date: date | None = None

    def snapshot(self) -> tuple[AccountState, DeltaAccountSnapshot]:
        balances = self.account.get_wallet_balances()
        equity = sum(
            float(balance.wallet_balance or balance.balance or 0)
            for balance in balances
            if (balance.asset_symbol or "").upper() == "USD"
        )
        if equity <= 0:
            raise ValueError("Delta Demo account has no positive USD wallet balance; refusing to size a trade")
        positions = [position for position in self.account.get_positions() if position.size and position.size != 0]
        exposure = 0.0
        for position in positions:
            if not position.product_symbol or position.mark_price is None:
                continue
            product = self.products.resolve(position.product_symbol).product
            if product.contract_value is not None:
                exposure += abs(float(position.size * product.contract_value * position.mark_price))
        self._peak_equity = max(self._peak_equity or equity, equity)
        ist_today = datetime.now(ZoneInfo("Asia/Kolkata")).date()
        if self._daily_start_equity is None or self._daily_start_date != ist_today:
            self._daily_start_equity = equity
            self._daily_start_date = ist_today
        # Delta's position endpoint exposes current state, not a complete
        # realized-P&L ledger for closed trades. Until the fills ledger is
        # integrated, use the whole intraday equity decline as loss. That is
        # intentionally stricter than realized-only loss and cannot bypass
        # the daily-loss gate with an unrealized losing position.
        daily_loss_floor = min(0.0, equity - self._daily_start_equity)
        snapshot = DeltaAccountSnapshot(equity, len(positions), exposure)
        return AccountState(
            equity=equity, peak_equity=self._peak_equity,
            daily_starting_equity=self._daily_start_equity, daily_realized_pnl=daily_loss_floor,
            open_trade_count=snapshot.open_trade_count, current_exposure=snapshot.current_exposure,
            kill_switch_active=False,
        ), snapshot
