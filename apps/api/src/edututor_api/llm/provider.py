"""LLM provider factory.

Single place that decides which ``LLMClient`` the app runs on:
  * real OpenAI client when ``llm_provider == "openai"`` or ``OPENAI_API_KEY`` is set;
  * real Azure Foundry client when ``llm_provider == "azure"`` or
    ``AZURE_FOUNDRY_API_KEY`` is set;
  * real Anthropic client when ``llm_provider == "anthropic"`` or
    ``ANTHROPIC_API_KEY`` is set;
  * offline HeuristicLLMClient otherwise (so the demo runs with zero secrets).

Keeps that branch out of the request path and the orchestrator.
"""

from __future__ import annotations

import os

from edututor_api.config import settings
from edututor_api.llm.client import (
    AnthropicClient,
    AzureChatClient,
    AzureVisionClient,
    LLMClient,
    OpenAIClient,
)
from edututor_api.llm.heuristic import HeuristicLLMClient


def _azure_models() -> tuple[str, str, str]:
    chat = (
        os.getenv("AZURE_FOUNDRY_MODEL_CHAT")
        or os.getenv("AZURE_FOUNDRY_MODEL")
        or "gpt-5.4-nano"
    )
    extract = (
        os.getenv("AZURE_FOUNDRY_MODEL_EXTRACT")
        or os.getenv("AZURE_FOUNDRY_MODEL")
        or "gpt-5.4-nano"
    )
    grade = (
        os.getenv("AZURE_FOUNDRY_MODEL_GRADE")
        or os.getenv("AZURE_FOUNDRY_MODEL")
        or "gpt-5.4-mini"
    )
    return chat, extract, grade


def build_llm() -> tuple[LLMClient, str, str, str, bool, str]:
    """Return (client, chat_model, extract_model, grade_model, is_live, provider_name).

    ``is_live`` is True only when a real provider key is configured — the UI shows a
    badge so a demo audience knows whether grading is live or offline heuristic.

    Provider selection precedence:
      1. Explicit ``llm_provider`` setting (``"openai"`` / ``"azure"`` / ``"anthropic"``).
      2. ``openai_api_key`` set  -> OpenAI (live).
      3. ``azure_foundry_api_key`` set -> Azure Foundry (live).
      4. ``anthropic_api_key`` set -> Anthropic (live).
      5. Otherwise -> offline heuristic.
    """
    provider = (settings.llm_provider or "").strip().lower() or None

    if provider == "openai" or (provider is None and settings.openai_api_key):
        openai_client = OpenAIClient(
            settings.openai_api_key or "",
            temperature=settings.temperature,
            max_tokens=settings.max_tokens,
        )
        return (
            openai_client,
            settings.model_chat,
            settings.model_extract,
            settings.model_grade,
            True,
            "openai",
        )

    if provider == "azure" or (provider is None and settings.azure_foundry_api_key):
        azure_client = AzureChatClient(
            os.getenv("AZURE_FOUNDRY_BASE_URL") or settings.azure_foundry_base_url or "",
            os.getenv("AZURE_FOUNDRY_API_KEY") or settings.azure_foundry_api_key or "",
            temperature=settings.temperature,
            max_tokens=settings.max_tokens,
        )
        chat_model, extract_model, grade_model = _azure_models()
        return azure_client, chat_model, extract_model, grade_model, True, "azure-foundry"

    if provider == "anthropic" or (provider is None and settings.anthropic_api_key):
        anthropic_client = AnthropicClient(
            settings.anthropic_api_key or "",
            temperature=settings.temperature,
            max_tokens=settings.max_tokens,
        )
        return (
            anthropic_client,
            settings.model_chat,
            settings.model_extract,
            settings.model_grade,
            True,
            "anthropic",
        )

    heuristic = HeuristicLLMClient(extract_model="extract", grade_model="grade")
    return heuristic, "chat", "extract", "grade", False, "offline-heuristic"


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
        deployment_name=deployment_name or "gpt-5.4-nano",
    )
