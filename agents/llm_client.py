"""LLM client interface and concrete Anthropic implementation.

LLMClient is the seam between this AI layer and whatever model provider
is actually configured — mirrors execution.exchange_adapter.ExchangeAdapter
in spirit: a minimal abstract interface, a matching pair of
retryable/non-retryable exceptions, and a concrete implementation that
translates provider-specific errors into that vocabulary.

IMPORTANT: LLMClient.complete() returns text. It does not, and must
never, return anything that looks like a trade decision with authority —
callers (ai_strategy.py, ai_risk_advisor.py) are responsible for parsing
that text into purely advisory objects. Nothing in this module has any
path to placing, approving, or rejecting a trade.
"""

from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import Optional


class LLMError(Exception):
    """Base exception for any LLM client failure."""


class LLMTransientError(LLMError):
    """A retryable failure: timeout, rate limit, temporary API outage."""


class LLMNonRetryableError(LLMError):
    """A permanent failure: invalid API key, malformed request, content
    policy rejection. Retrying would not help.
    """


@dataclass(frozen=True)
class LLMResponse:
    """A completed LLM response.

    Attributes:
        content: The model's text output.
        model: Model identifier that produced this response.
        input_tokens: Input token count, if reported by the provider.
        output_tokens: Output token count, if reported by the provider.
        stop_reason: Why generation stopped (e.g. "end_turn", "max_tokens"),
            if reported by the provider.
    """

    content: str
    model: str
    input_tokens: Optional[int] = None
    output_tokens: Optional[int] = None
    stop_reason: Optional[str] = None

    def __post_init__(self) -> None:
        if not isinstance(self.content, str):
            raise TypeError("content must be a string")
        if not isinstance(self.model, str) or not self.model.strip():
            raise ValueError("model must be a non-empty string")


class LLMClient(ABC):
    """Minimal interface the AI layer needs from a language model provider.

    Implementations MUST translate provider-specific transient failures
    (HTTP 429/5xx, timeouts, connection resets) into LLMTransientError,
    and permanent failures (auth errors, invalid requests, content
    policy blocks) into LLMNonRetryableError.
    """

    @abstractmethod
    def complete(
        self,
        prompt: str,
        system: Optional[str] = None,
        max_tokens: int = 1024,
        temperature: float = 0.0,
    ) -> LLMResponse:
        """Send a prompt to the model and return its completion.

        Args:
            prompt: The user-turn prompt text.
            system: Optional system prompt establishing the model's role
                and constraints for this call.
            max_tokens: Maximum tokens to generate.
            temperature: Sampling temperature. Advisory calls in this
                system default to 0.0 (deterministic-as-possible) since
                the output feeds risk-adjacent commentary, not creative
                writing.

        Returns:
            The model's LLMResponse.

        Raises:
            LLMTransientError: On a retryable failure.
            LLMNonRetryableError: On a permanent failure.
        """
        raise NotImplementedError


class AnthropicLLMClient(LLMClient):
    """LLMClient implementation backed by the Anthropic API.

    Requires the `anthropic` package (`pip install anthropic`) and a
    valid API key. The SDK is imported lazily inside __init__ so that
    importing this module doesn't hard-fail for callers who only need
    the LLMClient interface (e.g. to type-hint against, or to use a
    different provider/fake implementation).
    """

    def __init__(self, api_key: str, model: str, client: Optional[object] = None) -> None:
        """Initialize the Anthropic-backed client.

        Args:
            api_key: Anthropic API key.
            model: Model identifier to use for every complete() call
                (e.g. whatever current model string your account has
                access to — check your Anthropic Console/docs, since
                model availability changes over time and this class
                intentionally has no hardcoded default).
            client: Optional pre-constructed `anthropic.Anthropic`
                instance, for callers that want to customize the SDK
                client (timeouts, base_url, etc.) themselves. If omitted,
                one is constructed from api_key.

        Raises:
            ValueError: If api_key or model are empty.
            ImportError: If the `anthropic` package is not installed and
                no pre-constructed client was supplied.
        """
        if not api_key or not api_key.strip():
            raise ValueError("api_key must be a non-empty string")
        if not model or not model.strip():
            raise ValueError("model must be a non-empty string")

        self.model = model

        if client is not None:
            self._client = client
        else:
            try:
                import anthropic
            except ImportError as exc:
                raise ImportError(
                    "The 'anthropic' package is required for AnthropicLLMClient. "
                    "Install it with: pip install anthropic"
                ) from exc
            self._client = anthropic.Anthropic(api_key=api_key)

    def complete(
        self,
        prompt: str,
        system: Optional[str] = None,
        max_tokens: int = 1024,
        temperature: float = 0.0,
    ) -> LLMResponse:
        """Send a prompt to the Anthropic API and return its completion.

        Args:
            prompt: The user-turn prompt text.
            system: Optional system prompt.
            max_tokens: Maximum tokens to generate.
            temperature: Sampling temperature.

        Returns:
            The model's LLMResponse.

        Raises:
            LLMTransientError: On a retryable failure (rate limit,
                timeout, server error).
            LLMNonRetryableError: On a permanent failure (auth error,
                invalid request, content policy block).
        """
        import anthropic

        kwargs = {
            "model": self.model,
            "max_tokens": max_tokens,
            "temperature": temperature,
            "messages": [{"role": "user", "content": prompt}],
        }
        if system is not None:
            kwargs["system"] = system

        try:
            response = self._client.messages.create(**kwargs)
        except (anthropic.RateLimitError, anthropic.APITimeoutError, anthropic.APIConnectionError) as exc:
            raise LLMTransientError(str(exc)) from exc
        except anthropic.APIStatusError as exc:
            if exc.status_code >= 500:
                raise LLMTransientError(str(exc)) from exc
            raise LLMNonRetryableError(str(exc)) from exc
        except anthropic.APIError as exc:
            raise LLMNonRetryableError(str(exc)) from exc

        text_content = "".join(block.text for block in response.content if hasattr(block, "text"))

        return LLMResponse(
            content=text_content,
            model=response.model,
            input_tokens=getattr(response.usage, "input_tokens", None),
            output_tokens=getattr(response.usage, "output_tokens", None),
            stop_reason=response.stop_reason,
        )