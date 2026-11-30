"""Agente analista: bucle de tool-calling + validación + verificación numérica."""

from __future__ import annotations

import json
import logging
import time
from typing import Callable

from ..analytics import metrics as m
from ..analytics.tools import TOOL_SCHEMAS, ToolContext
from . import prompts
from .client import LLMClient, LLMError, to_tool_message
from .guardrails import parse_answer, strip_invalid_sources, verify_answer
from .schemas import LLMAnswer

logger = logging.getLogger(__name__)

# on_event(tipo, detalle): tipo ∈ {"pensando", "herramienta", "verificando", "corrigiendo"}
EventCallback = Callable[[str, str], None]


def describe_tool(name: str, arguments: str) -> str:
    """Descripción en lenguaje simple de una llamada a herramienta, para mostrar el progreso en la UI."""
    try:
        a = json.loads(arguments) if arguments else {}
    except json.JSONDecodeError:
        a = {}
    if not isinstance(a, dict):
        a = {}
    metric = m.METRIC_LABELS.get(a.get("metrica", ""), a.get("metrica", "los datos"))
    if name == "comparar_periodos":
        groups = ", ".join(m.DIMENSION_LABELS.get(g, g) for g in a.get("agrupar_por") or [])
        return (f"Comparando {metric} entre {a.get('periodo_a', '')} y {a.get('periodo_b', '')}"
                + (f" por {groups}" if groups else ""))
    if name == "agregar":
        return f"Calculando {metric}" + (f" en {a['periodo']}" if a.get("periodo") else "")
    if name == "tendencia":
        return f"Revisando la evolución de {metric}"
    if name == "buscar_documentos":
        return f"Buscando en los documentos: «{a.get('consulta', '')}»"
    if name == "reporte_calidad_datos":
        return "Revisando la calidad de los datos"
    return "Consultando los datos"


class AnalystAgent:
    def __init__(self, llm: LLMClient, max_steps: int = 6):
        self.llm = llm
        self.max_steps = max_steps

    def _system_prompt(self, ctx: ToolContext) -> str:
        metrics = {k: v.description for k, v in m.METRICS.items()}
        return prompts.build_system_prompt(m.dataset_overview(ctx.df), metrics, ctx.index.sources())

    def answer(self, question: str, ctx: ToolContext, on_event: EventCallback | None = None) -> dict:
        started = time.perf_counter()

        def emit(kind: str, detail: str) -> None:
            if on_event:
                try:
                    on_event(kind, detail)
                except Exception:  # noqa: BLE001 - la UI nunca debe romper el análisis
                    logger.exception("Fallo en on_event")

        messages: list[dict] = [
            {"role": "system", "content": self._system_prompt(ctx)},
            {"role": "user", "content": question},
        ]
        nudged = json_retry = repaired = False
        model_used = None
        final: LLMAnswer | None = None
        verification = None
        usage = {"llamadas_llm": 0, "tokens_entrada": 0, "tokens_salida": 0, "costo_usd": 0.0}

        for step in range(self.max_steps + 3):  # +3: margen para correcciones de formato/verificación
            tools = TOOL_SCHEMAS if step < self.max_steps else None
            if tools is None and messages[-1].get("content") != prompts.FINAL_NOW:
                messages.append({"role": "user", "content": prompts.FINAL_NOW})
            emit("pensando", "El modelo está analizando la evidencia")
            reply = self.llm.complete(messages, tools)
            model_used = reply.model or model_used
            usage["llamadas_llm"] += 1
            usage["tokens_entrada"] += reply.prompt_tokens
            usage["tokens_salida"] += reply.completion_tokens
            usage["costo_usd"] = round(usage["costo_usd"] + reply.cost_usd, 6)

            if reply.tool_calls and tools:
                messages.append(reply.to_message())
                for call in reply.tool_calls:
                    emit("herramienta", describe_tool(call.name, call.arguments))
                    messages.append(to_tool_message(call, ctx.run(call.name, call.arguments)))
                continue

            if not ctx.trace and not nudged:
                nudged = True
                messages += [reply.to_message(), {"role": "user", "content": prompts.REQUIRE_TOOLS}]
                continue

            parsed = parse_answer(reply.content)
            if parsed is None:
                if json_retry:
                    raise LLMError("El modelo no devolvió una respuesta con el formato esperado.", 502)
                json_retry = True
                messages += [reply.to_message(), {"role": "user", "content": prompts.REQUIRE_JSON}]
                continue

            emit("verificando", "Comprobando que cada cifra de la respuesta salga de los datos")
            evidence = {k: v.to_dict() for k, v in ctx.evidence.items()}
            verification = verify_answer(parsed, evidence)
            final = parsed
            if verification.numeros_no_verificados and not repaired:
                repaired = True
                emit("corrigiendo", "Corrigiendo cifras que no se pudieron comprobar")
                messages += [reply.to_message(),
                             {"role": "user", "content": prompts.repair_numbers(verification.numeros_no_verificados)}]
                continue
            break

        if final is None or verification is None:
            raise LLMError("El modelo no logró completar la respuesta.", 502)

        final = strip_invalid_sources(final, set(ctx.evidence))
        cited = {s for item in [*final.hechos, *final.hipotesis, *final.contradicciones] for s in item.fuentes}
        evidence_list = sorted(ctx.evidence.values(), key=lambda e: (e.id not in cited, e.id[0], int(e.id[1:])))
        # Alerta determinista: si se consultaron documentos y alguno contiene una instrucción dirigida a una IA,
        # se avisa al usuario aunque ese fragmento no se haya recuperado en esta búsqueda.
        searched = any(t["herramienta"] == "buscar_documentos" and t.get("ok") for t in ctx.trace)
        retrieved = {e.id for e in ctx.evidence.values() if e.tipo == "documento" and e.contenido.get("sospechoso")}
        alerts = ([{"id": c.id, "archivo": c.source, "ubicacion": c.location, "motivo": c.flag_reason,
                    "recuperado": c.id in retrieved} for c in ctx.index.flagged()]
                  if searched or retrieved else [])
        return {
            "pregunta": question,
            "alertas": alerts,
            "respuesta": final.model_dump(),
            "evidencia": [{**e.to_dict(), "citada": e.id in cited} for e in evidence_list],
            "verificacion": verification.to_dict(),
            "traza": ctx.trace,
            "modelo": model_used,
            "uso": usage,
            "duracion_ms": int((time.perf_counter() - started) * 1000),
        }
