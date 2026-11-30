"""Fachada de la aplicación: lo que la interfaz necesita, sin conocer los detalles internos."""

from __future__ import annotations

from .analytics.tools import ToolContext
from .config import get_settings
from .knowledge import get_knowledge
from .llm.agent import AnalystAgent, EventCallback
from .llm.client import LLMClient, OpenRouterClient


def make_llm() -> LLMClient:
    """Crea el cliente LLM. Las pruebas lo sustituyen por un doble."""
    return OpenRouterClient(get_settings())


def ask(question: str, on_event: EventCallback | None = None) -> dict:
    question = " ".join(question.split())
    settings = get_settings()
    if len(question) < 3:
        raise ValueError("Escribe una pregunta un poco más larga.")
    if len(question) > settings.max_question_chars:
        raise ValueError(f"La pregunta supera {settings.max_question_chars} caracteres.")
    kb = get_knowledge()
    agent = AnalystAgent(make_llm(), max_steps=settings.max_agent_steps)
    return agent.answer(question, ToolContext(sales=kb.sales, index=kb.index), on_event=on_event)
