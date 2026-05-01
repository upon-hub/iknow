"""Single-entry LLM client. Business logic must call through here, never SDKs directly.

Per CLAUDE.md and decision #14 (2026-04-30):
- Ollama Cloud Pro is primary.
- Anthropic / OpenAI / Gemini branches are stubbed for resilience-only fallback.
- All prompts are pseudonymised before send (PII stripped). Phase 0 stub is a no-op.
"""

from dataclasses import dataclass

from edututor_api.config import settings
from edututor_api.llm.routing import model_for_role


class LLMError(RuntimeError):
    """Generic LLM call failure."""


class LLMNotConfigured(LLMError):
    """Raised when no LLM provider is configured for the requested role."""


@dataclass(frozen=True)
class LLMResult:
    model: str
    text: str


def _pseudonymise(prompt: str) -> str:
    """Strip PII from a prompt before sending to a hosted LLM.

    Phase 0: pass-through. Phase 1 wires real pseudonymisation once student records exist.
    """
    return prompt


async def generate(
    role: str,
    prompt: str,
    *,
    max_tokens: int = 256,
    temperature: float = 0.0,
) -> LLMResult:
    if not settings.ollama_api_key:
        raise LLMNotConfigured(
            "OLLAMA_API_KEY is not set. See docs/PHASE0_CLOUD_SETUP.md §4."
        )

    model = model_for_role(role)
    safe_prompt = _pseudonymise(prompt)

    from ollama import AsyncClient

    client = AsyncClient(
        host=settings.ollama_host,
        headers={"Authorization": f"Bearer {settings.ollama_api_key}"},
    )
    try:
        result = await client.generate(
            model=model,
            prompt=safe_prompt,
            options={"temperature": temperature, "num_predict": max_tokens},
            stream=False,
        )
    except Exception as exc:
        raise LLMError(f"Ollama call failed: {exc}") from exc

    text = result.get("response", "") if isinstance(result, dict) else getattr(result, "response", "")
    return LLMResult(model=model, text=text)
