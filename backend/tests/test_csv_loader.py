import pytest

from backend.app.ingestion.csv_loader import DataLoadError, load_sales


def _issue(ds, text):
    return next(i for i in ds.issues if text in i.problema)


def test_cleaning_counts(small_dataset):
    report = small_dataset.quality_report()
    assert report["filas_originales"] == 10
    assert report["filas_validas"] == 6  # -1 duplicado, -1 mes inválido, -1 venta N/D, -1 negativa
    assert report["filas_excluidas"] == 4
    assert _issue(small_dataset, "registro_id repetido").filas_afectadas == 1
    assert _issue(small_dataset, "Mes inválido").filas_afectadas == 1
    assert _issue(small_dataset, "no numérica").filas_afectadas == 1
    assert _issue(small_dataset, "negativas").filas_afectadas == 1


def test_bom_is_handled_and_columns_are_renamed(small_dataset):
    cols = set(small_dataset.df.columns)
    assert {"registro_id", "ventas_netas", "punto_venta", "trimestre"} <= cols
    assert "﻿registro_id" not in cols


def test_normalizes_categories(small_dataset):
    df = small_dataset.df
    assert set(df["marca"]) == {"Brío", "Luma"}  # «Brio» y «BRIO» -> Brío
    assert set(df["region"]) == {"Norte", "Sur"}  # «Norte » -> Norte
    assert set(df["canal"]) == {"Tradicional", "Moderno"}  # «Moderno » -> Moderno
    for col in ("marca", "region", "canal"):
        assert _issue(small_dataset, f"'{col}' con escritura inconsistente").filas_afectadas == 1


def test_quarters_follow_the_business_convention(small_dataset):
    df = small_dataset.df
    t1 = set(df[df["mes"].isin(["2026-01", "2026-02", "2026-03"])]["trimestre"])
    t2 = set(df[df["mes"].isin(["2026-04", "2026-05", "2026-06"])]["trimestre"])
    assert t1 == {"T1-2026"} and t2 == {"T2-2026"}


def test_missing_units_keep_the_sale_but_not_the_units(small_dataset):
    luma = small_dataset.df[small_dataset.df["marca"] == "Luma"]
    assert luma["ventas_netas"].sum() == 1000  # 500 (sin unidades) + 500
    assert luma["unidades"].sum() == 10
    assert _issue(small_dataset, "Unidades vacías").filas_afectadas == 1


def test_point_of_sale_inconsistency_is_flagged_not_silently_fixed(small_dataset):
    issue = _issue(small_dataset, "Punto de venta incoherente")
    assert issue.filas_afectadas == 1 and "V10" in issue.problema
    row = small_dataset.df[small_dataset.df["registro_id"] == "V10"].iloc[0]
    assert row["canal"] == "Moderno"  # se respeta la columna declarada


def test_missing_required_column(tmp_path):
    path = tmp_path / "malo.csv"
    path.write_text("registro_id,mes\nV1,2026-01\n", encoding="utf-8")
    with pytest.raises(DataLoadError, match="Faltan columnas"):
        load_sales(path)


def test_missing_file(tmp_path):
    with pytest.raises(DataLoadError):
        load_sales(tmp_path / "no_existe.csv")


def test_official_file_cleaning_is_the_documented_one():
    """Contra el archivo real de la prueba: 4.000 filas, 4 excluidas y 8 hallazgos de calidad."""
    from pathlib import Path

    path = Path(__file__).resolve().parents[2] / "data" / "02_Ventas_2026.csv"
    if not path.exists():
        pytest.skip("el archivo oficial no está en data/")
    report = load_sales(path).quality_report()
    assert (report["filas_originales"], report["filas_validas"], report["filas_excluidas"]) == (4000, 3996, 4)
    assert len(report["problemas"]) == 9
