"""Cálculos comerciales deterministas sobre pandas.

Ningún número de la respuesta lo calcula el LLM: todos salen de estas funciones, que devuelven
valores, fórmula, filtros aplicados y cantidad de registros, para que el cálculo sea auditable.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

import pandas as pd

from ..ingestion.csv_loader import normalize_text


class AnalyticsError(ValueError):
    """Error de parámetros; el mensaje se le devuelve al LLM para que corrija la llamada."""


@dataclass(frozen=True)
class Metric:
    description: str
    formula: str
    unit: str


METRICS: dict[str, Metric] = {
    "ventas_netas": Metric("Suma de ventas netas", "Σ ventas_netas", "COP"),
    "ventas_brutas": Metric("Suma de ventas brutas", "Σ ventas_brutas", "COP"),
    "unidades": Metric("Suma de unidades vendidas", "Σ unidades", "unidades"),
    "precio_promedio": Metric("Precio neto promedio por unidad", "Σ ventas_netas / Σ unidades", "COP/unidad"),
    "descuento_promedio_pct": Metric("Descuento efectivo promedio", "(1 − Σ ventas_netas / Σ ventas_brutas) × 100", "%"),
    "distribucion_numerica": Metric("Distribución numérica promedio", "promedio(distribucion_numerica)", "%"),
    "frecuencia_promo_competencia_pct": Metric(
        "% de registros semanales con promoción de la competencia activa", "promedio(promo_competencia) × 100", "%"),
    "registros": Metric("Cantidad de registros", "conteo de filas", "filas"),
}

# Nombres legibles para la interfaz
METRIC_LABELS = {
    "ventas_netas": "ventas netas", "ventas_brutas": "ventas brutas", "unidades": "unidades vendidas",
    "precio_promedio": "precio promedio", "descuento_promedio_pct": "descuento promedio",
    "distribucion_numerica": "distribución en tiendas",
    "frecuencia_promo_competencia_pct": "promociones de la competencia", "registros": "registros",
}
DIMENSION_LABELS = {"marca": "marca", "region": "región", "canal": "canal", "sku": "producto", "anio": "año",
                    "semestre": "semestre", "trimestre": "trimestre", "mes": "mes", "ciudad": "ciudad"}

DIMENSIONS = ["marca", "region", "ciudad", "canal", "sku", "anio", "semestre", "trimestre", "mes"]
FILTERABLE = ["marca", "region", "ciudad", "canal", "sku"]


def _compute(df: pd.DataFrame, metric: str) -> float:
    if df.empty:
        return float("nan")
    if metric == "ventas_netas":
        return float(df["ventas_netas"].sum())
    if metric == "ventas_brutas":
        return float(df["ventas_brutas"].sum())
    if metric == "unidades":
        return float(df["unidades"].sum())
    if metric == "precio_promedio":
        units = df["unidades"].sum()
        return float(df["ventas_netas"].sum() / units) if units else float("nan")
    if metric == "descuento_promedio_pct":
        gross = df["ventas_brutas"].sum()
        return float((1 - df["ventas_netas"].sum() / gross) * 100) if gross else float("nan")
    if metric == "distribucion_numerica":
        return float(df["distribucion_numerica"].mean())
    if metric == "frecuencia_promo_competencia_pct":
        return float(df["promo_competencia"].mean() * 100)
    if metric == "registros":
        return float(len(df))
    raise AnalyticsError(f"Métrica desconocida '{metric}'. Opciones: {list(METRICS)}")


def _round(value: float, metric: str) -> float | int | None:
    if pd.isna(value):
        return None
    if metric in ("ventas_netas", "ventas_brutas", "unidades", "registros"):
        return int(round(value))
    return round(value, 2)


def pct_change(a: float, b: float) -> float | None:
    if a is None or b is None or pd.isna(a) or pd.isna(b) or a == 0:
        return None
    return round((b - a) / a * 100, 2)


# ------------------------------------------------------------------------------- filtros y períodos

_PERIOD_PATTERNS = [
    (re.compile(r"^(?:t|q)([1-4])[-\s/]?(\d{4})$"), "trimestre", lambda m: f"T{m[1]}-{m[2]}"),
    (re.compile(r"^(\d{4})[-\s/]?(?:t|q)([1-4])$"), "trimestre", lambda m: f"T{m[2]}-{m[1]}"),
    (re.compile(r"^(?:s|h)([12])[-\s/]?(\d{4})$"), "semestre", lambda m: f"S{m[1]}-{m[2]}"),
    (re.compile(r"^(\d{4})-(\d{2})$"), "mes", lambda m: f"{m[1]}-{m[2]}"),
    (re.compile(r"^(\d{4})$"), "anio", lambda m: int(m[1])),
]


def parse_period(period: str) -> tuple[str, object]:
    """'T1-2026', '2026Q1', 'S1-2026', '2026-03' o '2026' -> (columna, valor)."""
    p = normalize_text(period).replace(" ", "")
    for pattern, column, build in _PERIOD_PATTERNS:
        match = pattern.match(p)
        if match:
            return column, build(match)
    raise AnalyticsError(
        f"Período no reconocido '{period}'. Usa 'T1-2026' (trimestre), 'S1-2026' (semestre), "
        f"'2026-03' (mes) o '2026' (año)."
    )


def apply_filters(df: pd.DataFrame, filters: dict | None, period: str | None = None) -> pd.DataFrame:
    out = df
    for key, value in (filters or {}).items():
        if value in (None, "", []):
            continue
        if key not in FILTERABLE:
            raise AnalyticsError(f"Filtro '{key}' no soportado. Opciones: {FILTERABLE}")
        values = value if isinstance(value, list) else [value]
        valid = {normalize_text(v): v for v in df[key].dropna().unique()}
        resolved = []
        for v in values:
            if normalize_text(v) not in valid:
                raise AnalyticsError(f"Valor '{v}' no existe en '{key}'. Valores válidos: {sorted(valid.values())}")
            resolved.append(valid[normalize_text(v)])
        out = out[out[key].isin(resolved)]
    if period:
        column, value = parse_period(period)
        out = out[out[column] == value]
        if out.empty:
            available = sorted(df[column].dropna().unique().tolist())
            raise AnalyticsError(f"No hay datos para el período '{period}'. Disponibles en '{column}': {available}")
    return out


def _check_group_by(group_by: list[str] | None) -> list[str]:
    group_by = [g for g in (group_by or []) if g]
    for g in group_by:
        if g not in DIMENSIONS:
            raise AnalyticsError(f"No se puede agrupar por '{g}'. Opciones: {DIMENSIONS}")
    return group_by


def _describe_filters(filters: dict | None, period: str | None = None) -> dict:
    described = {k: v for k, v in (filters or {}).items() if v not in (None, "", [])}
    if period:
        described["periodo"] = period
    return described


# ------------------------------------------------------------------------------------- operaciones

def aggregate(df: pd.DataFrame, metric: str, filters: dict | None = None, period: str | None = None,
              group_by: list[str] | None = None) -> dict:
    if metric not in METRICS:
        raise AnalyticsError(f"Métrica desconocida '{metric}'. Opciones: {list(METRICS)}")
    group_by = _check_group_by(group_by)
    data = apply_filters(df, filters, period)
    rows = []
    if group_by:
        for keys, part in data.groupby(group_by, sort=True):
            keys = keys if isinstance(keys, tuple) else (keys,)
            rows.append({**{g: _plain(k) for g, k in zip(group_by, keys)},
                         "valor": _round(_compute(part, metric), metric), "registros": len(part)})
        rows.sort(key=lambda r: (r["valor"] is None, -(r["valor"] or 0)))
    return {
        "operacion": "agregar",
        "metrica": metric,
        "unidad": METRICS[metric].unit,
        "formula": METRICS[metric].formula,
        "filtros": _describe_filters(filters, period),
        "agrupado_por": group_by,
        "total": _round(_compute(data, metric), metric),
        "registros_usados": int(len(data)),
        "filas": rows,
    }


def compare_periods(df: pd.DataFrame, metric: str, period_a: str, period_b: str,
                    filters: dict | None = None, group_by: list[str] | None = None) -> dict:
    if metric not in METRICS:
        raise AnalyticsError(f"Métrica desconocida '{metric}'. Opciones: {list(METRICS)}")
    group_by = _check_group_by(group_by)
    data_a = apply_filters(df, filters, period_a)
    data_b = apply_filters(df, filters, period_b)

    def summarize(a: pd.DataFrame, b: pd.DataFrame) -> dict:
        va, vb = _compute(a, metric), _compute(b, metric)
        is_pct = METRICS[metric].unit == "%"
        return {
            f"valor_{period_a}": _round(va, metric),
            f"valor_{period_b}": _round(vb, metric),
            "diferencia": _round(vb - va, metric) if not (pd.isna(va) or pd.isna(vb)) else None,
            # para métricas que ya son % se reporta la diferencia en puntos porcentuales
            "variacion_pct": None if is_pct else pct_change(va, vb),
        }

    rows = []
    if group_by:
        keys_a = {k if isinstance(k, tuple) else (k,): g for k, g in data_a.groupby(group_by)}
        keys_b = {k if isinstance(k, tuple) else (k,): g for k, g in data_b.groupby(group_by)}
        empty = df.iloc[0:0]
        for key in sorted(set(keys_a) | set(keys_b), key=str):
            rows.append({**{g: _plain(k) for g, k in zip(group_by, key)},
                         **summarize(keys_a.get(key, empty), keys_b.get(key, empty))})
        sort_key = "variacion_pct" if METRICS[metric].unit != "%" else "diferencia"
        rows.sort(key=lambda r: (r[sort_key] is None, r[sort_key] if r[sort_key] is not None else 0))

    return {
        "operacion": "comparar_periodos",
        "metrica": metric,
        "unidad": METRICS[metric].unit,
        "formula": f"{METRICS[metric].formula}; variación % = (valor {period_b} − valor {period_a}) / valor {period_a} × 100",
        "filtros": _describe_filters(filters),
        "periodos": [period_a, period_b],
        "agrupado_por": group_by,
        "total": summarize(data_a, data_b),
        "registros_usados": {period_a: int(len(data_a)), period_b: int(len(data_b))},
        "filas_ordenadas_de_mayor_caida_a_mayor_alza": rows,
    }


def trend(df: pd.DataFrame, metric: str, granularity: str = "mes", filters: dict | None = None) -> dict:
    if granularity not in ("mes", "trimestre", "semestre", "anio"):
        raise AnalyticsError("granularidad debe ser 'mes', 'trimestre', 'semestre' o 'anio'.")
    result = aggregate(df, metric, filters, None, [granularity])
    result["operacion"] = "tendencia"
    result["filas"].sort(key=lambda r: str(r[granularity]))
    if granularity in ("trimestre", "semestre"):  # 'T1-2026' no ordena bien como texto
        result["filas"].sort(key=lambda r: (str(r[granularity])[-4:], str(r[granularity])[:2]))
    return result


def promo_association(df: pd.DataFrame, period_a: str, period_b: str, brand: str = "Brío") -> dict:
    """Relación (no causal) entre la actividad promocional de la competencia y la variación de ventas
    por región. Devuelve los datos y las limitaciones del análisis."""
    filters = {"marca": brand}
    sales = compare_periods(df, "ventas_netas", period_a, period_b, filters, ["region"])
    promo = compare_periods(df, "frecuencia_promo_competencia_pct", period_a, period_b, filters, ["region"])
    promo_by_region = {r["region"]: r for r in promo["filas_ordenadas_de_mayor_caida_a_mayor_alza"]}
    rows = []
    for r in sales["filas_ordenadas_de_mayor_caida_a_mayor_alza"]:
        p = promo_by_region.get(r["region"], {})
        rows.append({
            "region": r["region"],
            "variacion_ventas_netas_pct": r["variacion_pct"],
            f"frecuencia_promo_{period_a}_pct": p.get(f"valor_{period_a}"),
            f"frecuencia_promo_{period_b}_pct": p.get(f"valor_{period_b}"),
            "cambio_frecuencia_promo_pp": p.get("diferencia"),
        })
    pairs = [(r["cambio_frecuencia_promo_pp"], r["variacion_ventas_netas_pct"]) for r in rows
             if r["cambio_frecuencia_promo_pp"] is not None and r["variacion_ventas_netas_pct"] is not None]
    corr = None
    if len(pairs) >= 3:
        s = pd.DataFrame(pairs, columns=["promo", "ventas"])
        value = s["promo"].corr(s["ventas"])
        corr = None if pd.isna(value) else round(float(value), 2)

    # Dentro del período B, cada región contra sí misma: semanas con vs. sin promo de la competencia
    # (comparar entre regiones mezclaría tamaños de mercado distintos).
    data_b = apply_filters(df, filters, period_b)
    weekly = data_b.groupby(["region", "fecha", "promo_competencia"], as_index=False)["ventas_netas"].sum()
    within = []
    for region, part in weekly.groupby("region"):
        with_promo = part[part["promo_competencia"] == 1]["ventas_netas"]
        without = part[part["promo_competencia"] == 0]["ventas_netas"]
        within.append({
            "region": region,
            "n_semanas_con_promo": int(len(with_promo)),
            "n_semanas_sin_promo": int(len(without)),
            "venta_semanal_con_promo": _round(with_promo.mean(), "ventas_netas") if len(with_promo) else None,
            "venta_semanal_sin_promo": _round(without.mean(), "ventas_netas") if len(without) else None,
            "diferencia_pct": pct_change(without.mean(), with_promo.mean())
            if len(with_promo) and len(without) else None,
        })
    return {
        "operacion": "asociacion_promociones_competencia",
        "marca": brand,
        "periodos": [period_a, period_b],
        "por_region": rows,
        "correlacion_pearson_regiones": corr,
        "n_regiones": len(pairs),
        f"semanas_con_vs_sin_promo_{period_b}_por_region": within,
        "formula": "correlación de Pearson entre cambio de frecuencia de promo (pp) y variación % de ventas netas por región",
        "limitaciones": [
            "Es una asociación observacional; no demuestra causalidad.",
            f"Solo {len(pairs)} regiones: la correlación es muy inestable.",
            "No controla otros factores simultáneos (precio, disponibilidad, logística).",
            "La regiones con promo de la competencia también difieren en tamaño, canal y otros eventos.",
        ],
    }


def dataset_overview(df: pd.DataFrame) -> dict:
    return {
        "fecha_min": df["fecha"].min().date().isoformat() if len(df) else None,
        "fecha_max": df["fecha"].max().date().isoformat() if len(df) else None,
        "registros": int(len(df)),
        "valores": {d: sorted(map(str, df[d].dropna().unique()))
                    for d in ["marca", "region", "ciudad", "canal", "sku"] if d in df.columns},
        "trimestres": sorted(df["trimestre"].unique(), key=lambda t: (t[-4:], t[:2])),
    }


def _plain(value: object) -> object:
    if hasattr(value, "item"):
        return value.item()
    return value
