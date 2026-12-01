"""Configuración centralizada. Las credenciales SOLO se leen de variables de entorno / .env."""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

ROOT_DIR = Path(__file__).resolve().parents[2]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=ROOT_DIR / ".env", extra="ignore")

    openrouter_api_key: str = ""
    openrouter_base_url: str = "https://openrouter.ai/api/v1"
    openrouter_model: str = "nvidia/nemotron-3.5-super-vl:free"
    # Modelos alternativos separados por coma (OpenRouter los usa si el principal falla o da 429).
    openrouter_fallback_models: str = "nvidia/nemotron-3-ultra-550b-a55b:free,google/gemma-4-26b-a4b-it:free"
    # Candado de costo: por defecto solo se permiten modelos gratuitos (sufijo ":free").
    allow_paid_models: bool = False

    data_dir: Path = ROOT_DIR / "data"
    llm_timeout_s: float = 90.0
    max_agent_steps: int = 6
    max_question_chars: int = 600

    # Límites de consumo (OWASP LLM10)
    max_output_tokens: int = 3000           # tope de tokens generados por llamada al LLM
    max_tool_calls: int = 20                # tope de herramientas ejecutadas por pregunta
    max_tool_result_chars: int = 12000      # tope del resultado de una herramienta que se envía al LLM
    rate_limit_questions: int = 8           # preguntas por sesión...
    rate_limit_window_s: float = 300.0      # ...en esta ventana (segundos)
    daily_max_questions: int = 300          # tope diario de preguntas para todo el despliegue
    daily_budget_usd: float = 2.0           # tope diario de costo del LLM (solo aplica a modelos pagos)

    @property
    def fallback_models(self) -> list[str]:
        return [m.strip() for m in self.openrouter_fallback_models.split(",") if m.strip()]

    @property
    def models(self) -> list[str]:
        """Modelo principal + alternativos, sin modelos pagos salvo que se permitan explícitamente."""
        candidates = [self.openrouter_model.strip(), *self.fallback_models]
        if self.allow_paid_models:
            return candidates
        return [m for m in candidates if m.endswith(":free")]

    @property
    def llm_configured(self) -> bool:
        return bool(self.openrouter_api_key.strip())


@lru_cache
def get_settings() -> Settings:
    return Settings()
