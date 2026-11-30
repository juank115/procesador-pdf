"""Catálogo de herramientas expuestas al LLM (function calling) y su ejecución.

Cada ejecución queda registrada como evidencia con un id citable:
  C1, C2, ... -> cálculos sobre la base de ventas
  D1, D2, ... -> fragmentos de documentos (id estable del índice)
  Q1          -> reporte de calidad de datos
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field

import pandas as pd

from ..ingestion.csv_loader import SalesDataset
from ..retrieval.bm25 import DocumentIndex
from . import metrics as m

_FILTERS_SCHEMA = {
    "type": "object",
    "description": "Filtros opcionales. Ej.: {\"marca\": \"Brío\", \"canal\": [\"Tradicional\", \"Moderno\"]}",
    "properties": {k: {"type": ["string", "array"], "items": {"type": "string"}} for k in m.FILTERABLE},
    "additionalProperties": False,
}
_METRIC_SCHEMA = {"type": "string", "enum": list(m.METRICS)}
_GROUP_SCHEMA = {"type": "array", "items": {"type": "string", "enum": m.DIMENSIONS}}

TOOL_SCHEMAS: list[dict] = [
    {"type": "function", "function": {
        "name": "comparar_periodos",
        "description": "Compara una métrica entre dos períodos (p. ej. T1-2026 vs T2-2026), opcionalmente "
                       "agrupada por región, canal, sku o marca. Devuelve valores, diferencia y variación %, "
                       "con filas ordenadas de mayor caída a mayor alza.",
        "parameters": {"type": "object", "properties": {
            "metrica": _METRIC_SCHEMA,
            "periodo_a": {"type": "string", "description": "Período base: 'T1-2026', 'S1-2026', '2026-03' o '2026'"},
            "periodo_b": {"type": "string", "description": "Período a comparar"},
            "agrupar_por": _GROUP_SCHEMA,
            "filtros": _FILTERS_SCHEMA,
        }, "required": ["metrica", "periodo_a", "periodo_b"]}}},
    {"type": "function", "function": {
        "name": "agregar",
        "description": "Calcula una métrica (total y opcionalmente por grupos) para un período y filtros.",
        "parameters": {"type": "object", "properties": {
            "metrica": _METRIC_SCHEMA,
            "periodo": {"type": "string", "description": "Opcional: 'T1-2026', 'S1-2026', '2026-03' o '2026'"},
            "agrupar_por": _GROUP_SCHEMA,
            "filtros": _FILTERS_SCHEMA,
        }, "required": ["metrica"]}}},
    {"type": "function", "function": {
        "name": "tendencia",
        "description": "Serie temporal de una métrica por mes, trimestre, semestre o año.",
        "parameters": {"type": "object", "properties": {
            "metrica": _METRIC_SCHEMA,
            "granularidad": {"type": "string", "enum": ["mes", "trimestre", "semestre", "anio"]},
            "filtros": _FILTERS_SCHEMA,
        }, "required": ["metrica", "granularidad"]}}},
    {"type": "function", "function": {
        "name": "asociacion_promociones_competencia",
        "description": "Analiza la relación (asociación, NO causalidad) entre la actividad promocional de la "
                       "competencia y la variación de ventas de una marca por región entre dos períodos.",
        "parameters": {"type": "object", "properties": {
            "periodo_a": {"type": "string"}, "periodo_b": {"type": "string"},
            "marca": {"type": "string", "description": "Por defecto Brío"},
        }, "required": ["periodo_a", "periodo_b"]}}},
    {"type": "function", "function": {
        "name": "buscar_documentos",
        "description": "Busca fragmentos relevantes en los documentos (investigación de consumidor, "
                       "observaciones de puntos de venta, reporte comercial, resumen de mercado). "
                       "Usa varias búsquedas con términos concretos si hace falta.",
        "parameters": {"type": "object", "properties": {
            "consulta": {"type": "string"},
            "archivo": {"type": "string", "description": "Opcional: restringe a un archivo (nombre parcial)"},
            "k": {"type": "integer", "minimum": 1, "maximum": 8},
        }, "required": ["consulta"]}}},
    {"type": "function", "function": {
        "name": "reporte_calidad_datos",
        "description": "Inconsistencias detectadas en la base de ventas y cómo se trataron.",
        "parameters": {"type": "object", "properties": {}}}},
]


@dataclass
class Evidence:
    id: str
    tipo: str  # "calculo" | "documento" | "calidad"
    titulo: str
    contenido: dict

    def to_dict(self) -> dict:
        return {"id": self.id, "tipo": self.tipo, "titulo": self.titulo, "contenido": self.contenido}


@dataclass
class ToolContext:
    """Estado de una consulta: datos compartidos + evidencia generada por esta consulta."""

    sales: SalesDataset
    index: DocumentIndex
    evidence: dict[str, Evidence] = field(default_factory=dict)
    trace: list[dict] = field(default_factory=list)
    _calc_counter: int = 0

    @property
    def df(self) -> pd.DataFrame:
        return self.sales.df

    def _add_calc(self, titulo: str, contenido: dict) -> str:
        self._calc_counter += 1
        eid = f"C{self._calc_counter}"
        self.evidence[eid] = Evidence(eid, "calculo", titulo, contenido)
        return eid

    def run(self, name: str, arguments: str | dict | None) -> str:
        """Ejecuta una herramienta y devuelve JSON (texto) para el LLM. Nunca lanza excepción."""
        try:
            args = json.loads(arguments) if isinstance(arguments, str) and arguments.strip() else (arguments or {})
            if not isinstance(args, dict):
                raise m.AnalyticsError("Los argumentos deben ser un objeto JSON.")
            result = self._dispatch(name, args)
            self.trace.append({"herramienta": name, "argumentos": args, "ok": True})
            return json.dumps(result, ensure_ascii=False, default=str)
        except (m.AnalyticsError, json.JSONDecodeError, TypeError, KeyError) as exc:
            self.trace.append({"herramienta": name, "argumentos": arguments, "ok": False, "error": str(exc)})
            return json.dumps({"error": str(exc)}, ensure_ascii=False)

    def _dispatch(self, name: str, a: dict) -> dict:
        if name == "comparar_periodos":
            res = m.compare_periods(self.df, a["metrica"], a["periodo_a"], a["periodo_b"],
                                    a.get("filtros"), a.get("agrupar_por"))
            grupo = ", ".join(m.DIMENSION_LABELS.get(g, g) for g in a.get("agrupar_por") or [])
            titulo = (f"{m.METRIC_LABELS.get(a['metrica'], a['metrica']).capitalize()}: "
                      f"{a['periodo_a']} vs {a['periodo_b']}" + (f" por {grupo}" if grupo else ""))
        elif name == "agregar":
            res = m.aggregate(self.df, a["metrica"], a.get("filtros"), a.get("periodo"), a.get("agrupar_por"))
            titulo = m.METRIC_LABELS.get(a["metrica"], a["metrica"]).capitalize() + (
                f" en {a['periodo']}" if a.get("periodo") else "")
        elif name == "tendencia":
            res = m.trend(self.df, a["metrica"], a.get("granularidad", "mes"), a.get("filtros"))
            titulo = (f"Evolución de {m.METRIC_LABELS.get(a['metrica'], a['metrica'])} por "
                      f"{m.DIMENSION_LABELS.get(a.get('granularidad', 'mes'), 'mes')}")
        elif name == "asociacion_promociones_competencia":
            res = m.promo_association(self.df, a["periodo_a"], a["periodo_b"], a.get("marca") or "Brío")
            titulo = f"Promociones de la competencia vs ventas ({a['periodo_a']} → {a['periodo_b']})"
        elif name == "buscar_documentos":
            return self._search(a)
        elif name == "reporte_calidad_datos":
            report = self.sales.quality_report()
            self.evidence["Q1"] = Evidence("Q1", "calidad", "Calidad de datos de la base de ventas", report)
            return {"id_evidencia": "Q1", **report}
        else:
            raise m.AnalyticsError(f"Herramienta desconocida: {name}")
        if "filtros" in res and "filtros" in a:
            res["filtros"] = a.get("filtros") or {}
        eid = self._add_calc(titulo, res)
        return {"id_evidencia": eid, **res}

    def _search(self, a: dict) -> dict:
        query = str(a.get("consulta", "")).strip()
        if not query:
            raise m.AnalyticsError("La consulta de búsqueda está vacía.")
        k = max(1, min(int(a.get("k") or 5), 8))
        hits = self.index.search(query, k=k, source=a.get("archivo"))
        fragments = []
        for chunk, score in hits:
            self.evidence[chunk.id] = Evidence(chunk.id, "documento", f"{chunk.source} — {chunk.location}",
                                               {"archivo": chunk.source, "ubicacion": chunk.location,
                                                "texto": chunk.text})
            fragments.append({"id_evidencia": chunk.id, "archivo": chunk.source, "ubicacion": chunk.location,
                              "relevancia": round(score, 2), "texto": chunk.text})
        if not fragments:
            return {"fragmentos": [], "nota": "Sin resultados: no hay evidencia documental para esta búsqueda."}
        return {"fragmentos": fragments}
