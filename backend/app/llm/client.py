"""Cliente LLM sobre OpenRouter (API compatible con OpenAI).

`LLMClient` es una interfaz mínima para poder sustituirla por un doble en las pruebas.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from typing import Protocol

import openai

from ..config import Settings

logger = logging.getLogger(__name__)

EMPTY_RESPONSE_RETRIES = 2


class LLMError(RuntimeError):
    def __init__(self, message: str, status_code: int = 502):
        super().__init__(message)
        self.status_code = status_code


@dataclass
class ToolCall:
    id: str
    name: str
    arguments: str


@dataclass
class AssistantMessage:
    content: str | None
    tool_calls: list[ToolCall] = field(default_factory=list)
    model: str | None = None
    prompt_tokens: int = 0
    completion_tokens: int = 0
    cost_usd: float = 0.0

    def to_message(self) -> dict:
        msg: dict = {"role": "assistant", "content": self.content or ""}
        if self.tool_calls:
            msg["tool_calls"] = [{"id": tc.id, "type": "function",
                                  "function": {"name": tc.name, "arguments": tc.arguments}}
                                 for tc in self.tool_calls]
        return msg


class LLMClient(Protocol):
    def complete(self, messages: list[dict], tools: list[dict] | None) -> AssistantMessage: ...


class OpenRouterClient:
    def __init__(self, settings: Settings):
        if not settings.llm_configured:
            raise LLMError("Falta OPENROUTER_API_KEY. Configúrala en .env o en las variables de entorno.", 503)
        self.settings = settings
        self._client = openai.OpenAI(
            base_url=settings.openrouter_base_url,
            api_key=settings.openrouter_api_key,
            timeout=settings.llm_timeout_s,
            max_retries=2,
            default_headers={"X-Title": "Procesador PDF - Analista Brio"},
        )

    def complete(self, messages: list[dict], tools: list[dict] | None) -> AssistantMessage:
        models = self.settings.models
        if not models:
            raise LLMError("No hay modelos gratuitos configurados (usa modelos con sufijo ':free' o "
                           "ALLOW_PAID_MODELS=true).", 503)
        extra: dict = {"usage": {"include": True}}  # pide tokens y costo en la respuesta
        if len(models) > 1:
            extra["models"] = models  # fallback automático de OpenRouter
        kwargs: dict = {"model": models[0], "messages": messages, "temperature": 0.1, "extra_body": extra,
                        "max_tokens": self.settings.max_output_tokens}
        if tools:
            kwargs["tools"] = tools
            kwargs["tool_choice"] = "auto"
        response = None
        for attempt in range(1, EMPTY_RESPONSE_RETRIES + 2):
            try:
                response = self._client.chat.completions.create(**kwargs)
            except openai.AuthenticationError as exc:
                raise LLMError("La API key de OpenRouter es inválida o fue revocada.", 503) from exc
            except openai.RateLimitError as exc:
                raise LLMError("OpenRouter alcanzó el límite de uso del modelo gratuito. Intenta en unos segundos.",
                               429) from exc
            except openai.APITimeoutError as exc:
                raise LLMError("El modelo tardó demasiado en responder.", 504) from exc
            except openai.APIError as exc:
                # El detalle del proveedor puede incluir datos internos: se registra en el servidor y al
                # usuario solo se le muestra un mensaje genérico (OWASP LLM02).
                logger.warning("Error de OpenRouter (%s): %s", type(exc).__name__, exc)
                raise LLMError("El proveedor del modelo de IA devolvió un error. Intenta de nuevo en unos segundos.",
                               502) from exc
            if response.choices:
                break
            # OpenRouter puede responder 200 con un error del proveedor en el cuerpo (sin choices)
            logger.warning("Respuesta sin choices (intento %s): %s", attempt, getattr(response, "error", None))
        if response is None or not response.choices:
            raise LLMError("El proveedor LLM devolvió una respuesta vacía. Intenta de nuevo.", 502)
        message = response.choices[0].message
        calls = [ToolCall(tc.id, tc.function.name, tc.function.arguments or "{}")
                 for tc in (message.tool_calls or []) if getattr(tc, "function", None)]
        usage = response.usage
        return AssistantMessage(
            content=message.content, tool_calls=calls, model=response.model,
            prompt_tokens=getattr(usage, "prompt_tokens", 0) or 0,
            completion_tokens=getattr(usage, "completion_tokens", 0) or 0,
            cost_usd=float(getattr(usage, "cost", 0) or 0),  # OpenRouter informa el costo real
        )


def to_tool_message(call: ToolCall, result: str) -> dict:
    return {"role": "tool", "tool_call_id": call.id, "name": call.name, "content": result}
