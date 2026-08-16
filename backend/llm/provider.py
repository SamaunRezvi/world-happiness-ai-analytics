"""Provider-agnostic LLM abstraction (Task B1).

Two backends implement the same ``LLMProvider.generate`` interface so the
rest of the app never branches on which LLM is in use:

- ``OllamaProvider`` -- local dev/testing, talks to a locally running
  Ollama server over its HTTP API (no SDK dependency).
- ``AnthropicProvider`` -- final/cloud, uses the official ``anthropic``
  Python SDK against the Claude API.

Selection is via the ``LLM_PROVIDER`` environment variable (``"ollama"`` or
``"anthropic"``, default ``"ollama"`` for local dev), read through
``get_provider()``. All configuration is environment-variable driven per
CLAUDE.md standing rule 4 (secrets belong in ``.env``, never hardcoded).

``generate`` returns a structured ``LLMResponse`` rather than a bare string
(Task B5): reliable truncation detection depends on provider-specific
signals (Ollama's ``done_reason``, Anthropic's ``stop_reason``) that only
this layer can see, and per-call timing here is what a future "elapsed
time" loading indicator in the UI would poll.
"""

from __future__ import annotations

import abc
import os
import time
from dataclasses import dataclass

import anthropic
import requests
from dotenv import load_dotenv

load_dotenv()

DEFAULT_OLLAMA_HOST = "http://localhost:11434"
DEFAULT_OLLAMA_MODEL = "qwen2.5-coder:7b"
# Haiku per CLAUDE.md: "Final/cloud: Anthropic Claude API (Haiku model -
# cheap, sufficient for this task)" -- not the SDK's general-purpose default.
DEFAULT_ANTHROPIC_MODEL = "claude-haiku-4-5"


class LLMProviderError(RuntimeError):
    """Raised when a provider is unreachable, misconfigured, or errors."""


@dataclass
class LLMResponse:
    """A provider's completion, plus the reliability signals Task B5 needs.

    ``truncated`` and ``elapsed_seconds`` come from the provider itself
    (stop/done reason, wall-clock timing around the request) -- they can't
    be reconstructed after the fact from the text alone.
    """

    text: str
    truncated: bool
    elapsed_seconds: float

    @property
    def is_empty(self) -> bool:
        """True if the response has no usable text."""
        return not self.text or not self.text.strip()


class LLMProvider(abc.ABC):
    """Common interface every LLM backend implements."""

    @abc.abstractmethod
    def generate(self, prompt: str, system: str | None = None, max_tokens: int = 1024) -> LLMResponse:
        """Generate a text completion for ``prompt``.

        Args:
            prompt: The user-turn content to send.
            system: Optional system prompt (schema context, instructions).
            max_tokens: Upper bound on generated tokens.

        Returns:
            An ``LLMResponse`` with the text, a truncation flag, and elapsed time.

        Raises:
            LLMProviderError: If the provider is unreachable or misconfigured,
                or the request fails.
        """
        raise NotImplementedError


class OllamaProvider(LLMProvider):
    """Local Ollama backend via its HTTP ``/api/generate`` endpoint.

    No official Python SDK is needed -- Ollama exposes a small REST API
    that ``requests`` talks to directly.
    """

    def __init__(self, host: str | None = None, model: str | None = None) -> None:
        """Configure the Ollama connection.

        Args:
            host: Base URL of the Ollama server. Defaults to the
                ``OLLAMA_HOST`` env var, then ``http://localhost:11434``.
            model: Model name to request. Defaults to the ``OLLAMA_MODEL``
                env var, then ``qwen2.5-coder:7b`` (a code-specialized
                model, per CLAUDE.md -- not a general chat model).
        """
        self.host = (host or os.environ.get("OLLAMA_HOST", DEFAULT_OLLAMA_HOST)).rstrip("/")
        self.model = model or os.environ.get("OLLAMA_MODEL", DEFAULT_OLLAMA_MODEL)

    def generate(self, prompt: str, system: str | None = None, max_tokens: int = 1024) -> LLMResponse:
        """Send a completion request to the local Ollama server.

        Raises:
            LLMProviderError: If Ollama isn't running, the model isn't
                pulled, or the request otherwise fails.
        """
        payload = {
            "model": self.model,
            "prompt": prompt,
            "stream": False,
            "options": {"num_predict": max_tokens},
        }
        if system:
            payload["system"] = system

        start = time.perf_counter()
        try:
            response = requests.post(f"{self.host}/api/generate", json=payload, timeout=120)
        except requests.exceptions.ConnectionError as exc:
            raise LLMProviderError(
                f"Cannot connect to Ollama at {self.host}. Is Ollama running? "
                f"Start it with `ollama serve` and ensure the model is pulled: "
                f"`ollama pull {self.model}`."
            ) from exc
        except requests.exceptions.Timeout as exc:
            raise LLMProviderError(
                f"Ollama at {self.host} did not respond within the timeout."
            ) from exc
        elapsed_seconds = time.perf_counter() - start

        if response.status_code == 404:
            raise LLMProviderError(
                f"Model '{self.model}' not found on Ollama at {self.host}. "
                f"Pull it first: `ollama pull {self.model}`."
            )
        try:
            response.raise_for_status()
        except requests.exceptions.HTTPError as exc:
            raise LLMProviderError(f"Ollama request failed: {exc}") from exc

        data = response.json()
        # Ollama sets done_reason="length" when generation stopped because
        # num_predict (our max_tokens) was hit rather than the model
        # naturally finishing -- the truncation signal Task B5 needs.
        truncated = data.get("done_reason") == "length"
        return LLMResponse(text=data.get("response", "").strip(), truncated=truncated, elapsed_seconds=elapsed_seconds)


