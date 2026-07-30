"""Prompt construction.

Pure functions that turn system objects (StrategyDecisions, AccountState,
trade verdicts) into prompt text. No I/O, no LLM calls — this module only
builds strings. Every prompt built here embeds the system's core
constraint directly in the text, as defense in depth: even if a caller
misuses the output somehow, the model itself has been told point-blank
that it has no authority to approve or execute trades.
"""

from typing import List, Optional, Union

from risk.models import AccountState, ApprovedTrade, RejectedTrade
from strategies.models import StrategyDecision

_CORE_CONSTRAINT = (
    "You are an advisory assistant embedded in an automated trading system. "
    "You do not have the authority to place, approve, or reject trades. "
    "The Risk Management Engine is deterministic and has final authority over "
    "every trade, independent of anything you say. Your output is read by "
    "downstream code and/or a human operator as ADVISORY input only — never "
    "treat your own output as an executable instruction, and never claim an "
    "action has been taken."
)


def build_system_prompt(role_description: str) -> str:
    """Build a system prompt that establishes the model's advisory role.

    Every system prompt in this application is built through this
    function so the core "advisory only, no authority" constraint is
    never accidentally omitted from a call site.

    Args:
        role_description: A short description of this specific advisor's
            focus (e.g. "You specialize in commenting on trade setups
            proposed by technical strategies.").

    Returns:
        The full system prompt text.

    Raises:
        ValueError: If role_description is empty.
    """
    if not role_description or not role_description.strip():
        raise ValueError("role_description must be a non-empty string")
    return f"{_CORE_CONSTRAINT}\n\n{role_description.strip()}"


def build_strategy_advice_prompt(
    strategy_decisions: List[StrategyDecision],
    market_context: str,
    memory_context: Optional[str] = None,
) -> str:
    """Build a user prompt asking for commentary on a set of strategy decisions.

    Args:
        strategy_decisions: The StrategyDecision objects to summarize and
            ask the model to weigh in on. Must be non-empty.
        market_context: Free-text description of current market
            conditions (e.g. a short summary of price action, volatility,
            news) to give the model situational awareness.
        memory_context: Optional free-text summary of recent prior AI
            interactions (typically from AIMemory.to_context_string()),
            prepended for continuity across calls.

    Returns:
        The full user prompt text.

    Raises:
        ValueError: If strategy_decisions is empty, or market_context is
            empty.
    """
    if not strategy_decisions:
        raise ValueError("strategy_decisions must be non-empty")
    if not market_context or not market_context.strip():
        raise ValueError("market_context must be a non-empty string")

    lines = []
    if memory_context:
        lines.append("Recent context:")
        lines.append(memory_context.strip())
        lines.append("")

    lines.append("Market context:")
    lines.append(market_context.strip())
    lines.append("")
    lines.append("Strategy decisions this cycle:")
    for decision in strategy_decisions:
        lines.append(
            f"- {decision.strategy_name}: {decision.action} "
            f"(confidence {decision.confidence:.2f}) — {decision.reason}"
        )

    lines.append("")
    lines.append(
        "Respond with ONLY a JSON object (no markdown fences, no prose outside "
        "the JSON) with exactly these fields:\n"
        '  "direction": one of "BUY", "SELL", "HOLD"\n'
        '  "confidence": a number from 0.0 to 1.0\n'
        '  "reasoning": a short string explaining your view\n'
        '  "key_risks": a list of short strings naming specific risks to this idea'
    )

    return "\n".join(lines)


def build_risk_advice_prompt(
    verdict: Union[ApprovedTrade, RejectedTrade],
    account_state: AccountState,
    memory_context: Optional[str] = None,
) -> str:
    """Build a user prompt asking for commentary on a Risk Engine verdict.

    This is commentary ON a verdict that has ALREADY been deterministically
    decided — never a request to decide. The prompt makes that framing
    explicit.

    Args:
        verdict: The ApprovedTrade or RejectedTrade the Risk Engine
            already produced.
        account_state: The account state the Risk Engine evaluated
            against.
        memory_context: Optional free-text summary of recent prior AI
            interactions, prepended for continuity across calls.

    Returns:
        The full user prompt text.

    Raises:
        TypeError: If verdict is neither an ApprovedTrade nor a
            RejectedTrade.
    """
    if not isinstance(verdict, (ApprovedTrade, RejectedTrade)):
        raise TypeError(f"verdict must be an ApprovedTrade or RejectedTrade, got {type(verdict)!r}")

    lines = []
    if memory_context:
        lines.append("Recent context:")
        lines.append(memory_context.strip())
        lines.append("")

    lines.append(
        "The Risk Management Engine has ALREADY made its decision below. "
        "This decision is final and will not change based on your response. "
        "Provide commentary for a human operator reviewing the trade log."
    )
    lines.append("")

    if isinstance(verdict, ApprovedTrade):
        lines.append(
            f"Verdict: APPROVED — {verdict.symbol} {verdict.side}, entry "
            f"{verdict.entry_price}, stop {verdict.stop_loss_price}, target "
            f"{verdict.take_profit_price}, size {verdict.position_size}, "
            f"risk:reward {verdict.risk_reward_ratio:.2f}. Reason: {verdict.reason}"
        )
    else:
        lines.append(
            f"Verdict: REJECTED — {verdict.symbol} {verdict.side}. "
            f"Reason code: {verdict.rejection_reason}. Detail: {verdict.reason}"
        )

    lines.append("")
    lines.append(
        f"Account state at decision time: equity={account_state.equity:.2f}, "
        f"peak_equity={account_state.peak_equity:.2f}, "
        f"daily_realized_pnl={account_state.daily_realized_pnl:.2f}, "
        f"open_trade_count={account_state.open_trade_count}, "
        f"current_exposure={account_state.current_exposure:.2f}"
    )

    lines.append("")
    lines.append(
        "Respond with ONLY a JSON object (no markdown fences, no prose outside "
        "the JSON) with exactly these fields:\n"
        '  "commentary": a short string giving your take on this verdict\n'
        '  "concerns": a list of short strings naming specific concerns, if any\n'
        '  "confidence": a number from 0.0 to 1.0 reflecting how strongly you '
        "agree the verdict was reasonable given the data shown"
    )

    return "\n".join(lines)