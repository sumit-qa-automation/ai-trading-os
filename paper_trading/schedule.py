"""Trading-window and polling helpers for the paper-trading runner."""

from datetime import datetime, time
from zoneinfo import ZoneInfo


def is_within_trading_window(
    now: datetime, start: time, end: time, timezone_name: str = "Asia/Kolkata"
) -> bool:
    """Return whether ``now`` falls in the configured daily trading window.

    A window whose end is earlier than its start is treated as crossing
    midnight; equal start/end is rejected because it is ambiguous.
    """
    if start == end:
        raise ValueError("trading start and end times must differ")
    local_time = now.astimezone(ZoneInfo(timezone_name)).timetz().replace(tzinfo=None)
    if start < end:
        return start <= local_time < end
    return local_time >= start or local_time < end
