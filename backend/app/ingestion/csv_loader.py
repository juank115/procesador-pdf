"""Carga y limpieza de la base de ventas. Cada tratamiento queda registrado en `issues`.

Principio: toda decisión de calidad que pueda afectar los resultados se explicita y se puede verificar
(el contexto de negocio indica que no hay política de imputación ni de movimientos negativos).
"""

from __future__ import annotations

import re
import unicodedata
from dataclasses import asdict, dataclass, field
from pathlib import Path

import pandas as pd

from .schema import CANONICAL_VALUES, COLUMN_ALIASES, PV_CODE_CHANNEL, PV_CODE_REGION, REQUIRED

MONTH_RE = re.compile(r"^\d{4}-(0[1-9]|1[0-2])$")
PV_RE = re.compile(r"^([A-Z]{2})-([A-Z])-\d+$")
MAX_CSV_BYTES = 50 * 1024 * 1024  # LLM10: evita cargar archivos desproporcionados en memoria


def normalize_text(value: object) -> str:
    """minúsculas, sin tildes y sin espacios extremos."""
    text = unicodedata.normalize("NFKD", str(value)).encode("ascii", "ignore").decode()
    return " ".join(text.lower().split())


@dataclass
class DataQualityIssue:
    problema: str
    filas_afectadas: int
    tratamiento: str
    impacta_resultados: bool = True


@dataclass
class SalesDataset:
    df: pd.DataFrame
    raw_rows: int
    issues: list[DataQualityIssue] = field(default_factory=list)

    def quality_report(self) -> dict:
        return {
            "filas_originales": self.raw_rows,
            "filas_validas": int(len(self.df)),
            "filas_excluidas": int(self.raw_rows - len(self.df)),
            "problemas": [asdict(i) for i in self.issues],
        }


class DataLoadError(ValueError):
    pass


def _rename_columns(df: pd.DataFrame) -> pd.DataFrame:
    lookup = {normalize_text(alias): canon for canon, aliases in COLUMN_ALIASES.items() for alias in aliases}
    df = df.rename(columns={col: lookup[normalize_text(col)] for col in df.columns if normalize_text(col) in lookup})
    missing = [c for c in REQUIRED if c not in df.columns]
    if missing:
        raise DataLoadError(f"Faltan columnas obligatorias en la base de ventas: {missing}")
    return df


def _spelling_inconsistencies(raw: pd.Series) -> int:
    """Filas cuya escritura difiere de la más frecuente para el mismo valor (mayúsculas, tildes, espacios)."""
    keys = raw.map(normalize_text)
    modal = raw.groupby(keys).agg(lambda s: s.value_counts().idxmax())
    return int((raw != keys.map(modal)).sum())


def _examples(values: pd.Series, n: int = 3) -> str:
    unique = [str(v) for v in pd.unique(values)][:n]
    return ", ".join(f"'{v}'" for v in unique)


def _to_number(series: pd.Series) -> pd.Series:
    return pd.to_numeric(series.where(series != ""), errors="coerce")


