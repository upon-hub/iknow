"""LLM boundary.

This is the ONLY module permitted to import a provider SDK (CLAUDE.md invariant:
"No direct provider SDK imports in business logic"). Business logic depends on the
``LLMClient`` Protocol, not on Anthropic.

Four implementations:
- ``AnthropicClient``  — real calls to Anthropic (lazy SDK import; needs an API key).
- ``OpenAIClient``     — real calls to OpenAI (lazy SDK import; needs an API key).
- ``AzureChatClient``  — real calls to Azure Foundry / Azure OpenAI-compatible chat.
- ``StubLLMClient``    — deterministic, offline; lets the pipeline + metrics be
  tested with no network and no secret.
"""

from __future__ import annotations

import asyncio
import json
import re
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any, Protocol, runtime_checkable

_JSON_FENCE = re.compile(r"```(?:json)?\s*(\{.*?\})\s*```", re.DOTALL)
_FIRST_OBJECT = re.compile(r"\{.*\}", re.DOTALL)


@dataclass(frozen=True)
class TokenUsage:
    """Tokens consumed by one call.

    ``estimated`` is True when the provider reported nothing and the count came
    from a character heuristic — reports surface that rather than presenting a
    guess as a measurement.
    """

    input_tokens: int = 0
    output_tokens: int = 0
    estimated: bool = False

    @property
    def total(self) -> int:
        return self.input_tokens + self.output_tokens


def _usage_from_anthropic(resp: Any) -> TokenUsage:
    usage = getattr(resp, "usage", None)
    if usage is None:
        return TokenUsage(estimated=True)
    return TokenUsage(
        input_tokens=int(getattr(usage, "input_tokens", 0) or 0),
        output_tokens=int(getattr(usage, "output_tokens", 0) or 0),
    )


def _usage_from_openai(resp: Any) -> TokenUsage:
    usage = getattr(resp, "usage", None)
    if usage is None:
        return TokenUsage(estimated=True)
    return TokenUsage(
        input_tokens=int(getattr(usage, "prompt_tokens", 0) or 0),
        output_tokens=int(getattr(usage, "completion_tokens", 0) or 0),
    )


def parse_json_object(text: str) -> dict[str, Any]:
    """Best-effort extraction of a single JSON object from a model response.

    Tolerates markdown fences and leading/trailing prose. Raises ValueError if no
    parseable object is found, so callers can fail loudly rather than silently
    mis-grade.
    """
    text = text.strip()
    for candidate in (text, _extract(_JSON_FENCE, text), _extract(_FIRST_OBJECT, text)):
        if not candidate:
            continue
        try:
            obj = json.loads(candidate)
        except json.JSONDecodeError:
            continue
        if isinstance(obj, dict):
            return obj
    raise ValueError(f"No JSON object found in model response: {text[:200]!r}")


def _extract(pattern: re.Pattern[str], text: str) -> str | None:
    match = pattern.search(text)
    return match.group(1) if match and match.groups() else (match.group(0) if match else None)


@runtime_checkable
class LLMClient(Protocol):
    """Minimal surface the marking pipeline needs."""

    async def complete(
        self, *, system: str, prompt: str, model: str
    ) -> str: ...

    async def complete_json(
        self, *, system: str, prompt: str, model: str
    ) -> dict[str, Any]: ...


@runtime_checkable
class SupportsUsage(Protocol):
    """Optional extension: a client that can report what a call actually cost.

    Kept separate from ``LLMClient`` so business logic keeps depending on the
    two-method surface; only the metering wrapper looks for this.
    """

    async def complete_with_usage(
        self, *, system: str, prompt: str, model: str
    ) -> tuple[str, TokenUsage]: ...

    async def complete_json_with_usage(
        self, *, system: str, prompt: str, model: str
    ) -> tuple[dict[str, Any], TokenUsage]: ...


