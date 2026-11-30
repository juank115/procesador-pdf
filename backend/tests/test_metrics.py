import pytest

from backend.app.analytics import metrics as m


def test_compare_periods_by_region_hand_computed(small_dataset):
    res = m.compare_periods(small_dataset.df, "ventas_netas", "T1-2026", "T2-2026", {"marca": "brio"}, ["region"])
    rows = res["filas_ordenadas_de_mayor_caida_a_mayor_alza"]
    assert [r["region"] for r in rows] == ["Norte", "Sur"]  # mayor caída primero
    assert rows[0]["valor_T1-2026"] == 1000 and rows[0]["valor_T2-2026"] == 800
    assert rows[0]["variacion_pct"] == -20.0
    assert rows[1]["variacion_pct"] == -10.0
    assert res["total"]["valor_T1-2026"] == 1500 and res["total"]["valor_T2-2026"] == 1250
    assert res["total"]["variacion_pct"] == pytest.approx(-16.67)
    assert "variación %" in res["formula"]


def test_aggregate_price_and_grouping(small_dataset):
    res = m.aggregate(small_dataset.df, "precio_promedio", {"marca": "Brío", "region": "Norte"}, "T1-2026")
    assert res["total"] == 100.0  # 1000 / 10
    grouped = m.aggregate(small_dataset.df, "ventas_netas", None, "T1-2026", ["marca"])
    assert {r["marca"]: r["valor"] for r in grouped["filas"]} == {"Brío": 1500, "Vela": 500}


def test_percentage_metrics_report_points_not_pct(small_dataset):
    res = m.compare_periods(small_dataset.df, "frecuencia_promo_competencia_pct", "T1-2026", "T2-2026",
                            {"marca": "Brío"})
    assert res["total"]["variacion_pct"] is None
    assert res["total"]["diferencia"] == 50.0  # 0% -> 50% de registros con promo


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


def test_promo_association_flags_limitations(small_dataset):
    res = m.promo_association(small_dataset.df, "T1-2026", "T2-2026")
    assert any("causalidad" in x for x in res["limitaciones"])
    assert {r["region"] for r in res["por_region"]} == {"Norte", "Sur"}
    assert res["correlacion_pearson_regiones"] is None  # menos de 3 regiones: no se calcula
