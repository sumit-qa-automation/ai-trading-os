"""AI interaction logging.

Records full detail (unlike ai_memory.py's compact summaries) of every
AI call made — prompt hash, model, token usage, latency, and a summary —
for audit and cost-tracking purposes. Pure in-memory bookkeeping in this
module; wiring these entries to persistent storage (files/DB) is a
concern for Phase 12 (Logging & Analytics), not this module.
"""

from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Dict, List, Optional


@dataclass(frozen=True)
class AILogEntry:
    """A full record of one AI call.

    Attributes:
        timestamp: UTC timestamp the call completed.
        category: What kind of call this was (e.g. "strategy_advice",
            "risk_advice").
        prompt_hash: Hash of the prompt sent, from prompt_hash.py.
        model: Model identifier that handled this call.
        input_tokens: Input token count, if known.
        output_tokens: Output token count, if known.
        latency_ms: Wall-clock time the call took, if measured.
        summary: Short human-readable summary of the outcome.
    """

    timestamp: datetime
    category: str
    prompt_hash: str
    model: str
    input_tokens: Optional[int]
    output_tokens: Optional[int]
    latency_ms: Optional[float]
    summary: str

    def __post_init__(self) -> None:
        if not isinstance(self.timestamp, datetime):
            raise TypeError("timestamp must be a datetime instance")
        if not isinstance(self.category, str) or not self.category.strip():
            raise ValueError("category must be a non-empty string")
        if not isinstance(self.prompt_hash, str) or not self.prompt_hash.strip():
            raise ValueError("prompt_hash must be a non-empty string")
        if not isinstance(self.model, str) or not self.model.strip():
            raise ValueError("model must be a non-empty string")
        if not isinstance(self.summary, str) or not self.summary.strip():
            raise ValueError("summary must be a non-empty string")


class AILogger:
    """Accumulates AILogEntry records in memory for the current process."""

    def __init__(self) -> None:
        self._entries: List[AILogEntry] = []

    def log(
        self,
        category: str,
        prompt_hash: str,
        model: str,
        summary: str,
        input_tokens: Optional[int] = None,
        output_tokens: Optional[int] = None,
        latency_ms: Optional[float] = None,
    ) -> AILogEntry:
        """Record one AI call.

        Args:
            category: What kind of call this was.
            prompt_hash: Hash of the prompt sent.
            model: Model identifier that handled this call.
            summary: Short human-readable summary of the outcome.
            input_tokens: Input token count, if known.
            output_tokens: Output token count, if known.
            latency_ms: Wall-clock time the call took, if measured.

        Returns:
            The created AILogEntry.
        """
        entry = AILogEntry(
            timestamp=datetime.now(timezone.utc),
            category=category,
            prompt_hash=prompt_hash,
            model=model,
            input_tokens=input_tokens,
            output_tokens=output_tokens,
            latency_ms=latency_ms,
            summary=summary,
        )
        self._entries.append(entry)
        return entry

    def get_entries(self, category: Optional[str] = None) -> List[AILogEntry]:
        """Retrieve logged entries, oldest first.

        Args:
            category: If provided, restrict to entries of this category.

        Returns:
            A list of AILogEntry objects.
        """
        if category is None:
            return list(self._entries)
        return [e for e in self._entries if e.category == category]

    def get_total_tokens(self) -> Dict[str, int]:
        """Sum input/output tokens across all logged entries.

        Returns:
            A dict with keys "input_tokens" and "output_tokens". Entries
            with a None token count contribute 0 to that side of the sum.
        """
        return {
            "input_tokens": sum(e.input_tokens or 0 for e in self._entries),
            "output_tokens": sum(e.output_tokens or 0 for e in self._entries),
        }

    def get_call_count(self, category: Optional[str] = None) -> int:
        """Count logged calls.

        Args:
            category: If provided, restrict the count to this category.

        Returns:
            The number of matching entries.
        """
        return len(self.get_entries(category))