class AnthropicClient:
    """Real Anthropic client. SDK imported lazily so the stub path needs no install."""

    def __init__(self, api_key: str, *, temperature: float = 0.0, max_tokens: int = 1024) -> None:
        from anthropic import AsyncAnthropic  # lazy: keep SDK out of import graph

        self._client = AsyncAnthropic(api_key=api_key)
        self._temperature = temperature
        self._max_tokens = max_tokens

    async def _create(self, system: str, prompt: str, model: str) -> tuple[str, TokenUsage]:
        resp = await self._client.messages.create(
            model=model,
            max_tokens=self._max_tokens,
            temperature=self._temperature,
            system=system,
            messages=[{"role": "user", "content": prompt}],
        )
        text = "".join(block.text for block in resp.content if block.type == "text")
        return text, _usage_from_anthropic(resp)

    async def complete(self, *, system: str, prompt: str, model: str) -> str:
        text, _ = await self._create(system, prompt, model)
        return text

    async def complete_json(self, *, system: str, prompt: str, model: str) -> dict[str, Any]:
        text, _ = await self._create(system, prompt, model)
        return parse_json_object(text)

    async def complete_with_usage(
        self, *, system: str, prompt: str, model: str
    ) -> tuple[str, TokenUsage]:
        return await self._create(system, prompt, model)

    async def complete_json_with_usage(
        self, *, system: str, prompt: str, model: str
    ) -> tuple[dict[str, Any], TokenUsage]:
        text, usage = await self._create(system, prompt, model)
        return parse_json_object(text), usage


class OpenAIClient:
    """Real OpenAI client. SDK imported lazily so the stub path needs no install.

    Implements the same ``LLMClient`` Protocol as ``AnthropicClient``; the marking
    pipeline is unaware of which provider answered. System + prompt are mapped to
    OpenAI's chat messages format (system role, then user role).
    """

    def __init__(self, api_key: str, *, temperature: float = 0.0, max_tokens: int = 1024) -> None:
        from openai import AsyncOpenAI  # lazy: keep SDK out of import graph

        self._client = AsyncOpenAI(api_key=api_key)
        self._temperature = temperature
        self._max_tokens = max_tokens

    async def _create(self, system: str, prompt: str, model: str) -> tuple[str, TokenUsage]:
        resp = await self._client.chat.completions.create(
            model=model,
            max_tokens=self._max_tokens,
            temperature=self._temperature,
            messages=[
                {"role": "system", "content": system},
                {"role": "user", "content": prompt},
            ],
        )
        return resp.choices[0].message.content or "", _usage_from_openai(resp)

    async def complete(self, *, system: str, prompt: str, model: str) -> str:
        text, _ = await self._create(system, prompt, model)
        return text

    async def complete_json(self, *, system: str, prompt: str, model: str) -> dict[str, Any]:
        text, _ = await self._create(system, prompt, model)
        return parse_json_object(text)

    async def complete_with_usage(
        self, *, system: str, prompt: str, model: str
    ) -> tuple[str, TokenUsage]:
        return await self._create(system, prompt, model)

    async def complete_json_with_usage(
        self, *, system: str, prompt: str, model: str
    ) -> tuple[dict[str, Any], TokenUsage]:
        text, usage = await self._create(system, prompt, model)
        return parse_json_object(text), usage


class AzureChatClient:
    """Azure AI Foundry chat client for tutoring / grading calls.

    Azure AI Foundry exposes an OpenAI-compatible chat-completions endpoint at
    ``{endpoint}/openai/v1``. The standard ``openai.OpenAI`` client is used (not
    ``AzureOpenAI``) because the Foundry endpoint is OpenAI-compatible, not Azure
    OpenAI — ``AzureOpenAI`` constructs ``/openai/deployments/{model}/`` URLs that
    double the path and return 404.
    """

    def __init__(
        self,
        azure_endpoint: str,
        api_key: str,
        *,
        temperature: float = 0.0,
        max_tokens: int = 1024,
    ) -> None:
        from openai import OpenAI  # lazy: keep SDK out of import graph

        self._client = OpenAI(
            api_key=api_key,
            base_url=azure_endpoint.rstrip("/"),
        )
        self._temperature = temperature
        self._max_tokens = max_tokens

    async def _create(self, system: str, prompt: str, model: str) -> tuple[str, TokenUsage]:
        def _call() -> Any:
            return self._client.chat.completions.create(
                model=model,
                max_completion_tokens=self._max_tokens,
                temperature=self._temperature,
                messages=[
                    {"role": "system", "content": system},
                    {"role": "user", "content": prompt},
                ],
            )

        resp = await asyncio.to_thread(_call)
        return resp.choices[0].message.content or "", _usage_from_openai(resp)

    async def complete(self, *, system: str, prompt: str, model: str) -> str:
        text, _ = await self._create(system, prompt, model)
        return text

    async def complete_json(self, *, system: str, prompt: str, model: str) -> dict[str, Any]:
        text, _ = await self._create(system, prompt, model)
        return parse_json_object(text)

    async def complete_with_usage(
        self, *, system: str, prompt: str, model: str
    ) -> tuple[str, TokenUsage]:
        return await self._create(system, prompt, model)

    async def complete_json_with_usage(
        self, *, system: str, prompt: str, model: str
    ) -> tuple[dict[str, Any], TokenUsage]:
        text, usage = await self._create(system, prompt, model)
        return parse_json_object(text), usage


