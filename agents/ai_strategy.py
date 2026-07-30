"""AI trade-idea advisor.

Asks an LLM to comment on a set of StrategyDecisions and produces an
AITradeSuggestion — a purely advisory opinion. This class has no path to
placing a trade: it returns a dataclass, full stop. Whatever consumes an
AITradeSuggestion (a human, a dashboard, or code that later constructs a
risk.models.TradeRequest) is a separate concern outside this file.
"""

import json
import time
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import List, Optional

from strategies.enums import StrategyAction
from strategies.models import StrategyDecision

from agents.ai_logger import AILogger
from agents.ai_memory import AIMemory
from agents.llm_client import LLMClient
from agents.prompt_builder import build_strategy_advice_prompt, build_system_prompt
from agents.prompt_hash import hash_prompt

_ROLE_DESCRIPTION = (
    "You specialize in reviewing technical strategy signals and giving a "
    "concise second opinion on the trade idea they suggest, including risks "
    "the strategies themselves might not capture (e.g. upcoming news, "
    "unusual market structure)."
)


@dataclass(frozen=True)
class AITradeSuggestion:
    """A purely advisory opinion on a trade idea.

    Attributes:
        direction: The AI's directional lean.
        confidence: The AI's stated confidence, in [0.0, 1.0].
        reasoning: Short explanation of the AI's view.
        key_risks: Specific risks the AI flagged.
        prompt_hash: Hash of the prompt that produced this suggestion,
            for cross-referencing with the AI log.
        timestamp: UTC timestamp this suggestion was produced.
    """

    direction: StrategyAction
    confidence: float
    reasoning: str
    key_risks: List[str]
    prompt_hash: str
    timestamp: datetime

    def __post_init__(self) -> None:
        if not isinstance(self.direction, StrategyAction):
            raise TypeError("direction must be a StrategyAction")
        if not (0.0 <= self.confidence <= 1.0):
            raise ValueError("confidence must be within [0.0, 1.0]")
        if not isinstance(self.reasoning, str) or not self.reasoning.strip():
            raise ValueError("reasoning must be a non-empty string")


class AIStrategyAdvisor:
    """Produces AITradeSuggestion objects by asking an LLM about strategy decisions."""

    def __init__(
        self,
        llm_client: LLMClient,
        model: str,
        memory: Optional[AIMemory] = None,
        logger: Optional[AILogger] = None,
    ) -> None:
        """Initialize the advisor.

        Args:
            llm_client: The LLMClient to use for completions.
            model: Model identifier to record in logs (informational —
                the actual model used is whatever llm_client is
                configured for).
            memory: Optional AIMemory to read/write short-term context.
            logger: Optional AILogger to record full call detail.
        """
        self.llm_client = llm_client
        self.model = model
        self.memory = memory
        self.logger = logger

    def get_trade_suggestion(self, strategy_decisions: List[StrategyDecision], market_context: str) -> AITradeSuggestion:
        """Ask the model for a trade suggestion given current strategy decisions.

        Args:
            strategy_decisions: The StrategyDecision objects to summarize.
            market_context: Free-text description of current market
                conditions.

        Returns:
            An AITradeSuggestion.

        Raises:
            ValueError: If strategy_decisions is empty, market_context is
                empty, or the model's response is not valid, well-formed
                JSON matching the expected schema.
            ai.llm_client.LLMError: If the underlying LLM call fails.
        """
        memory_context = self.memory.to_context_string(category="strategy_advice") if self.memory else None
        prompt = build_strategy_advice_prompt(strategy_decisions, market_context, memory_context=memory_context)
        system = build_system_prompt(_ROLE_DESCRIPTION)
        this_prompt_hash = hash_prompt(prompt)

        start = time.monotonic()
        response = self.llm_client.complete(prompt, system=system, max_tokens=512, temperature=0.0)
        latency_ms = (time.monotonic() - start) * 1000

        try:
            data = json.loads(response.content)
        except json.JSONDecodeError as exc:
            raise ValueError(f"Model response was not valid JSON: {exc}\nResponse was: {response.content!r}") from exc

        try:
            direction = StrategyAction(data["direction"])
            confidence = float(data["confidence"])
            reasoning = str(data["reasoning"])
            key_risks = [str(r) for r in data.get("key_risks", [])]
        except (KeyError, ValueError, TypeError) as exc:
            raise ValueError(f"Model response did not match expected schema: {exc}\nParsed: {data!r}") from exc

        suggestion = AITradeSuggestion(
            direction=direction,
            confidence=confidence,
            reasoning=reasoning,
            key_risks=key_risks,
            prompt_hash=this_prompt_hash,
            timestamp=datetime.now(timezone.utc),
        )

        if self.logger is not None:
            self.logger.log(
                category="strategy_advice",
                prompt_hash=this_prompt_hash,
                model=response.model,
                summary=f"{direction} (confidence {confidence:.2f}): {reasoning[:100]}",
                input_tokens=response.input_tokens,
                output_tokens=response.output_tokens,
                latency_ms=latency_ms,
            )
        if self.memory is not None:
            self.memory.add_entry(
                category="strategy_advice",
                prompt_hash=this_prompt_hash,
                summary=f"Suggested {direction} (confidence {confidence:.2f})",
            )

        return suggestion