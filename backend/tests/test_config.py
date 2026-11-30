import pytest

from backend.app.config import Settings
from backend.app.llm.client import LLMError, OpenRouterClient


def test_paid_models_blocked_by_default():
    s = Settings(openrouter_model="anthropic/claude-sonnet-5.5",
                 openrouter_fallback_models="google/gemma-4-26b-a4b-it:free", _env_file=None)
    assert s.models == ["google/gemma-4-26b-a4b-it:free"]
    assert Settings(openrouter_model="openai/gpt-5", openrouter_fallback_models="", _env_file=None).models == []
    assert Settings(openrouter_model="openai/gpt-5", allow_paid_models=True, _env_file=None).models[0] == "openai/gpt-5"


def test_missing_api_key_is_a_clear_error():
    with pytest.raises(LLMError, match="OPENROUTER_API_KEY") as exc:
        OpenRouterClient(Settings(openrouter_api_key="", _env_file=None))
    assert exc.value.status_code == 503


def test_no_free_model_configured_fails_before_calling_provider():
    client = OpenRouterClient(Settings(openrouter_api_key="x", openrouter_model="openai/gpt-5",
                                       openrouter_fallback_models="", _env_file=None))
    with pytest.raises(LLMError, match="gratuitos"):
        client.complete([{"role": "user", "content": "hola"}], None)
