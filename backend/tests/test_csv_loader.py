import pytest

from backend.app.ingestion.csv_loader import DataLoadError, load_sales


def _issue(ds, text):
    return next(i for i in ds.issues if text in i.problema)


def test_cleaning_counts(small_dataset):
    report = small_dataset.quality_report()
    assert report["filas_originales"] == 8
    assert report["filas_validas"] == 5  # -1 duplicado, -1 negativa, -1 outlier
    assert _issue(small_dataset, "duplicados").filas_afectadas == 1
    assert _issue(small_dataset, "negativas").filas_afectadas == 1
    assert _issue(small_dataset, "atípicas").filas_afectadas == 1


def test_normalizes_categories_and_dates(small_dataset):
    df = small_dataset.df
    assert set(df["region"]) == {"Norte", "Sur"}
    assert set(df["marca"]) == {"Brío", "Vela"}
    norte_t2 = df[(df["region"] == "Norte") & (df["trimestre"] == "T2-2026")]
    assert len(norte_t2) == 1 and norte_t2["fecha"].iloc[0].strftime("%Y-%m-%d") == "2026-05-04"
    assert _issue(small_dataset, "dd/mm").filas_afectadas == 1


def test_recomputes_missing_net_sales(small_dataset):
    df = small_dataset.df
    sur_t2 = df[(df["region"] == "Sur") & (df["trimestre"] == "T2-2026")]
    assert sur_t2["ventas_netas"].tolist() == [450]
    assert _issue(small_dataset, "vacías").filas_afectadas == 1


def test_missing_required_column(tmp_path):
    path = tmp_path / "malo.csv"
    path.write_text("fecha,marca\n2026-01-01,Brío\n", encoding="utf-8")
    with pytest.raises(DataLoadError, match="Faltan columnas"):
        load_sales(path)


def test_missing_file(tmp_path):
    with pytest.raises(DataLoadError):
        load_sales(tmp_path / "no_existe.csv")
