"""LLM provider factory.

Single place that decides which ``LLMClient`` the app runs on:
  * real Anthropic client when ANTHROPIC_API_KEY is set;
  * offline HeuristicLLMClient otherwise (so the demo runs with zero secrets).

Keeps that branch out of the request path and the orchestrator.
"""

from __future__ import annotations

from edututor_api.config import settings
from edututor_api.llm.client import AnthropicClient, LLMClient
from edututor_api.llm.heuristic import HeuristicLLMClient


def build_llm() -> tuple[LLMClient, str, str, bool]:
    """Return (client, extract_model, grade_model, is_live).

    ``is_live`` is True only when a real provider key is configured — the UI shows a
    badge so a demo audience knows whether grading is live Claude or offline heuristic.
    """
    if settings.anthropic_api_key:
        client = AnthropicClient(
            settings.anthropic_api_key,
            temperature=settings.temperature,
            max_tokens=settings.max_tokens,
        )
        return client, settings.model_extract, settings.model_grade, True

    heuristic = HeuristicLLMClient(extract_model="extract", grade_model="grade")
    return heuristic, "extract", "grade", False
