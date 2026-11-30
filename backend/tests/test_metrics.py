import pytest

from backend.app.analytics import metrics as m


def test_compare_periods_by_region_hand_computed(small_dataset):
    res = m.compare_periods(small_dataset.df, "ventas_netas", "T1-2026", "T2-2026", {"marca": "brio"}, ["region"])
    rows = res["filas_ordenadas_de_mayor_caida_a_mayor_alza"]
    assert [r["region"] for r in rows] == ["Norte", "Sur"]  # mayor caída porcentual primero
    assert rows[0]["valor_T1-2026"] == 1000 and rows[0]["valor_T2-2026"] == 800
    assert rows[0]["variacion_pct"] == -20.0 and rows[0]["diferencia"] == -200
    assert rows[1]["variacion_pct"] == -10.0
    assert res["total"]["valor_T1-2026"] == 1500 and res["total"]["valor_T2-2026"] == 1250
    assert res["total"]["variacion_pct"] == pytest.approx(-16.67)
    assert "(valor T2-2026 / valor T1-2026 − 1) × 100" in res["formula"]


def test_contribution_to_total_change(small_dataset):
    res = m.compare_periods(small_dataset.df, "ventas_netas", "T1", "T2", {"marca": "Brío"}, ["region"])
    rows = {r["region"]: r for r in res["filas_ordenadas_de_mayor_caida_a_mayor_alza"]}
    # diferencia total = -250; Norte aporta -200 (80,0%) y Sur -50 (20,0%)
    assert rows["Norte"]["aporte_a_variacion_total_pct"] == 80.0
    assert rows["Sur"]["aporte_a_variacion_total_pct"] == 20.0


def test_short_period_uses_the_year_of_the_data(small_dataset):
    short = m.compare_periods(small_dataset.df, "ventas_netas", "T1", "T2", {"marca": "Brío"})
    full = m.compare_periods(small_dataset.df, "ventas_netas", "T1-2026", "T2-2026", {"marca": "Brío"})
    assert short["total"] == full["total"]


def test_units_price_and_counts(small_dataset):
    brio = {"marca": "Brío"}
    assert m.aggregate(small_dataset.df, "unidades", brio, "T1")["total"] == 15  # 10 + 5
    assert m.aggregate(small_dataset.df, "precio_promedio", {"marca": "Brío", "region": "Norte"}, "T1")["total"] == 100.0
    # Luma: una fila sin unidades no entra al precio promedio (500 / 10 = 50, no 1000 / 10)
    assert m.aggregate(small_dataset.df, "precio_promedio", {"marca": "Luma"})["total"] == 50.0
    assert m.aggregate(small_dataset.df, "puntos_venta", brio)["total"] == 3  # NO-T-001, SU-T-001, SU-M-001
    grouped = m.aggregate(small_dataset.df, "ventas_netas", None, "T1", ["marca"])
    assert {r["marca"]: r["valor"] for r in grouped["filas"]} == {"Brío": 1500, "Luma": 1000}


@pytest.mark.parametrize("raw,expected", [
    ("T1-2026", ("trimestre", "T1-2026")), ("2026Q2", ("trimestre", "T2-2026")), ("q1 2026", ("trimestre", "T1-2026")),
    ("S1-2026", ("semestre", "S1-2026")), ("2026-03", ("mes", "2026-03")), ("2026", ("anio", 2026)),
])
def test_parse_period(raw, expected):
    assert m.parse_period(raw) == expected


def test_invalid_inputs_give_actionable_errors(small_dataset):
    with pytest.raises(m.AnalyticsError, match="Valores válidos"):
        m.aggregate(small_dataset.df, "ventas_netas", {"region": "Atlántida"})
    with pytest.raises(m.AnalyticsError, match="Período no reconocido"):
        m.parse_period("primer trimestre")
    with pytest.raises(m.AnalyticsError, match="No hay datos"):
        m.aggregate(small_dataset.df, "ventas_netas", period="T4-2030")
    with pytest.raises(m.AnalyticsError, match="Métrica desconocida"):
        m.aggregate(small_dataset.df, "margen")
    with pytest.raises(m.AnalyticsError, match="agrupar"):
        m.aggregate(small_dataset.df, "ventas_netas", group_by=["barrio"])


def test_pct_change_edge_cases():
    assert m.pct_change(0, 10) is None
    assert m.pct_change(200, 150) == -25.0


def test_official_data_matches_the_hand_verified_figures():
    """Cifras del archivo oficial, verificadas de forma independiente con pandas puro."""
    from pathlib import Path

    from backend.app.ingestion.csv_loader import load_sales

    path = Path(__file__).resolve().parents[2] / "data" / "02_Ventas_2026.csv"
    if not path.exists():
        pytest.skip("el archivo oficial no está en data/")
    df = load_sales(path).df
    res = m.compare_periods(df, "ventas_netas", "T1", "T2", {"marca": "Brío"}, ["region"])
    rows = {r["region"]: r for r in res["filas_ordenadas_de_mayor_caida_a_mayor_alza"]}
    assert res["filas_ordenadas_de_mayor_caida_a_mayor_alza"][0]["region"] == "Sur"
    assert rows["Sur"]["valor_T1-2026"] == 363431600 and rows["Sur"]["valor_T2-2026"] == 253404600
    assert rows["Sur"]["variacion_pct"] == -30.27 and rows["Centro"]["variacion_pct"] == -9.03
    assert rows["Oriente"]["variacion_pct"] == 4.65
    assert res["total"]["valor_T1-2026"] == 1433250000 and res["total"]["variacion_pct"] == -10.5


def test_scenario_change_new_quarter_and_new_region_need_no_code_change(tmp_path):
    """Cambio acotado de escenario: llega T3 y una región nueva. Debe fluir sin tocar el código."""
    import csv

    from backend.app.ingestion.csv_loader import load_sales

    header = ["registro_id", "mes", "marca", "region", "canal", "punto_venta_id", "presentacion", "unidades",
              "venta_neta_cop"]
    rows = [
        ["A1", "2026-05", "Brio", "Caribe", "Tradicional", "CA-T-001", "Individual", "10", "1000"],
        ["A2", "2026-08", "Brio", "Caribe", "Tradicional", "CA-T-001", "Individual", "12", "1500"],
        ["A3", "2026-05", "Brio", "Sur", "Moderno", "SU-M-001", "Familiar", "4", "400"],
        ["A4", "2026-09", "Brio", "Sur", "Moderno", "SU-M-001", "Familiar", "3", "300"],
    ]
    path = tmp_path / "ventas.csv"
    with path.open("w", newline="", encoding="utf-8-sig") as f:
        csv.writer(f).writerows([header, *rows])
    ds = load_sales(path)
    assert any("Caribe" in i.problema for i in ds.issues)  # valor nuevo: se conserva y se advierte
    res = m.compare_periods(ds.df, "ventas_netas", "T2", "T3", {"marca": "Brío"}, ["region"])
    by_region = {r["region"]: r for r in res["filas_ordenadas_de_mayor_caida_a_mayor_alza"]}
    assert by_region["Caribe"]["variacion_pct"] == 50.0 and by_region["Sur"]["variacion_pct"] == -25.0
    assert res["periodos"] == ["T2-2026", "T3-2026"]
