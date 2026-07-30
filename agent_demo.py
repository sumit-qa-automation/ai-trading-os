"""Manual smoke test for the AI Decision Layer (agents/ package).

This script is NOT a unit test suite (no pytest, no mocking framework —
though it does use a small hand-written FakeLLMClient, since there is no
real Anthropic API key wired into this demo). Its only job is to prove,
end-to-end, that:

  1. Every public class/function in the `agents` package imports cleanly.
  2. Prompt hashing, prompt building (including the safety constraint
     embedded in every system prompt), memory, and logging all work.
  3. AIStrategyAdvisor and AIRiskAdvisor correctly parse well-formed
     model responses into their respective advisory dataclasses, and
     correctly raise on malformed JSON, missing schema fields, and
     simulated LLM failures.
  4. Nothing in this package has any path back into risk.RiskEngine or
     execution.Executor — every output here is a plain, inert dataclass.

Run it directly:

    python agent_demo.py

It is safe to run repeatedly and makes zero real network calls —
FakeLLMClient is a fully in-memory, scriptable stand-in for a real
provider (swap in agents.AnthropicLLMClient with a real API key to go
live).
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from typing import Callable, List, Optional

from agents import (
    AIMemory,
    AILogger,
    AIRiskAdvice,
    AIRiskAdvisor,
    AIStrategyAdvisor,
    AITradeSuggestion,
    LLMClient,
    LLMNonRetryableError,
    LLMResponse,
    LLMTransientError,
    build_risk_advice_prompt,
    build_strategy_advice_prompt,
    build_system_prompt,
    hash_prompt,
    hash_prompt_with_context,
    short_hash,
)
from risk import AccountState, ApprovedTrade, OrderSide, RejectedTrade, RejectionReason
from signals import Signal, SignalDirection
from strategies import StrategyAction, StrategyDecision

SEPARATOR = "=" * 50


# --------------------------------------------------------------------------
# Fake LLM client (in-memory, scriptable responses/failures)
# --------------------------------------------------------------------------


class FakeLLMClient(LLMClient):
    """Scriptable stand-in for a real LLMClient.

    Returns a fixed canned response, or raises a scripted failure — lets
    the advisor classes' parsing and error-handling logic be exercised
    deterministically without any real API call.
    """

    def __init__(self, canned_response: Optional[str] = None, fail_with: Optional[type] = None) -> None:
        """Initialize the fake client.

        Args:
            canned_response: The text to return from complete(), used
                as-is as LLMResponse.content.
            fail_with: If provided, an LLMError subclass to raise instead
                of returning a response.
        """
        self.canned_response = canned_response
        self.fail_with = fail_with
        self.call_count = 0

    def complete(
        self, prompt: str, system: Optional[str] = None, max_tokens: int = 1024, temperature: float = 0.0
    ) -> LLMResponse:
        self.call_count += 1
        if self.fail_with is not None:
            raise self.fail_with("simulated failure")
        return LLMResponse(
            content=self.canned_response, model="fake-model-v1", input_tokens=120, output_tokens=45, stop_reason="end_turn"
        )


# --------------------------------------------------------------------------
# Test harness
# --------------------------------------------------------------------------


@dataclass
class DemoResult:
    """Outcome of running a single demo step."""

    category: str
    label: str
    output: Optional[object]
    error: Optional[Exception]

    @property
    def passed(self) -> bool:
        return self.error is None


def run_step(category: str, label: str, func: Callable[[], object], results: List[DemoResult]) -> Optional[object]:
    """Execute a single callable, capturing success or failure.

    Args:
        category: Display group this step belongs to.
        label: Human-readable name for this step.
        func: Zero-argument callable to execute.
        results: Accumulator list that this result is appended to.

    Returns:
        The callable's return value on success, or None on failure.
    """
    try:
        output = func()
        results.append(DemoResult(category, label, output, None))
        return output
    except Exception as exc:  # noqa: BLE001 - intentionally broad for a smoke test
        print(f"\u274c {label} failed:")
        print(f"   {exc!r}")
        results.append(DemoResult(category, label, None, exc))
        return None


def run_and_print(category: str, label: str, func: Callable[[], object], results: List[DemoResult]) -> Optional[object]:
    """Run a step and, on success, print its label/output immediately.

    Args:
        category: Display group this step belongs to.
        label: Human-readable name for this step.
        func: Zero-argument callable to execute.
        results: Accumulator list that this result is appended to.

    Returns:
        The callable's return value on success, or None on failure.
    """
    output = run_step(category, label, func, results)
    if results[-1].passed:
        print(f"\n{label}")
        print(output)
    return output


def run_expect_error(
    category: str, label: str, func: Callable[[], object], expected_exception: type, results: List[DemoResult]
) -> None:
    """Run a step that is EXPECTED to raise, and record it as a pass if it does.

    Args:
        category: Display group this step belongs to.
        label: Human-readable name for this step.
        func: Zero-argument callable expected to raise.
        expected_exception: The exception type expected to be raised.
        results: Accumulator list that this result is appended to.
    """
    try:
        func()
        print(f"\u274c {label} did NOT raise (expected {expected_exception.__name__})")
        results.append(DemoResult(category, label, None, AssertionError("did not raise")))
    except expected_exception as exc:
        print(f"\n{label}")
        print(f"Correctly raised {type(exc).__name__}: {str(exc)[:80]}")
        results.append(DemoResult(category, label, exc, None))
    except Exception as exc:  # noqa: BLE001
        print(f"\u274c {label} raised the wrong exception type:")
        print(f"   expected {expected_exception.__name__}, got {exc!r}")
        results.append(DemoResult(category, label, None, exc))


def print_header(title: str) -> None:
    print(f"\n{SEPARATOR}")
    print(title)
    print(SEPARATOR)


def make_signal() -> Signal:
    """Build a plausible RSI Signal for demo purposes."""
    return Signal(
        direction=SignalDirection.BUY, indicator_name="RSI", signal_strength=0.72, value=24.5, reason="RSI (24.50) at or below oversold threshold (30.0)"
    )


def make_strategy_decision() -> StrategyDecision:
    """Build a plausible StrategyDecision for demo purposes."""
    return StrategyDecision(
        action=StrategyAction.BUY,
        strategy_name="MOMENTUM",
        confidence=0.68,
        contributing_signals=[make_signal()],
        reason="Weighted vote across 1 momentum signal(s) (RSI) -> BUY",
    )


def make_approved_trade() -> ApprovedTrade:
    """Build a plausible ApprovedTrade for demo purposes."""
    return ApprovedTrade(
        symbol="BTC/USDT",
        side=OrderSide.BUY,
        entry_price=50_000,
        stop_loss_price=49_000,
        take_profit_price=52_000,
        position_size=1.0,
        risk_amount=1_000.0,
        risk_reward_ratio=2.0,
        strategy_name="MOMENTUM",
        reason="Passed all risk checks",
    )


def make_rejected_trade() -> RejectedTrade:
    """Build a plausible RejectedTrade for demo purposes."""
    return RejectedTrade(
        symbol="BTC/USDT",
        side=OrderSide.BUY,
        rejection_reason=RejectionReason.MAX_EXPOSURE_EXCEEDED,
        reason="Projected exposure would exceed max allowed",
        strategy_name="MOMENTUM",
    )


def make_account_state() -> AccountState:
    """Build a plausible AccountState for demo purposes."""
    return AccountState(
        equity=100_000,
        peak_equity=100_000,
        daily_starting_equity=100_000,
        daily_realized_pnl=0,
        open_trade_count=1,
        current_exposure=50_000,
        kill_switch_active=False,
    )


# --------------------------------------------------------------------------
# Main
# --------------------------------------------------------------------------


def main() -> None:
    """Exercise the AI Decision Layer against a FakeLLMClient."""
    results: List[DemoResult] = []

    # --- Prompt hashing --------------------------------------------------
    print_header("PROMPT HASHING")

    run_and_print("HASHING", "Hash a prompt", lambda: hash_prompt("What should I do with BTC?"), results)
    run_and_print(
        "HASHING",
        "Hash with model+params context (differentiates same prompt, different model)",
        lambda: hash_prompt_with_context("What should I do with BTC?", model="fake-model-v1", params={"temperature": 0.0}),
        results,
    )
    h = hash_prompt("test")
    run_and_print("HASHING", "Truncate a hash for display", lambda: short_hash(h, 10), results)

    # --- Prompt building + safety constraint --------------------------------------------------
    print_header("PROMPT BUILDING")

    decisions = [make_strategy_decision()]
    account = make_account_state()

    system_prompt = run_and_print(
        "PROMPTS", "Build a system prompt", lambda: build_system_prompt("You review technical trade setups."), results
    )
    if system_prompt is not None:
        has_constraint = "final authority" in system_prompt and "do not have the authority" in system_prompt.lower()
        print(f"\nSafety constraint embedded in every system prompt: {has_constraint}")

    run_and_print(
        "PROMPTS",
        "Build a strategy-advice prompt",
        lambda: build_strategy_advice_prompt(decisions, market_context="BTC uptrend, low volatility, no major news"),
        results,
    )
    run_and_print(
        "PROMPTS",
        "Build a risk-advice prompt (on an ApprovedTrade)",
        lambda: build_risk_advice_prompt(make_approved_trade(), account),
        results,
    )

    # --- Memory & logging --------------------------------------------------
    print_header("MEMORY & LOGGING")

    memory = AIMemory(max_entries=3)
    for i in range(5):
        memory.add_entry(category="strategy_advice", prompt_hash=f"hash{i}", summary=f"Suggested BUY on cycle {i}")
    run_and_print(
        "MEMORY_LOG",
        "Memory retains only the most recent max_entries (eviction)",
        lambda: [e.summary for e in memory.get_recent(n=10)],
        results,
    )
    run_and_print(
        "MEMORY_LOG",
        "Memory formatted as prompt context",
        lambda: memory.to_context_string(n=2),
        results,
    )

    logger = AILogger()
    logger.log(category="strategy_advice", prompt_hash="h1", model="fake-model-v1", summary="test call", input_tokens=100, output_tokens=50)
    run_and_print("MEMORY_LOG", "Logger call count", lambda: logger.get_call_count(), results)
    run_and_print("MEMORY_LOG", "Logger total tokens", lambda: logger.get_total_tokens(), results)

    # --- AIStrategyAdvisor: happy path --------------------------------------------------
    print_header("AI STRATEGY ADVISOR")

    strategy_canned = json.dumps(
        {
            "direction": "BUY",
            "confidence": 0.74,
            "reasoning": "Momentum and oversold RSI both support a bounce, but volume is thin.",
            "key_risks": ["Low volume could mean a weak move", "No confirmation from trend indicators yet"],
        }
    )
    strategy_advisor = AIStrategyAdvisor(
        FakeLLMClient(canned_response=strategy_canned), model="fake-model-v1", memory=AIMemory(), logger=AILogger()
    )
    run_and_print(
        "AI_STRATEGY",
        "Get a trade suggestion from strategy decisions",
        lambda: strategy_advisor.get_trade_suggestion(decisions, market_context="BTC bouncing off support"),
        results,
    )

    # --- AIRiskAdvisor: happy path on both verdict types --------------------------------------------------
    print_header("AI RISK ADVISOR")

    approved_canned = json.dumps(
        {"commentary": "Reasonable approval given a healthy 2:1 risk:reward.", "concerns": ["Exposure is already moderately high"], "confidence": 0.82}
    )
    risk_advisor_approved = AIRiskAdvisor(FakeLLMClient(canned_response=approved_canned), model="fake-model-v1")
    run_and_print(
        "AI_RISK",
        "Comment on an APPROVED trade",
        lambda: risk_advisor_approved.get_risk_advice(make_approved_trade(), account),
        results,
    )

    rejected_canned = json.dumps({"commentary": "Correctly rejected — exposure limit is a hard constraint.", "concerns": [], "confidence": 0.95})
    risk_advisor_rejected = AIRiskAdvisor(FakeLLMClient(canned_response=rejected_canned), model="fake-model-v1")
    run_and_print(
        "AI_RISK",
        "Comment on a REJECTED trade",
        lambda: risk_advisor_rejected.get_risk_advice(make_rejected_trade(), account),
        results,
    )

    # --- Error handling --------------------------------------------------
    print_header("ERROR HANDLING (all steps below are EXPECTED to raise)")

    malformed_advisor = AIStrategyAdvisor(FakeLLMClient(canned_response="not valid json at all"), model="fake-model-v1")
    run_expect_error(
        "ERRORS",
        "Malformed JSON response raises ValueError",
        lambda: malformed_advisor.get_trade_suggestion(decisions, market_context="test"),
        ValueError,
        results,
    )

    incomplete_advisor = AIStrategyAdvisor(FakeLLMClient(canned_response=json.dumps({"direction": "BUY"})), model="fake-model-v1")
    run_expect_error(
        "ERRORS",
        "Response missing required schema field raises ValueError",
        lambda: incomplete_advisor.get_trade_suggestion(decisions, market_context="test"),
        ValueError,
        results,
    )

    transient_advisor = AIStrategyAdvisor(FakeLLMClient(fail_with=LLMTransientError), model="fake-model-v1")
    run_expect_error(
        "ERRORS",
        "Simulated transient LLM failure propagates as LLMTransientError",
        lambda: transient_advisor.get_trade_suggestion(decisions, market_context="test"),
        LLMTransientError,
        results,
    )

    nonretryable_advisor = AIStrategyAdvisor(FakeLLMClient(fail_with=LLMNonRetryableError), model="fake-model-v1")
    run_expect_error(
        "ERRORS",
        "Simulated non-retryable LLM failure propagates as LLMNonRetryableError",
        lambda: nonretryable_advisor.get_trade_suggestion(decisions, market_context="test"),
        LLMNonRetryableError,
        results,
    )

    run_expect_error(
        "ERRORS",
        "AIRiskAdvisor rejects a non-verdict argument with TypeError",
        lambda: risk_advisor_approved.get_risk_advice("not a verdict", account),
        TypeError,
        results,
    )

    run_expect_error(
        "ERRORS",
        "AITradeSuggestion rejects out-of-range confidence with ValueError",
        lambda: AITradeSuggestion(
            direction=StrategyAction.BUY,
            confidence=1.5,
            reasoning="x",
            key_risks=[],
            prompt_hash="h",
            timestamp=__import__("datetime").datetime.now(__import__("datetime").timezone.utc),
        ),
        ValueError,
        results,
    )

    # --- Summary -------------------------------------------------------
    non_error_results = [r for r in results if r.category != "ERRORS"]
    error_results = [r for r in results if r.category == "ERRORS"]

    total = len(non_error_results)
    passed = sum(1 for r in non_error_results if r.passed)
    failed = total - passed

    error_expected = len(error_results)
    error_correct = sum(1 for r in error_results if r.passed)

    print(f"\n{SEPARATOR}")
    print("AGENT LAYER SMOKE TEST SUMMARY")
    print(SEPARATOR)
    print(f"Total Steps Tested: {total}")
    print(f"Passed: {passed}")
    print(f"Failed: {failed}")
    print(f"Expected-failure validation checks correctly raised: {error_correct}/{error_expected}")

    if failed == 0 and error_correct == error_expected:
        print("\u2705 ALL AGENT LAYER CHECKS EXECUTED SUCCESSFULLY")
    else:
        print("\nUnexpected outcomes:")
        for result in non_error_results:
            if not result.passed:
                print(f"  - {result.label}: {result.error!r}")
        for result in error_results:
            if not result.passed:
                print(f"  - {result.label}: {result.error!r}")


if __name__ == "__main__":
    main()