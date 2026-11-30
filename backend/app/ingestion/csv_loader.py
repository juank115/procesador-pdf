"""Carga y limpieza de la base de ventas. Cada tratamiento queda registrado en `issues`."""

from __future__ import annotations

import unicodedata
from dataclasses import asdict, dataclass, field
from pathlib import Path

import pandas as pd

from .schema import CANONICAL_VALUES, COLUMN_ALIASES, REQUIRED

OUTLIER_FACTOR = 10  # unidades > 10x la mediana del mismo SKU/canal se consideran error de digitación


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
    mapping = {col: lookup[normalize_text(col)] for col in df.columns if normalize_text(col) in lookup}
    df = df.rename(columns=mapping)
    missing = [c for c in REQUIRED if c not in df.columns]
    if missing:
        raise DataLoadError(f"Faltan columnas obligatorias en la base de ventas: {missing}")
    return df


def _parse_dates(series: pd.Series) -> tuple[pd.Series, int]:
    iso = pd.to_datetime(series, format="%Y-%m-%d", errors="coerce")
    dmy = pd.to_datetime(series, format="%d/%m/%Y", errors="coerce")
    return iso.fillna(dmy), int(iso.isna().sum() - (iso.isna() & dmy.isna()).sum())


def load_sales(path: str | Path) -> SalesDataset:
    path = Path(path)
    if not path.exists():
        raise DataLoadError(f"No existe el archivo de ventas: {path}")
    raw = pd.read_csv(path, dtype=str, keep_default_na=False)
    df = _rename_columns(raw)
    raw_rows = len(df)
    issues: list[DataQualityIssue] = []

    # 1. Duplicados exactos
    dups = int(df.duplicated().sum())
    if dups:
        df = df.drop_duplicates()
        issues.append(DataQualityIssue("Registros duplicados exactos", dups, "Se conserva una sola copia."))

    # 2. Valores categóricos inconsistentes (mayúsculas, tildes, espacios)
    for col, canon in CANONICAL_VALUES.items():
        if col not in df.columns:
            continue
        original = df[col]
        normalized = original.map(lambda v: canon.get(normalize_text(v), str(v).strip()))
        changed = int((normalized != original).sum())
        unknown = sorted(set(normalized) - set(canon.values()))
        df[col] = normalized
        if changed:
            issues.append(DataQualityIssue(
                f"Valores de '{col}' escritos de forma inconsistente", changed,
                "Se normalizaron (mayúsculas, tildes y espacios) al valor canónico.",
            ))
        if unknown:
            issues.append(DataQualityIssue(
                f"Valores desconocidos en '{col}': {unknown}", int(df[col].isin(unknown).sum()),
                "Se conservan tal cual; revisar el mapeo en schema.py.", impacta_resultados=False,
            ))

    # 3. Fechas en formatos mixtos
    df["fecha"], alt_format = _parse_dates(df["fecha"])
    if alt_format:
        issues.append(DataQualityIssue("Fechas en formato dd/mm/aaaa", alt_format,
                                       "Se interpretaron como día/mes/año.", impacta_resultados=False))
    bad_dates = int(df["fecha"].isna().sum())
    if bad_dates:
        df = df[df["fecha"].notna()]
        issues.append(DataQualityIssue("Fechas ilegibles", bad_dates, "Registros excluidos."))

    # 4. Conversión numérica
    for col in ["unidades", "precio_lista", "descuento_pct", "ventas_brutas", "ventas_netas",
                "distribucion_numerica", "promo_competencia"]:
        if col in df.columns:
            df[col] = pd.to_numeric(df[col].replace("", None), errors="coerce")

    # 5. Ventas netas vacías: recalculables desde brutas y descuento
    missing_net = df["ventas_netas"].isna()
    if missing_net.any():
        can_fill = missing_net & df.get("ventas_brutas", pd.Series(index=df.index)).notna()
        if "descuento_pct" in df.columns:
            df.loc[can_fill, "ventas_netas"] = (
                df.loc[can_fill, "ventas_brutas"] * (1 - df.loc[can_fill, "descuento_pct"].fillna(0) / 100)
            ).round()
        filled = int(can_fill.sum())
        if filled:
            issues.append(DataQualityIssue("Ventas netas vacías", filled,
                                           "Recalculadas como ventas_brutas × (1 − descuento_pct/100)."))
        still = int(df["ventas_netas"].isna().sum())
        if still:
            df = df[df["ventas_netas"].notna()]
            issues.append(DataQualityIssue("Ventas netas vacías no recalculables", still, "Registros excluidos."))

    # 6. Ventas netas negativas (no hay columna de devoluciones: se tratan como error de captura)
    neg = df["ventas_netas"] < 0
    if neg.any():
        issues.append(DataQualityIssue("Ventas netas negativas", int(neg.sum()),
                                       "Excluidas: la base no identifica devoluciones, se asumen error de captura."))
        df = df[~neg]

    # 7. Outliers de unidades (probable error de digitación, p. ej. ceros de más)
    if "unidades" in df.columns and "sku" in df.columns:
        med = df.groupby(["sku", "canal"])["unidades"].transform("median")
        outliers = df["unidades"] > OUTLIER_FACTOR * med
        if outliers.any():
            issues.append(DataQualityIssue(
                "Unidades atípicas (> 10× la mediana del SKU y canal)", int(outliers.sum()),
                "Excluidas por probable error de digitación; distorsionarían los totales.",
            ))
            df = df[~outliers]

    # Columnas derivadas de período
    df = df.copy()
    df["anio"] = df["fecha"].dt.year
    df["trimestre"] = "T" + df["fecha"].dt.quarter.astype(str) + "-" + df["anio"].astype(str)
    df["semestre"] = "S" + ((df["fecha"].dt.quarter + 1) // 2).astype(str) + "-" + df["anio"].astype(str)
    df["mes"] = df["fecha"].dt.strftime("%Y-%m")
    df = df.sort_values("fecha").reset_index(drop=True)
    return SalesDataset(df=df, raw_rows=raw_rows, issues=issues)
