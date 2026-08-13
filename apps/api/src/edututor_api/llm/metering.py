"""Metering decorator around the LLM boundary.

Every provider call is attributed to a user, a surface and an operation so the
admin console can answer "who spent what, on which model". Threading that
attribution through every call site would touch the whole marking pipeline, so
it travels in a :class:`contextvars.ContextVar` that the request layer sets once
per request — which is also correct under asyncio concurrency, where a plain
module global would cross-attribute two students' turns.

The wrapper implements the same ``LLMClient`` protocol as what it wraps, so
business logic is unchanged and unaware. Where the inner client can report real
token counts (``SupportsUsage``) those are used; otherwise the text is measured
with a character heuristic and the row is flagged ``estimated``.
"""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass, replace
from typing import Any

from edututor_api.llm.client import LLMClient, SupportsUsage, TokenUsage


@dataclass(frozen=True)
class UsageAttribution:
    """Who to bill this call to, and under which modality."""

    user_id: str | None = None
    surface: str = "text"
    operation: str = "chat"
    pack_id: str | None = None


# Unattributed work (a worker, a script) records against no user.
_UNATTRIBUTED = UsageAttribution()

# The default is None rather than the record itself: a ContextVar default is
# shared by every context, so it must not be a value anything could mutate.
_ATTRIBUTION: ContextVar[UsageAttribution | None] = ContextVar(
    "llm_usage_attribution", default=None
)


def current_attribution() -> UsageAttribution:
    """Attribution in force for the running task."""

    return _ATTRIBUTION.get() or _UNATTRIBUTED


@contextmanager
def usage_context(
    *,
    user_id: str | None = None,
    surface: str = "text",
    operation: str = "chat",
    pack_id: str | None = None,
) -> Iterator[None]:
    """Attribute every LLM call made inside the block."""

    token = _ATTRIBUTION.set(
        UsageAttribution(
            user_id=user_id, surface=surface, operation=operation, pack_id=pack_id
        )
    )
    try:
        yield
    finally:
        _ATTRIBUTION.reset(token)


@contextmanager
def operation(name: str) -> Iterator[None]:
    """Narrow the operation label without disturbing the rest of the attribution.

    Lets the marking pipeline distinguish its extract call from its grade call
    while both stay attributed to the same student and surface.
    """

    token = _ATTRIBUTION.set(replace(current_attribution(), operation=name))
    try:
        yield
    finally:
        _ATTRIBUTION.reset(token)


class MeteredLLMClient:
    """Wraps an ``LLMClient`` and writes one usage row per call."""

    def __init__(self, inner: LLMClient, *, provider_name: str) -> None:
        self._inner = inner
        self._provider = provider_name

    # The tests reach through to the wrapped client (e.g. to assert on a stub's
    # recorded calls, or to monkeypatch ``complete``); keep it reachable.
    @property
    def inner(self) -> LLMClient:
        return self._inner

    def __getattr__(self, item: str) -> Any:
        # Anything not part of the LLM protocol (stub helpers, ``calls``) falls
        # through to the wrapped client.
        return getattr(self._inner, item)

    async def complete(self, *, system: str, prompt: str, model: str) -> str:
        inner = self._inner
        if isinstance(inner, SupportsUsage):
            text, usage = await inner.complete_with_usage(
                system=system, prompt=prompt, model=model
            )
        else:
            text = await inner.complete(system=system, prompt=prompt, model=model)
            usage = _estimate(system, prompt, text)
        await self._record(model, usage)
        return text

    async def complete_json(self, *, system: str, prompt: str, model: str) -> dict[str, Any]:
        inner = self._inner
        if isinstance(inner, SupportsUsage):
            payload, usage = await inner.complete_json_with_usage(
                system=system, prompt=prompt, model=model
            )
        else:
            payload = await inner.complete_json(system=system, prompt=prompt, model=model)
            usage = _estimate(system, prompt, str(payload))
        await self._record(model, usage)
        return payload

    async def _record(self, model: str, usage: TokenUsage) -> None:
        from edututor_api.services.token_usage import record_usage

        attribution = current_attribution()
        await record_usage(
            user_id=attribution.user_id,
            provider=self._provider,
            model=model,
            input_tokens=usage.input_tokens,
            output_tokens=usage.output_tokens,
            surface=attribution.surface,
            operation=attribution.operation,
            pack_id=attribution.pack_id,
            estimated=usage.estimated,
        )


def _estimate(system: str, prompt: str, output: str) -> TokenUsage:
    from edututor_api.services.token_usage import estimate_tokens

    return TokenUsage(
        input_tokens=estimate_tokens(system) + estimate_tokens(prompt),
        output_tokens=estimate_tokens(output),
        estimated=True,
    )