class AzureVisionClient:
    """Azure AI Foundry vision client for image evaluation.

    The ``openai.OpenAI`` client (not ``AzureOpenAI``) is used because Azure AI
    Foundry exposes an OpenAI-compatible endpoint — ``AzureOpenAI`` would construct
    ``/openai/deployments/{model}/`` URLs that 404 on the Foundry endpoint.
    """

    def __init__(
        self,
        azure_endpoint: str,
        api_key: str,
        deployment_name: str = "gpt-5.4-nano",
        *,
        max_tokens: int = 1024,
    ) -> None:
        from openai import OpenAI  # lazy: keep SDK out of import graph

        self._client = OpenAI(
            api_key=api_key,
            base_url=azure_endpoint.rstrip("/"),
        )
        self._deployment_name = deployment_name
        self._max_tokens = max_tokens

    async def complete_vision_with_usage(
        self, *, system: str, prompt: str, image_base64: str, model: str
    ) -> tuple[str, TokenUsage]:
        """Vision call that also reports what it cost, for the usage ledger."""

        selected_model = model or self._deployment_name

        def _call() -> Any:
            return self._client.chat.completions.create(
                model=selected_model,
                max_completion_tokens=self._max_tokens,
                messages=[
                    {"role": "system", "content": system},
                    {
                        "role": "user",
                        "content": [
                            {"type": "text", "text": prompt},
                            {
                                "type": "image_url",
                                "image_url": {
                                    "url": f"data:image/jpeg;base64,{image_base64}",
                                },
                            },
                        ],
                    },
                ],
            )

        resp = await asyncio.to_thread(_call)
        return resp.choices[0].message.content or "", _usage_from_openai(resp)

    async def complete_vision(
        self, *, system: str, prompt: str, image_base64: str, model: str
    ) -> str:
        text, _ = await self.complete_vision_with_usage(
            system=system, prompt=prompt, image_base64=image_base64, model=model
        )
        return text


class StubLLMClient:
    """Deterministic offline client.

    Routes each call to a handler keyed by model id, so tests can script extractor
    vs grader behaviour independently. Handlers receive (system, prompt) and return
    the dict the real model would have produced.
    """

    def __init__(self, handlers: dict[str, Callable[[str, str], dict[str, Any]]]) -> None:
        self._handlers = handlers
        self.calls: list[tuple[str, str, str]] = []  # (model, system, prompt)

    async def complete(self, *, system: str, prompt: str, model: str) -> str:
        result = await self.complete_json(system=system, prompt=prompt, model=model)
        for key in ("response", "answer", "content", "reply", "text"):
            value = result.get(key)
            if isinstance(value, str) and value.strip():
                return value.strip()
        if len(result) == 1:
            value = next(iter(result.values()))
            if isinstance(value, str):
                return value.strip()
        return "I'm not sure how to answer that. Try asking for a hint or a practice question."

    async def complete_json(self, *, system: str, prompt: str, model: str) -> dict[str, Any]:
        self.calls.append((model, system, prompt))
        handler = self._handlers.get(model) or self._handlers.get("*")
        if handler is None:
            raise KeyError(f"StubLLMClient has no handler for model {model!r}")
        return handler(system, prompt)
