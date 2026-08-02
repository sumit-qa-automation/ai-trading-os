"""Portable CSV exports from the analytics journal."""

import csv
from pathlib import Path

from analytics.event_store import EventStore


def export_events_csv(store: EventStore, destination: str | Path) -> Path:
    """Export heterogeneous events with their JSON payload preserved in one column."""
    destination = Path(destination)
    destination.parent.mkdir(parents=True, exist_ok=True)
    events = store.read()
    with destination.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=["timestamp", "event_type", "payload"])
        writer.writeheader()
        for event in events:
            writer.writerow({"timestamp": event.timestamp.isoformat(), "event_type": event.event_type, "payload": str(event.payload)})
    return destination
