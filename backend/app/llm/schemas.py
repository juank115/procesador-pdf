"""Estructura obligatoria de la respuesta del LLM (validada con Pydantic)."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field


class Hecho(BaseModel):
    texto: str
    fuentes: list[str] = Field(default_factory=list)


class Hipotesis(BaseModel):
    texto: str
    evidencia_a_favor: list[str] = Field(default_factory=list)
    evidencia_en_contra: list[str] = Field(default_factory=list)
    fuentes: list[str] = Field(default_factory=list)


class Contradiccion(BaseModel):
    descripcion: str
    fuentes: list[str] = Field(default_factory=list)


class LLMAnswer(BaseModel):
    resumen: str
    hechos: list[Hecho] = Field(default_factory=list)
    hipotesis: list[Hipotesis] = Field(default_factory=list)
    informacion_insuficiente: list[str] = Field(default_factory=list)
    contradicciones: list[Contradiccion] = Field(default_factory=list)
    nivel_confianza: Literal["alto", "medio", "bajo"] = "medio"


ANSWER_JSON_EXAMPLE = """{
  "resumen": "Respuesta directa en 1-3 frases.",
  "hechos": [{"texto": "Afirmación verificada con cifras exactas de las herramientas.", "fuentes": ["C1"]}],
  "hipotesis": [{"texto": "Posible explicación no demostrada.", "evidencia_a_favor": ["..."], "evidencia_en_contra": ["..."], "fuentes": ["D2", "C3"]}],
  "informacion_insuficiente": ["Qué no se puede afirmar y por qué."],
  "contradicciones": [{"descripcion": "Fuente X dice A, pero los datos muestran B.", "fuentes": ["D11", "C1"]}],
  "nivel_confianza": "alto | medio | bajo"
}"""
