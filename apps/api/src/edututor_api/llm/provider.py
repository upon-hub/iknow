"""LLM provider factory.

Single place that decides which ``LLMClient`` the app runs on:
  * real OpenAI client when ``llm_provider == "openai"`` or ``OPENAI_API_KEY`` is set;
  * real Anthropic client when ``ANTHROPIC_API_KEY`` is set;
  * offline HeuristicLLMClient otherwise (so the demo runs with zero secrets).

Keeps that branch out of the request path and the orchestrator.
"""

from __future__ import annotations

import os

from edututor_api.config import settings
from edututor_api.llm.client import AnthropicClient, AzureVisionClient, LLMClient, OpenAIClient
from edututor_api.llm.heuristic import HeuristicLLMClient


def build_llm() -> tuple[LLMClient, str, str, bool]:
    """Return (client, extract_model, grade_model, is_live).

    ``is_live`` is True only when a real provider key is configured — the UI shows a
    badge so a demo audience knows whether grading is live or offline heuristic.

    Provider selection precedence:
      1. Explicit ``llm_provider`` setting (``"openai"`` / ``"anthropic"``).
      2. ``openai_api_key`` set  -> OpenAI (live).
      3. ``anthropic_api_key`` set -> Anthropic (live).
      4. Otherwise -> offline heuristic.
    """
    provider = (settings.llm_provider or "").strip().lower() or None

    if provider == "openai" or (provider is None and settings.openai_api_key):
        client = OpenAIClient(
            settings.openai_api_key or "",
            temperature=settings.temperature,
            max_tokens=settings.max_tokens,
        )
        return client, settings.model_extract, settings.model_grade, True

    if provider == "anthropic" or (provider is None and settings.anthropic_api_key):
        client = AnthropicClient(
            settings.anthropic_api_key or "",
            temperature=settings.temperature,
            max_tokens=settings.max_tokens,
        )
        return client, settings.model_extract, settings.model_grade, True

    heuristic = HeuristicLLMClient(extract_model="extract", grade_model="grade")
    return heuristic, "extract", "grade", False



def build_vision_client() -> AzureVisionClient | None:
    """Return an Azure Foundry vision client when the required env is configured."""
    api_key = os.getenv("AZURE_FOUNDRY_API_KEY") or settings.azure_foundry_api_key
    azure_endpoint = os.getenv("AZURE_FOUNDRY_BASE_URL") or settings.azure_foundry_base_url
    deployment_name = os.getenv("AZURE_FOUNDRY_VISION_MODEL") or settings.azure_foundry_vision_model

    if not api_key or not azure_endpoint:
        return None

    return AzureVisionClient(
        azure_endpoint=azure_endpoint,
        api_key=api_key,
        deployment_name=deployment_name or "gpt-5-nano",
    )
