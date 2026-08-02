"""Small JSONL event store; each line is an independent audit record."""

import json
from datetime import datetime
from enum import Enum
from pathlib import Path
from typing import Any, Iterable, List, Optional

from analytics.models import AnalyticsEvent


class EventStore:
    """Append and retrieve analytics events from a JSON Lines file."""

    def __init__(self, path: str | Path) -> None:
        self.path = Path(path)

    def append(self, event: AnalyticsEvent) -> AnalyticsEvent:
        """Persist one event atomically as a single JSONL line."""
        if not isinstance(event, AnalyticsEvent):
            raise TypeError("event must be an AnalyticsEvent")
        self.path.parent.mkdir(parents=True, exist_ok=True)
        row = {"event_type": event.event_type, "timestamp": event.timestamp.isoformat(), "payload": event.payload}
        with self.path.open("a", encoding="utf-8", newline="\n") as handle:
            handle.write(json.dumps(row, default=self._json_default, separators=(",", ":")) + "\n")
        return event

    def read(self, event_type: Optional[str] = None) -> List[AnalyticsEvent]:
        """Read all valid events, optionally restricted to one event type."""
        if event_type is not None and (not isinstance(event_type, str) or not event_type.strip()):
            raise ValueError("event_type must be a non-empty string when provided")
        if not self.path.exists():
            return []
        events = []
        with self.path.open("r", encoding="utf-8") as handle:
            for line_number, line in enumerate(handle, start=1):
                if not line.strip():
                    continue
                try:
                    row = json.loads(line)
                    event = AnalyticsEvent(
                        event_type=row["event_type"], payload=row["payload"], timestamp=datetime.fromisoformat(row["timestamp"])
                    )
                except (KeyError, TypeError, ValueError, json.JSONDecodeError) as exc:
                    raise ValueError(f"invalid analytics event at line {line_number}") from exc
                if event_type is None or event.event_type == event_type:
                    events.append(event)
        return events

    def append_many(self, events: Iterable[AnalyticsEvent]) -> None:
        for event in events:
            self.append(event)

    @staticmethod
    def _json_default(value: Any) -> Any:
        if isinstance(value, datetime):
            return value.isoformat()
        if isinstance(value, Enum):
            return value.value
        raise TypeError(f"not JSON serializable: {type(value)!r}")
