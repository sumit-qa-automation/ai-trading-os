from datetime import datetime, time, timezone

from paper_trading.schedule import is_within_trading_window


def test_ist_trading_window_is_inclusive_at_start_and_exclusive_at_end():
    assert is_within_trading_window(datetime(2026, 8, 10, 12, 30, tzinfo=timezone.utc), time(18), time(21))
    assert not is_within_trading_window(datetime(2026, 8, 10, 15, 30, tzinfo=timezone.utc), time(18), time(21))


def test_overnight_window_is_supported():
    assert is_within_trading_window(datetime(2026, 8, 10, 18, 30, tzinfo=timezone.utc), time(23), time(2))
