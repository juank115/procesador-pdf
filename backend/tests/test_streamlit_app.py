"""Pruebas de la interfaz con el arnés oficial de Streamlit (sin navegador ni LLM real)."""

from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

from backend.app import service
from backend.app.config import get_settings
from backend.app.llm.client import LLMError

from .conftest import FakeLLM, final_reply, tool_reply

APP = str(Path(__file__).resolve().parents[2] / "streamlit_app.py")
COMPARE = {"metrica": "ventas_netas", "periodo_a": "T1-2026", "periodo_b": "T2-2026",
           "agrupar_por": ["region"], "filtros": {"marca": "Brío"}}
ANSWER = {"resumen": "Sur cayó 30,3%.", "hechos": [{"texto": "Sur: -30,27%.", "fuentes": ["C1"]}],
          "nivel_confianza": "alto"}


def _html(at: AppTest) -> str:
    return "\n".join(str(getattr(el, "proto", el)) for el in at.get("html"))


@pytest.fixture(autouse=True)
def _env(monkeypatch):
    monkeypatch.setenv("OPENROUTER_API_KEY", "test-key")  # la key real nunca se usa en pruebas
    get_settings.cache_clear()
    yield
    get_settings.cache_clear()


def test_renders_home_with_suggestions_and_data_quality():
    at = AppTest.from_file(APP, default_timeout=60).run()
    assert not at.exception
    assert sorted(b.key for b in at.button) == ["sug_0", "sug_1", "sug_2", "sug_3"]
    assert "¿Qué quieres saber de Brío?" in _html(at)
    sidebar_text = " ".join(md.value for md in at.sidebar.markdown)
    assert "Cómo se limpiaron los datos" in sidebar_text


def test_suggestion_runs_agent_and_shows_verified_answer(monkeypatch):
    monkeypatch.setattr(service, "make_llm",
                        lambda: FakeLLM([tool_reply("comparar_periodos", COMPARE), final_reply(ANSWER)]))
    at = AppTest.from_file(APP, default_timeout=60).run()
    at.button(key="sug_0").click().run()
    assert not at.exception
    html = _html(at)
    assert "Sur cayó 30,3%." in html
    assert "cifras verificadas" in html
    assert any("cálculos y documentos" in e.label for e in at.expander)


def test_llm_error_shows_error_card_and_retry(monkeypatch):
    def failing():
        raise LLMError("OpenRouter alcanzó el límite de uso del modelo gratuito.", 429)

    monkeypatch.setattr(service, "make_llm", failing)
    at = AppTest.from_file(APP, default_timeout=60).run()
    at.chat_input[0].set_value("¿Qué región cayó más?").run()
    assert not at.exception
    assert "límite de uso" in _html(at)
    assert any(b.label == "Reintentar" for b in at.button)


def test_html_is_escaped(monkeypatch):
    evil = {**ANSWER, "resumen": "<script>alert(1)</script>"}
    monkeypatch.setattr(service, "make_llm",
                        lambda: FakeLLM([tool_reply("comparar_periodos", COMPARE), final_reply(evil)]))
    at = AppTest.from_file(APP, default_timeout=60).run()
    at.chat_input[0].set_value("pregunta").run()
    html = _html(at)
    assert "<script>alert(1)</script>" not in html
    assert "&lt;script&gt;" in html