class AnthropicProvider(LLMProvider):
    """Anthropic Claude API backend via the official ``anthropic`` SDK."""

    def __init__(self, api_key: str | None = None, model: str | None = None) -> None:
        """Configure the Anthropic client.

        Args:
            api_key: API key to use. Defaults to the ``ANTHROPIC_API_KEY``
                env var.
            model: Model ID to request. Defaults to the ``ANTHROPIC_MODEL``
                env var, then the Haiku model CLAUDE.md specifies for
                final/cloud use.

        Raises:
            LLMProviderError: If no API key is available from either the
                argument or the environment.
        """
        self.api_key = api_key or os.environ.get("ANTHROPIC_API_KEY")
        if not self.api_key:
            raise LLMProviderError(
                "ANTHROPIC_API_KEY is not set. Add it to backend/.env "
                "(see .env.example) or export it in your environment."
            )
        self.model = model or os.environ.get("ANTHROPIC_MODEL", DEFAULT_ANTHROPIC_MODEL)
        self._client = anthropic.Anthropic(api_key=self.api_key)

    def generate(self, prompt: str, system: str | None = None, max_tokens: int = 1024) -> LLMResponse:
        """Send a completion request to the Claude API.

        Raises:
            LLMProviderError: If the API key is invalid, the network is
                unreachable, or the API returns an error status.
        """
        kwargs: dict = {
            "model": self.model,
            "max_tokens": max_tokens,
            "messages": [{"role": "user", "content": prompt}],
        }
        if system:
            kwargs["system"] = system

        start = time.perf_counter()
        try:
            response = self._client.messages.create(**kwargs)
        except anthropic.AuthenticationError as exc:
            raise LLMProviderError(
                "Anthropic API key was rejected. Check ANTHROPIC_API_KEY in backend/.env."
            ) from exc
        except anthropic.APIConnectionError as exc:
            # Covers network failures and request timeouts (the SDK raises
            # APITimeoutError, a subclass of APIConnectionError).
            raise LLMProviderError(f"Could not reach the Anthropic API: {exc}") from exc
        except anthropic.APIStatusError as exc:
            raise LLMProviderError(
                f"Anthropic API error ({exc.status_code}): {exc.message}"
            ) from exc
        elapsed_seconds = time.perf_counter() - start

        text_blocks = [block.text for block in response.content if block.type == "text"]
        text = "".join(text_blocks).strip()
        # stop_reason == "max_tokens" means the response was cut off by our
        # max_tokens cap rather than the model finishing naturally.
        truncated = response.stop_reason == "max_tokens"
        return LLMResponse(text=text, truncated=truncated, elapsed_seconds=elapsed_seconds)


def get_provider() -> LLMProvider:
    """Instantiate the LLM provider selected by the ``LLM_PROVIDER`` env var.

    Returns:
        An ``OllamaProvider`` or ``AnthropicProvider`` instance.

    Raises:
        LLMProviderError: If ``LLM_PROVIDER`` names an unknown provider, or
            the selected provider is misconfigured.
    """
    provider_name = os.environ.get("LLM_PROVIDER", "ollama").strip().lower()
    if provider_name == "ollama":
        return OllamaProvider()
    if provider_name == "anthropic":
        return AnthropicProvider()
    raise LLMProviderError(
        f"Unknown LLM_PROVIDER: {provider_name!r}. Set it to 'ollama' or 'anthropic' in backend/.env."
    )
