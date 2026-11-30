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
    # Contexto público real de Quala (data/contexto_quala). Poner en false para usar solo los insumos del caso.
    include_public_context: bool = True
    llm_timeout_s: float = 90.0
    max_agent_steps: int = 6
    max_question_chars: int = 600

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
