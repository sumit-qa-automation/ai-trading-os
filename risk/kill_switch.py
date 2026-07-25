"""Kill switch: manual/automatic global trading halt.

Two things live here:
  - `KillSwitch`, a small stateful manager that other components (a
    monitoring process, a manual dashboard control, an emergency script)
    use to engage/disengage the halt. Its current state is what gets
    copied into AccountState.kill_switch_active for a given decision
    cycle — the Risk Engine itself never touches KillSwitch directly,
    it only ever reads the boolean already present on AccountState.
  - `KillSwitchCheck`, the RiskCheck that the Risk Engine actually runs.

Per the system's design principles, the Execution Engine independently
checks the kill switch again immediately before placing any order — this
check here is the Risk Engine's own gate, not a substitute for that.
"""

from datetime import datetime, timezone
from typing import Optional

from risk.base import RiskCheck
from risk.models import AccountState, RiskConfig, TradeRequest


class KillSwitch:
    """Simple stateful holder for the global trading halt flag.

    This class is intentionally minimal: it has no persistence, no
    network calls, and no automatic triggers. Whatever component decides
    *when* to trip the switch (a monitoring loop watching for anomalies,
    a manual dashboard button, an ops runbook script) calls `activate()`
    on an instance of this class; the resulting state is then read into
    each cycle's AccountState snapshot.
    """

    def __init__(self) -> None:
        self._active: bool = False
        self._reason: Optional[str] = None
        self._activated_at: Optional[datetime] = None

    @property
    def is_active(self) -> bool:
        """Whether the kill switch is currently engaged."""
        return self._active

    @property
    def reason(self) -> Optional[str]:
        """Human-readable reason the kill switch was last activated, if any."""
        return self._reason

    def activate(self, reason: str) -> None:
        """Engage the kill switch, halting all new trades.

        Args:
            reason: Human-readable explanation for why it was tripped.

        Raises:
            ValueError: If reason is empty.
        """
        if not isinstance(reason, str) or not reason.strip():
            raise ValueError("reason must be a non-empty string")
        self._active = True
        self._reason = reason
        self._activated_at = datetime.now(timezone.utc)

    def deactivate(self) -> None:
        """Disengage the kill switch, allowing new trades again."""
        self._active = False
        self._reason = None
        self._activated_at = None


class KillSwitchCheck(RiskCheck):
    """Blocks every trade outright while the kill switch is engaged.

    This check always runs first in the Risk Engine's pipeline: it is the
    cheapest possible check and, per the system's design principles, must
    have final say over whether any other risk logic even runs.
    """

    name = "KILL_SWITCH"

    def check(self, request: TradeRequest, account: AccountState, config: RiskConfig) -> Optional[str]:
        """Check whether the kill switch is currently engaged.

        Args:
            request: The proposed trade (unused directly, present for
                interface consistency).
            account: Current account snapshot, carrying the kill switch
                state for this cycle.
            config: Risk limits configuration (unused; present for
                interface consistency).

        Returns:
            None if the kill switch is not engaged, otherwise a rejection
            message.
        """
        if account.kill_switch_active:
            return "Kill switch is active; all new trades are blocked"
        return None