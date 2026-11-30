"""Cálculos comerciales deterministas sobre pandas.

Ningún número de la respuesta lo calcula el LLM: todos salen de estas funciones, que devuelven
valores, fórmula, filtros aplicados y cantidad de registros, para que el cálculo sea auditable.
Convención del contexto de negocio: T1 = ene-mar, T2 = abr-jun; la variación % es (T2 / T1 − 1) × 100.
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
    "ventas_netas": Metric("Suma de ventas netas", "Σ venta_neta_cop", "COP"),
    "unidades": Metric("Suma de unidades vendidas", "Σ unidades (ignora filas sin unidades)", "unidades"),
    "precio_promedio": Metric("Precio neto promedio por unidad",
                              "Σ venta_neta_cop / Σ unidades (solo filas con unidades)", "COP/unidad"),
    "registros": Metric("Cantidad de registros (observaciones)", "conteo de filas", "filas"),
    "puntos_venta": Metric("Cantidad de puntos de venta distintos", "conteo de punto_venta_id distintos", "puntos"),
}
ADDITIVE = {"ventas_netas", "unidades", "registros"}  # permiten calcular el aporte de cada grupo al total

# Nombres legibles para la interfaz
METRIC_LABELS = {
    "ventas_netas": "ventas netas", "unidades": "unidades vendidas", "precio_promedio": "precio promedio",
    "registros": "registros", "puntos_venta": "puntos de venta",
}
DIMENSION_LABELS = {
    "marca": "marca", "region": "región", "canal": "canal", "presentacion": "presentación",
    "punto_venta": "punto de venta", "anio": "año", "semestre": "semestre", "trimestre": "trimestre", "mes": "mes",
}

DIMENSIONS = ["marca", "region", "canal", "presentacion", "punto_venta", "mes", "trimestre", "semestre", "anio"]
FILTERABLE = ["marca", "region", "canal", "presentacion", "punto_venta"]


def _compute(df: pd.DataFrame, metric: str) -> float:
    if df.empty:
        return float("nan")
    if metric == "ventas_netas":
        return float(df["ventas_netas"].sum())
    if metric == "unidades":
        return float(df["unidades"].sum())
    if metric == "precio_promedio":
        with_units = df[df["unidades"].notna() & (df["unidades"] > 0)]
        units = with_units["unidades"].sum()
        return float(with_units["ventas_netas"].sum() / units) if units else float("nan")
    if metric == "registros":
        return float(len(df))
    if metric == "puntos_venta":
        return float(df["punto_venta"].nunique())
    raise AnalyticsError(f"Métrica desconocida '{metric}'. Opciones: {list(METRICS)}")


def _round(value: float, metric: str) -> float | int | None:
    if pd.isna(value):
        return None
    if metric in ("ventas_netas", "unidades", "registros", "puntos_venta"):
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


def parse_period(period: str, default_year: int | None = None) -> tuple[str, object]:
    """'T1-2026', 'T1' (año de los datos), 'S1-2026', '2026-03' o '2026' -> (columna, valor)."""
    p = normalize_text(period).replace(" ", "")
    if default_year is not None:
        short = re.match(r"^(?:t|q)([1-4])$", p)
        if short:
            return "trimestre", f"T{short[1]}-{default_year}"
        short = re.match(r"^(?:s|h)([12])$", p)
        if short:
            return "semestre", f"S{short[1]}-{default_year}"
    for pattern, column, build in _PERIOD_PATTERNS:
        match = pattern.match(p)
        if match:
            return column, build(match)
    raise AnalyticsError(
        f"Período no reconocido '{period}'. Usa 'T1' o 'T1-2026' (trimestre), 'S1-2026' (semestre), "
        f"'2026-03' (mes) o '2026' (año)."
    )


def _default_year(df: pd.DataFrame) -> int | None:
    return int(df["anio"].mode().iloc[0]) if "anio" in df.columns and not df.empty else None


def canonical_period(df: pd.DataFrame, period: str) -> str:
    """Etiqueta canónica del período ('T1' -> 'T1-2026'), para que los resultados siempre usen el mismo nombre."""
    return str(parse_period(period, _default_year(df))[1])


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
                shown = sorted(valid.values())
                shown = shown if len(shown) <= 25 else shown[:25] + ["…"]
                raise AnalyticsError(f"Valor '{v}' no existe en '{key}'. Valores válidos: {shown}")
            resolved.append(valid[normalize_text(v)])
        out = out[out[key].isin(resolved)]
    if period:
        column, value = parse_period(period, _default_year(df))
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
    """Compara dos períodos. Con group_by devuelve cada grupo ordenado de mayor caída a mayor alza,
    con su aporte a la variación total (cuánto de la caída o alza del total explica cada grupo)."""
    if metric not in METRICS:
        raise AnalyticsError(f"Métrica desconocida '{metric}'. Opciones: {list(METRICS)}")
    group_by = _check_group_by(group_by)
    period_a, period_b = canonical_period(df, period_a), canonical_period(df, period_b)
    data_a = apply_filters(df, filters, period_a)
    data_b = apply_filters(df, filters, period_b)

    def summarize(a: pd.DataFrame, b: pd.DataFrame) -> dict:
        va, vb = _compute(a, metric), _compute(b, metric)
        return {
            f"valor_{period_a}": _round(va, metric),
            f"valor_{period_b}": _round(vb, metric),
            "diferencia": _round(vb - va, metric) if not (pd.isna(va) or pd.isna(vb)) else None,
            "variacion_pct": pct_change(va, vb),
        }

    total = summarize(data_a, data_b)
    rows = []
    if group_by:
        keys_a = {k if isinstance(k, tuple) else (k,): g for k, g in data_a.groupby(group_by)}
        keys_b = {k if isinstance(k, tuple) else (k,): g for k, g in data_b.groupby(group_by)}
        empty = df.iloc[0:0]
        for key in sorted(set(keys_a) | set(keys_b), key=str):
            rows.append({**{g: _plain(k) for g, k in zip(group_by, key)},
                         **summarize(keys_a.get(key, empty), keys_b.get(key, empty))})
        if metric in ADDITIVE and total["diferencia"]:
            for r in rows:
                r["aporte_a_variacion_total_pct"] = (
                    round(r["diferencia"] / total["diferencia"] * 100, 1) if r["diferencia"] is not None else None)
        rows.sort(key=lambda r: (r["variacion_pct"] is None, r["variacion_pct"] if r["variacion_pct"] is not None else 0))

    return {
        "operacion": "comparar_periodos",
        "metrica": metric,
        "unidad": METRICS[metric].unit,
        "formula": (f"{METRICS[metric].formula}; diferencia = valor {period_b} − valor {period_a}; "
                    f"variación % = (valor {period_b} / valor {period_a} − 1) × 100"
                    + ("; aporte = diferencia del grupo / diferencia total × 100" if metric in ADDITIVE else "")),
        "filtros": _describe_filters(filters),
        "periodos": [period_a, period_b],
        "agrupado_por": group_by,
        "total": total,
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


def dataset_overview(df: pd.DataFrame) -> dict:
    return {
        "mes_inicial": str(df["mes"].min()) if len(df) else None,
        "mes_final": str(df["mes"].max()) if len(df) else None,
        "registros": int(len(df)),
        "valores": {d: sorted(map(str, df[d].dropna().unique()))
                    for d in ["marca", "region", "canal", "presentacion"] if d in df.columns},
        "puntos_venta": int(df["punto_venta"].nunique()) if "punto_venta" in df.columns else 0,
        "trimestres": sorted(df["trimestre"].unique(), key=lambda t: (t[-4:], t[:2])),
        "convencion": ("T1 = enero-marzo, T2 = abril-junio, T3 = julio-septiembre, T4 = octubre-diciembre; "
                       "variación % = (período final / período inicial − 1) × 100"),
    }


def _plain(value: object) -> object:
    if hasattr(value, "item"):
        return value.item()
    return value
