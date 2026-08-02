"""Dashboard layer.

Presentation-only: reads Portfolio state and renders it via Streamlit
metrics, Plotly charts, and downloadable Markdown reports. Nothing in
this package writes back into Risk, Execution, or Portfolio — it has no
authority over trading decisions, same as the Agents layer.

metrics.py and reports.py use only the standard library plus this
system's own modules and are fully unit-testable offline. charts.py and
live_dashboard.py require `plotly` and `streamlit` respectively — they
are deliberately NOT imported here at package level, so
`from dashboard import ...` still works for callers who only need
metrics/reports and don't have those two extra dependencies installed.
"""

from dashboard.metrics import (
    DashboardSnapshot,
    build_dashboard_snapshot,
    format_currency,
    format_pct,
    format_ratio,
    positions_to_display_rows,
    snapshot_to_display_rows,
)

from dashboard.reports import generate_daily_summary_report, generate_trade_log_report, save_report

__all__ = [
    "DashboardSnapshot",
    "build_dashboard_snapshot",
    "format_currency",
    "format_pct",
    "format_ratio",
    "positions_to_display_rows",
    "snapshot_to_display_rows",
    "generate_daily_summary_report",
    "generate_trade_log_report",
    "save_report",
]