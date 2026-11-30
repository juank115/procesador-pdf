import pytest
from fastapi.testclient import TestClient

from backend.app.api.routes import get_llm, rate_limiter
from backend.app.config import Settings, get_settings
from backend.app.llm.client import LLMError
from backend.app.main import app

from .conftest import FakeLLM, final_reply, tool_reply

COMPARE = {"metrica": "ventas_netas", "periodo_a": "T1-2026", "periodo_b": "T2-2026",
           "agrupar_por": ["region"], "filtros": {"marca": "Brío"}}


@pytest.fixture
def client():
    rate_limiter.hits.clear()
    yield TestClient(app, raise_server_exceptions=False)
    app.dependency_overrides.clear()


def test_health_and_sources(client):
    health = client.get("/api/health").json()
    assert health["status"] == "ok" and health["registros_ventas"] > 3000
    sources = client.get("/api/sources").json()
    assert len(sources["documentos"]) == 4
    assert sources["calidad_datos"]["filas_excluidas"] > 0


def test_ask_end_to_end_with_fake_llm(client):
    # Usa los datos reales de data/: Norte es la región con mayor caída (-23,11%).
    answer = {"resumen": "Norte cayó 23,1%.", "hechos": [{"texto": "Norte: -23,11%.", "fuentes": ["C1"]}]}
    app.dependency_overrides[get_llm] = lambda: FakeLLM([tool_reply("comparar_periodos", COMPARE),
                                                         final_reply(answer)])
    res = client.post("/api/ask", json={"pregunta": "¿Qué región cayó más?"})
    assert res.status_code == 200, res.text
    body = res.json()
    assert body["verificacion"]["aprobada"] is True
    assert body["evidencia"][0]["contenido"]["filas_ordenadas_de_mayor_caida_a_mayor_alza"][0]["region"] == "Norte"


def test_validation_errors(client):
    assert client.post("/api/ask", json={"pregunta": ""}).status_code == 422
    assert client.post("/api/ask", json={"pregunta": "x" * 5000}).status_code == 422


def test_missing_api_key_returns_503(client):
    app.dependency_overrides[get_settings] = lambda: Settings(openrouter_api_key="", _env_file=None)
    res = client.post("/api/ask", json={"pregunta": "¿Qué región cayó más?"})
    assert res.status_code == 503
    assert "OPENROUTER_API_KEY" in res.json()["detail"]


def test_llm_errors_are_mapped(client):
    class RateLimited:
        def complete(self, *_):
            raise LLMError("límite", 429)

    app.dependency_overrides[get_llm] = lambda: RateLimited()
    res = client.post("/api/ask", json={"pregunta": "¿Qué región cayó más?"})
    assert res.status_code == 429 and res.json()["detail"] == "límite"


def test_rate_limit(client):
    app.dependency_overrides[get_settings] = lambda: Settings(rate_limit_per_minute=1, _env_file=None)
    app.dependency_overrides[get_llm] = lambda: FakeLLM([])
    client.post("/api/ask", json={"pregunta": "primera"})
    assert client.post("/api/ask", json={"pregunta": "segunda"}).status_code == 429


def test_paid_models_blocked_by_default():
    s = Settings(openrouter_model="anthropic/claude-sonnet-5.5",
                 openrouter_fallback_models="google/gemma-4-26b-a4b-it:free", _env_file=None)
    assert s.models == ["google/gemma-4-26b-a4b-it:free"]
    assert Settings(openrouter_model="openai/gpt-5", openrouter_fallback_models="", _env_file=None).models == []
    paid_ok = Settings(openrouter_model="openai/gpt-5", allow_paid_models=True, _env_file=None)
    assert paid_ok.models[0] == "openai/gpt-5"
