"""Endpoints HTTP."""

from __future__ import annotations

import time
from collections import defaultdict, deque

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field, field_validator

from ..analytics import metrics as m
from ..analytics.tools import ToolContext
from ..config import Settings, get_settings
from ..knowledge import KnowledgeBase, get_knowledge
from ..llm.agent import AnalystAgent
from ..llm.client import LLMClient, OpenRouterClient

router = APIRouter(prefix="/api")


class AskRequest(BaseModel):
    pregunta: str = Field(..., min_length=3)

    @field_validator("pregunta")
    @classmethod
    def _clean(cls, v: str) -> str:
        v = " ".join(v.split())
        if len(v) > get_settings().max_question_chars:
            raise ValueError(f"La pregunta supera {get_settings().max_question_chars} caracteres.")
        return v


def get_llm(settings: Settings = Depends(get_settings)) -> LLMClient:
    return OpenRouterClient(settings)


class _RateLimiter:
    """Límite simple por IP (en memoria). Suficiente para una demo; en serverless es por instancia."""

    def __init__(self) -> None:
        self.hits: dict[str, deque[float]] = defaultdict(deque)

    def check(self, key: str, limit: int) -> None:
        now = time.monotonic()
        q = self.hits[key]
        while q and now - q[0] > 60:
            q.popleft()
        if len(q) >= limit:
            raise HTTPException(429, "Demasiadas consultas seguidas. Espera un minuto.")
        q.append(now)


rate_limiter = _RateLimiter()


@router.get("/health")
def health(settings: Settings = Depends(get_settings)) -> dict:
    kb = get_knowledge()
    return {
        "status": "ok",
        "llm_configurado": settings.llm_configured,
        "modelo": settings.openrouter_model,
        "registros_ventas": int(len(kb.sales.df)),
        "fragmentos_documentos": len(kb.index.chunks),
    }


@router.get("/sources")
def sources() -> dict:
    kb = get_knowledge()
    return {
        "datos": m.dataset_overview(kb.sales.df),
        "documentos": kb.index.sources(),
        "errores_documentos": kb.document_errors,
        "calidad_datos": kb.sales.quality_report(),
    }


@router.post("/ask")
def ask(body: AskRequest, request: Request, settings: Settings = Depends(get_settings),
        llm: LLMClient = Depends(get_llm)) -> dict:
    rate_limiter.check(request.client.host if request.client else "anon", settings.rate_limit_per_minute)
    kb: KnowledgeBase = get_knowledge()
    agent = AnalystAgent(llm, max_steps=settings.max_agent_steps)
    return agent.answer(body.pregunta, ToolContext(sales=kb.sales, index=kb.index))