def load_sales(path: str | Path) -> SalesDataset:
    path = Path(path)
    if not path.exists():
        raise DataLoadError(f"No existe el archivo de ventas: {path}")
    if path.stat().st_size > MAX_CSV_BYTES:
        raise DataLoadError(f"El archivo de ventas supera el tamaño máximo permitido ({MAX_CSV_BYTES // 1_048_576} MB).")
    raw = pd.read_csv(path, dtype=str, keep_default_na=False, encoding="utf-8-sig")  # utf-8-sig: quita el BOM
    df = _rename_columns(raw)
    raw_rows = len(df)
    issues: list[DataQualityIssue] = []

    # 1. Registros duplicados: cada registro_id debe ser una observación única
    repeated = df["registro_id"].duplicated(keep="first")
    if repeated.any():
        identical = df.duplicated(keep="first")
        conflicting = int((repeated & ~identical).sum())
        issues.append(DataQualityIssue(
            f"registro_id repetido ({_examples(df.loc[repeated, 'registro_id'])})", int(repeated.sum()),
            "Se conserva la primera aparición. "
            + ("Las copias eran idénticas." if not conflicting else f"{conflicting} copias tenían valores distintos."),
        ))
        df = df[~repeated]

    # 2. Escritura inconsistente de categorías (mayúsculas, espacios) y normalización al valor canónico
    for col, canon in CANONICAL_VALUES.items():
        if col not in df.columns:
            continue
        inconsistent = _spelling_inconsistencies(df[col])
        stripped = df[col].str.strip()
        df[col] = stripped.map(lambda v: canon.get(normalize_text(v), v))
        if inconsistent:
            issues.append(DataQualityIssue(
                f"Valores de '{col}' con escritura inconsistente (mayúsculas o espacios)", inconsistent,
                "Se normalizaron al valor canónico."
                + (" «Brio» y «BRIO» se muestran como Brío, según el diccionario de datos." if col == "marca" else ""),
            ))
        unknown = sorted(set(df[col]) - set(canon.values()))
        if unknown:
            issues.append(DataQualityIssue(
                f"Valores desconocidos en '{col}': {unknown}", int(df[col].isin(unknown).sum()),
                "Se conservan tal cual; revisar el mapeo en schema.py.", impacta_resultados=False))
    for col in ("registro_id", "mes", "punto_venta", "unidades", "ventas_netas"):
        if col in df.columns:
            df[col] = df[col].str.strip()

    # 3. Meses inválidos (no se pueden asignar a un trimestre)
    bad_month = ~df["mes"].str.match(MONTH_RE)
    if bad_month.any():
        issues.append(DataQualityIssue(
            f"Mes inválido ({_examples(df.loc[bad_month, 'mes'])})", int(bad_month.sum()),
            "Excluidas: sin un mes válido no pueden asignarse a T1 ni a T2."))
        df = df[~bad_month]

    # 4. Valor neto vacío o no numérico (p. ej. «N/D»): no hay venta que sumar ni forma de imputarla
    sales = _to_number(df["ventas_netas"])
    no_sales = sales.isna()
    if no_sales.any():
        issues.append(DataQualityIssue(
            f"Venta neta vacía o no numérica ({_examples(df.loc[no_sales, 'ventas_netas'])})", int(no_sales.sum()),
            "Excluidas: no se imputa la venta porque no hay política de imputación ni referencia confiable."))
        df, sales = df[~no_sales], sales[~no_sales]
    df = df.assign(ventas_netas=sales)

    # 5. Unidades: vacías o no numéricas se conservan para ventas, pero no suman unidades
    if "unidades" in df.columns:
        units = _to_number(df["unidades"])
    else:
        units = pd.Series(float("nan"), index=df.index)
    no_units = units.isna()
    if no_units.any():
        issues.append(DataQualityIssue(
            "Unidades vacías o no numéricas", int(no_units.sum()),
            "Se conserva la venta; la fila no aporta unidades ni se usa en el precio promedio."))
    df = df.assign(unidades=units)

    # 6. Movimientos negativos: la base no identifica devoluciones, así que se tratan como error de captura
    negative = (df["ventas_netas"] < 0) | (df["unidades"] < 0)
    if negative.any():
        issues.append(DataQualityIssue(
            "Ventas o unidades negativas", int(negative.sum()),
            "Excluidas: el contexto no define cómo interpretar negativos; se asumen error de captura, "
            "no devolución. Si fueran devoluciones reales, el neto del período sería menor."))
        df = df[~negative]

    # 7. Coherencia del identificador de punto de venta con el canal y la región declarados
    code = df["punto_venta"].str.extract(PV_RE) if "punto_venta" in df.columns else None
    if code is not None:
        pv_channel = code[1].map(PV_CODE_CHANNEL)
        pv_region = code[0].map(PV_CODE_REGION)
        mismatch = (pv_channel.notna() & (pv_channel != df["canal"])) | (pv_region.notna() & (pv_region != df["region"]))
        if mismatch.any():
            issues.append(DataQualityIssue(
                f"Punto de venta incoherente con el canal o la región ({_examples(df.loc[mismatch, 'registro_id'])})",
                int(mismatch.sum()),
                "Se conservan con el canal y la región declarados en las columnas; no se corrige el identificador. "
                "Si el error estuviera en el canal, cambiaría el desglose por canal."))

    # Columnas derivadas, según la convención del contexto: T1 = ene-mar, T2 = abr-jun
    df = df.copy()
    month = df["mes"].str[5:7].astype(int)
    df["anio"] = df["mes"].str[:4].astype(int)
    df["trimestre"] = "T" + ((month - 1) // 3 + 1).astype(str) + "-" + df["anio"].astype(str)
    df["semestre"] = "S" + ((month - 1) // 6 + 1).astype(str) + "-" + df["anio"].astype(str)
    df = df.sort_values(["mes", "registro_id"]).reset_index(drop=True)
    return SalesDataset(df=df, raw_rows=raw_rows, issues=issues)
