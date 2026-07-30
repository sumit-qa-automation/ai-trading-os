"""Short-term AI interaction memory.

Stores compact summaries (NOT full prompt/response text) of recent AI
interactions, so subsequent prompts can reference recent context without
re-sending entire conversation history every call. Pure in-memory
bookkeeping — no I/O, no persistence. Follows the same pattern as
execution.order_manager.OrderManager / portfolio.positions.PositionManager.
"""

from dataclasses import dataclass
from datetime import datetime, timezone
from typing import List, Optional


@dataclass(frozen=True)
class AIMemoryEntry:
    """A single compact record of one AI interaction.

    Attributes:
        timestamp: UTC timestamp the interaction occurred.
        category: What kind of interaction this was (e.g.
            "strategy_advice", "risk_advice").
        prompt_hash: Hash of the prompt that produced this entry, for
            cross-referencing with ai_logger.py's full log.
        summary: A short human-readable summary of what was asked/said —
            deliberately NOT the full prompt or response text, to keep
            memory context compact across many calls.
    """

    timestamp: datetime
    category: str
    prompt_hash: str
    summary: str

    def __post_init__(self) -> None:
        if not isinstance(self.timestamp, datetime):
            raise TypeError("timestamp must be a datetime instance")
        if not isinstance(self.category, str) or not self.category.strip():
            raise ValueError("category must be a non-empty string")
        if not isinstance(self.prompt_hash, str) or not self.prompt_hash.strip():
            raise ValueError("prompt_hash must be a non-empty string")
        if not isinstance(self.summary, str) or not self.summary.strip():
            raise ValueError("summary must be a non-empty string")


class AIMemory:
    """Tracks a bounded window of recent AI interactions, in memory only."""

    def __init__(self, max_entries: int = 50) -> None:
        """Initialize the memory store.

        Args:
            max_entries: Maximum number of entries to retain. Once
                exceeded, the oldest entries are dropped first. Must be
                positive.

        Raises:
            ValueError: If max_entries is non-positive.
        """
        if not isinstance(max_entries, int) or isinstance(max_entries, bool) or max_entries < 1:
            raise ValueError("max_entries must be a positive integer")
        self.max_entries = max_entries
        self._entries: List[AIMemoryEntry] = []

    def add_entry(self, category: str, prompt_hash: str, summary: str) -> AIMemoryEntry:
        """Record a new interaction, evicting the oldest entry if over capacity.

        Args:
            category: What kind of interaction this was.
            prompt_hash: Hash of the associated prompt.
            summary: Short human-readable summary.

        Returns:
            The created AIMemoryEntry.
        """
        entry = AIMemoryEntry(
            timestamp=datetime.now(timezone.utc), category=category, prompt_hash=prompt_hash, summary=summary
        )
        self._entries.append(entry)
        if len(self._entries) > self.max_entries:
            self._entries.pop(0)
        return entry

    def get_recent(self, n: int = 5, category: Optional[str] = None) -> List[AIMemoryEntry]:
        """Retrieve the most recent entries, newest last.

        Args:
            n: Maximum number of entries to return. Must be positive.
            category: If provided, restrict to entries of this category.

        Returns:
            Up to n entries, oldest-first among the selected recent ones.

        Raises:
            ValueError: If n is non-positive.
        """
        if not isinstance(n, int) or isinstance(n, bool) or n < 1:
            raise ValueError("n must be a positive integer")
        pool = self._entries if category is None else [e for e in self._entries if e.category == category]
        return pool[-n:]

    def to_context_string(self, n: int = 5, category: Optional[str] = None) -> str:
        """Format recent entries as a compact block of text for prompt inclusion.

        Args:
            n: Maximum number of entries to include.
            category: If provided, restrict to entries of this category.

        Returns:
            A newline-joined block of "[timestamp] category: summary"
            lines, or an empty string if there are no matching entries.
        """
        recent = self.get_recent(n=n, category=category)
        if not recent:
            return ""
        return "\n".join(f"[{e.timestamp.isoformat()}] {e.category}: {e.summary}" for e in recent)

    def clear(self) -> None:
        """Remove all stored entries."""
        self._entries.clear()