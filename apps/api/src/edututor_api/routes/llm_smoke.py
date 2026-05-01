from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from edututor_api.llm import client as llm_client

router = APIRouter(tags=["llm"])


class LLMSmokeResponse(BaseModel):
    role: str
    model: str
    response: str


@router.get("/llm-smoke", response_model=LLMSmokeResponse)
async def llm_smoke() -> LLMSmokeResponse:
    try:
        result = await llm_client.generate(
            role="classifier",
            prompt="Reply with the single word: ok",
        )
    except llm_client.LLMNotConfigured as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    except llm_client.LLMError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc
    return LLMSmokeResponse(
        role="classifier",
        model=result.model,
        response=result.text,
    )
