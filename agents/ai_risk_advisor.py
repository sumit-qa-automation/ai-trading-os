"""AI risk-commentary advisor.

Asks an LLM to comment on a verdict the Risk Engine has ALREADY produced.
This class can only ever run AFTER RiskEngine.evaluate() has returned —
it takes the verdict as an input, never a request to decide one. There is
no code path from this module back into risk.RiskEngine; its only output
is an AIRiskAdvice dataclass for human/dashboard consumption.
"""

import json
import time
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import List, Optional, Union

from risk.models import AccountState, ApprovedTrade, RejectedTrade

from agents.ai_logger import AILogger
from agents.ai_memory import AIMemory
from agents.llm_client import LLMClient
from agents.prompt_builder import build_risk_advice_prompt, build_system_prompt
from agents.prompt_hash import hash_prompt

_ROLE_DESCRIPTION = (
    "You specialize in reviewing decisions already made by a deterministic "
    "risk management engine and providing plain-language commentary for a "
    "human operator's trade log. You are reviewing history, not making a "
    "decision — the trade has already been approved or rejected by the time "
    "you see it, and nothing you say changes that outcome."
)


@dataclass(frozen=True)
class AIRiskAdvice:
    """Purely advisory commentary on an already-final Risk Engine verdict.

    Attributes:
        commentary: Short plain-language commentary on the verdict.
        concerns: Specific concerns the AI flagged, if any.
        confidence: How strongly the AI agrees the verdict was reasonable
            given the data shown, in [0.0, 1.0]. This is commentary on
            the verdict's reasonableness — it has no power to change it.
        prompt_hash: Hash of the prompt that produced this advice.
        timestamp: UTC timestamp this advice was produced.
    """

    commentary: str
    concerns: List[str]
    confidence: float
    prompt_hash: str
    timestamp: datetime

    def __post_init__(self) -> None:
        if not isinstance(self.commentary, str) or not self.commentary.strip():
            raise ValueError("commentary must be a non-empty string")
        if not (0.0 <= self.confidence <= 1.0):
            raise ValueError("confidence must be within [0.0, 1.0]")


class AIRiskAdvisor:
    """Produces AIRiskAdvice objects by asking an LLM about Risk Engine verdicts."""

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

    def get_risk_advice(
        self, verdict: Union[ApprovedTrade, RejectedTrade], account_state: AccountState
    ) -> AIRiskAdvice:
        """Ask the model to comment on an already-decided Risk Engine verdict.

        Args:
            verdict: The ApprovedTrade or RejectedTrade already produced
                by RiskEngine.evaluate(). This function never influences
                that decision — it is called strictly after the fact.
            account_state: The account state the Risk Engine evaluated
                against, for context.

        Returns:
            An AIRiskAdvice.

        Raises:
            TypeError: If verdict is neither an ApprovedTrade nor a
                RejectedTrade.
            ValueError: If the model's response is not valid, well-formed
                JSON matching the expected schema.
            ai.llm_client.LLMError: If the underlying LLM call fails.
        """
        if not isinstance(verdict, (ApprovedTrade, RejectedTrade)):
            raise TypeError(f"verdict must be an ApprovedTrade or RejectedTrade, got {type(verdict)!r}")

        memory_context = self.memory.to_context_string(category="risk_advice") if self.memory else None
        prompt = build_risk_advice_prompt(verdict, account_state, memory_context=memory_context)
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
            commentary = str(data["commentary"])
            concerns = [str(c) for c in data.get("concerns", [])]
            confidence = float(data["confidence"])
        except (KeyError, ValueError, TypeError) as exc:
            raise ValueError(f"Model response did not match expected schema: {exc}\nParsed: {data!r}") from exc

        advice = AIRiskAdvice(
            commentary=commentary,
            concerns=concerns,
            confidence=confidence,
            prompt_hash=this_prompt_hash,
            timestamp=datetime.now(timezone.utc),
        )

        verdict_label = "APPROVED" if isinstance(verdict, ApprovedTrade) else "REJECTED"
        if self.logger is not None:
            self.logger.log(
                category="risk_advice",
                prompt_hash=this_prompt_hash,
                model=response.model,
                summary=f"Commented on {verdict_label} {verdict.symbol}: {commentary[:100]}",
                input_tokens=response.input_tokens,
                output_tokens=response.output_tokens,
                latency_ms=latency_ms,
            )
        if self.memory is not None:
            self.memory.add_entry(
                category="risk_advice",
                prompt_hash=this_prompt_hash,
                summary=f"Commented on {verdict_label} {verdict.symbol} (agreement {confidence:.2f})",
            )

        return advice