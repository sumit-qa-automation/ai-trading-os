"""Prompt hashing for caching, deduplication, and audit trails.

Pure functions — no I/O. Hashing lets ai_logger.py and ai_memory.py refer
to a prompt compactly (for logs/dedup) without storing the full prompt
text everywhere it's referenced.
"""

import hashlib
import json
from typing import Any, Dict, Optional


def hash_prompt(prompt: str) -> str:
    """Compute a stable SHA-256 hex digest of a prompt string.

    Args:
        prompt: The prompt text to hash.

    Returns:
        A 64-character hex digest.

    Raises:
        TypeError: If prompt is not a string.
    """
    if not isinstance(prompt, str):
        raise TypeError(f"prompt must be a string, got {type(prompt)!r}")
    return hashlib.sha256(prompt.encode("utf-8")).hexdigest()


def hash_prompt_with_context(prompt: str, model: str, params: Optional[Dict[str, Any]] = None) -> str:
    """Compute a hash covering the prompt, model, and call parameters.

    Two calls with identical prompt text but different models or
    parameters (e.g. temperature) produce different hashes — useful for
    cache keys where the model/params affect the response.

    Args:
        prompt: The prompt text.
        model: Model identifier used for this call.
        params: Additional call parameters to include in the hash (e.g.
            temperature, max_tokens). Must be JSON-serializable.

    Returns:
        A 64-character hex digest.

    Raises:
        TypeError: If prompt or model are not strings.
        ValueError: If params is not JSON-serializable.
    """
    if not isinstance(prompt, str):
        raise TypeError(f"prompt must be a string, got {type(prompt)!r}")
    if not isinstance(model, str):
        raise TypeError(f"model must be a string, got {type(model)!r}")

    try:
        params_json = json.dumps(params or {}, sort_keys=True)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"params must be JSON-serializable: {exc}") from exc

    combined = f"{model}\u0000{params_json}\u0000{prompt}"
    return hashlib.sha256(combined.encode("utf-8")).hexdigest()


def short_hash(full_hash: str, length: int = 8) -> str:
    """Truncate a full hash for compact display (e.g. in dashboard/logs).

    Args:
        full_hash: A hash string, typically from hash_prompt().
        length: Number of leading characters to keep. Must be positive
            and not exceed the length of full_hash.

    Returns:
        The truncated hash.

    Raises:
        ValueError: If length is non-positive or exceeds len(full_hash).
    """
    if length <= 0:
        raise ValueError("length must be positive")
    if length > len(full_hash):
        raise ValueError(f"length ({length}) exceeds full_hash length ({len(full_hash)})")
    return full_hash[:length]