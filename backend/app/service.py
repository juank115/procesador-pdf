"""Fachada de la aplicación: lo que la interfaz necesita, sin conocer los detalles internos."""

from __future__ import annotations

from functools import lru_cache

from . import security
from .analytics.tools import ToolContext
from .config import get_settings
from .knowledge import get_knowledge
from .llm.agent import AnalystAgent, EventCallback
from .llm.client import LLMClient, LLMError, OpenRouterClient


def make_llm() -> LLMClient:
    """Crea el cliente LLM. Las pruebas lo sustituyen por un doble."""
    return OpenRouterClient(get_settings())


@lru_cache
def rate_limiter() -> security.RateLimiter:
    s = get_settings()
    return security.RateLimiter(s.rate_limit_questions, s.rate_limit_window_s)


@lru_cache
def usage_budget() -> security.UsageBudget:
    s = get_settings()
    return security.UsageBudget(s.daily_max_questions, s.daily_budget_usd)


def ask(question: str, on_event: EventCallback | None = None, session_id: str = "anonimo") -> dict:
    question = " ".join(question.split())
    settings = get_settings()
    if len(question) < 3:
        raise ValueError("Escribe una pregunta un poco más larga.")
    if len(question) > settings.max_question_chars:
        raise ValueError(f"La pregunta supera {settings.max_question_chars} caracteres.")
    # OWASP LLM10: límite por sesión y presupuesto diario antes de gastar una sola llamada al modelo
    wait = rate_limiter().check(session_id)
    if wait:
        raise LLMError(f"Hiciste muchas preguntas seguidas. Espera {wait:.0f} segundos e intenta de nuevo.", 429)
    blocked = usage_budget().check()
    if blocked:
        raise LLMError(blocked, 429)
    kb = get_knowledge()
    agent = AnalystAgent(make_llm(), max_steps=settings.max_agent_steps, max_tool_calls=settings.max_tool_calls,
                         max_tool_result_chars=settings.max_tool_result_chars)
    result = agent.answer(question, ToolContext(sales=kb.sales, index=kb.index), on_event=on_event)
    usage_budget().add_cost(result["uso"]["costo_usd"])
    return result
