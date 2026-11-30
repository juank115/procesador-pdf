import pytest

from backend.app.llm.guardrails import extract_numbers, parse_answer, verify_answer
from backend.app.llm.schemas import LLMAnswer

EVIDENCE = {
    "C1": {"id": "C1", "contenido": {"valor_T1": 265311750, "valor_T2": 204002971, "variacion_pct": -23.11}},
    "D1": {"id": "D1", "contenido": {"texto": "El 34% de los abandonadores cita el precio."}},
}


@pytest.mark.parametrize("text,value", [
    ("265.311.750", 265311750), ("265,311,750", 265311750), ("-23,1%", -23.1), ("23.11", 23.11),
    ("265,3 millones", 265.3), ("1.234,5", 1234.5),
])
def test_extract_numbers_formats(text, value):
    mention = extract_numbers(text)[0]
    assert value in mention.candidates


def test_ignores_identifiers_like_t1_or_c3():
    assert [m.raw for m in extract_numbers("T1 vs T2 según C3")] == []


def _answer(text: str, fuentes=("C1",)) -> LLMAnswer:
    return LLMAnswer(resumen="ok", hechos=[{"texto": text, "fuentes": list(fuentes)}])


def test_verified_numbers_pass_with_rounding_and_scale():
    text = "Norte cayó 23,1% (de 265.311.750 a 204,0 millones); el 34% cita precio en 2026."
    v = verify_answer(_answer(text), EVIDENCE)
    assert v.ok, v.to_dict()
    assert v.numeros_revisados == 4  # 2026 se ignora por ser año


def test_detects_invented_number():
    v = verify_answer(_answer("Las ventas cayeron 31,7% en Norte."), EVIDENCE)
    assert v.numeros_no_verificados == ["31,7"]
    assert not v.ok


def test_detects_invalid_source_ids():
    v = verify_answer(_answer("Norte cayó 23,1%.", fuentes=("C1", "C99")), EVIDENCE)
    assert v.fuentes_invalidas == ["C99"]


def test_parse_answer_tolerates_fences_and_rejects_garbage():
    assert parse_answer('```json\n{"resumen": "x"}\n```').resumen == "x"
    assert parse_answer('Aquí va: {"resumen": "y", "hechos": []} fin').resumen == "y"
    assert parse_answer("no es json") is None
    assert parse_answer('{"hechos": []}') is None  # falta "resumen"
