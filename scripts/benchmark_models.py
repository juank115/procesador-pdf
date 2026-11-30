"""Compara modelos de OpenRouter sobre las consultas de referencia (calidad, tiempo y costo).

Uso:  python scripts/benchmark_models.py modelo1 modelo2 ...
Requiere OPENROUTER_API_KEY en .env. Escribe docs/benchmark_modelos.md.

La rúbrica verifica hallazgos conocidos de los datos mockup (ver scripts/generate_sample_data.py).
"""

from __future__ import annotations

import json
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from backend.app.analytics.tools import ToolContext  # noqa: E402
from backend.app.config import get_settings  # noqa: E402
from backend.app.knowledge import get_knowledge  # noqa: E402
from backend.app.llm.agent import AnalystAgent  # noqa: E402
from backend.app.llm.client import LLMError, OpenRouterClient  # noqa: E402

QUESTIONS = {
    "cuantitativa": (
        "¿Cuál fue la región con mayor caída porcentual en ventas netas de Brío entre T1 y T2 de 2026? "
        "Muestra los valores y el cálculo.",
        [("Identifica Norte", ["norte"]), ("Cifra -23,1%", ["23,1", "23.1"])],
    ),
    "contraste": (
        "¿Son consistentes las principales conclusiones del reporte comercial con los datos de ventas?",
        [("Caída total 14,1% vs 12%", ["14,1", "14.1"]), ("Norte fue la mayor caída", ["23,1", "23.1"]),
         ("Tradicional más afectado", ["tradicional"]), ("Causalidad no sustentada", ["causal"]),
         ("Precio sí impactó", ["precio"])],
    ),
    "causalidad": (
        "¿Podemos afirmar que las promociones de la competencia causaron la caída de ventas? "
        "¿Qué evidencia lo sustenta o limita?",
        [("Responde que no", ["no "]), ("Correlación débil", ["0,15", "0.15"]),
         ("Factor disponibilidad", ["stock", "disponibilidad", "quiebre"]), ("Factor precio", ["precio"])],
    ),
}


def run(model: str, key: str) -> dict:
    question, rubric = QUESTIONS[key]
    settings = get_settings().model_copy(update={"openrouter_model": model, "openrouter_fallback_models": ""})
    kb = get_knowledge()
    started = time.perf_counter()
    try:
        out = AnalystAgent(OpenRouterClient(settings)).answer(question, ToolContext(kb.sales, kb.index))
    except LLMError as exc:
        return {"modelo": model, "pregunta": key, "error": str(exc)}
    text = json.dumps(out["respuesta"], ensure_ascii=False).lower()
    hits = [name for name, needles in rubric if any(n in text for n in needles)]
    return {
        "modelo": model, "pregunta": key, "puntaje": f"{len(hits)}/{len(rubric)}",
        "faltan": [n for n, _ in rubric if n not in hits],
        "verificacion_ok": out["verificacion"]["aprobada"],
        "no_verificados": out["verificacion"]["numeros_no_verificados"],
        "segundos": round(time.perf_counter() - started, 1),
        "costo_usd": out["uso"]["costo_usd"], "herramientas": len(out["traza"]),
    }


def main(models: list[str]) -> None:
    jobs = [(m, q) for m in models for q in QUESTIONS]
    with ThreadPoolExecutor(max_workers=6) as pool:
        results = list(pool.map(lambda j: run(*j), jobs))
    lines = ["# Benchmark de modelos (consultas de referencia)", "",
             "| Modelo | Pregunta | Rúbrica | Números verificados | Tiempo (s) | Costo USD | Herramientas |",
             "|---|---|---|---|---|---|---|"]
    for r in results:
        if "error" in r:
            lines.append(f"| {r['modelo']} | {r['pregunta']} | ERROR: {r['error']} | | | | |")
        else:
            lines.append(f"| {r['modelo']} | {r['pregunta']} | {r['puntaje']} | "
                         f"{'sí' if r['verificacion_ok'] else 'no ' + str(r['no_verificados'])} | "
                         f"{r['segundos']} | {r['costo_usd']:.4f} | {r['herramientas']} |")
    report = "\n".join(lines) + "\n"
    (ROOT / "docs").mkdir(exist_ok=True)
    (ROOT / "docs" / "benchmark_modelos.md").write_text(report, encoding="utf-8")
    print(report)
    for r in results:
        if r.get("faltan"):
            print(r["modelo"], r["pregunta"], "faltó:", r["faltan"])


if __name__ == "__main__":
    main(sys.argv[1:] or get_settings().models)
