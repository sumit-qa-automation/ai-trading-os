"""A deliberate, persistent emergency halt for the paper-trading process."""

from pathlib import Path

from risk import KillSwitch


class FileKillSwitch:
    """Synchronize a KillSwitch with a local marker file.

    Create ``data/KILL_SWITCH`` to block every new order on the next loop.
    Delete it to resume monitoring. Existing Delta protective orders are not
    cancelled by this control.
    """

    def __init__(self, kill_switch: KillSwitch, path: str = "data/KILL_SWITCH") -> None:
        self.kill_switch = kill_switch
        self.path = Path(path)

    def refresh(self) -> bool:
        if self.path.exists():
            reason = self.path.read_text(encoding="utf-8").strip() or "File kill switch active"
            if not self.kill_switch.is_active:
                self.kill_switch.activate(reason)
        elif self.kill_switch.is_active:
            self.kill_switch.deactivate()
        return self.kill_switch.is_active
