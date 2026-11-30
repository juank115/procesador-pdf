"""Verificación automática de la respuesta del LLM.

1. Cada número escrito por el LLM debe existir en la evidencia (resultados de herramientas o textos
   citados). Así se detectan cifras inventadas o calculadas "de cabeza".
2. Las fuentes citadas deben ser ids de evidencia realmente generados en la consulta.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field

from .schemas import LLMAnswer

_NUMBER_RE = re.compile(
    r"(?<![A-Za-z\d.,])(-?\d{1,3}(?:[.,]\d{3})+(?:[.,]\d+)?|-?\d+(?:[.,]\d+)?)"
    r"(\s*(?:millones|mill\.?|mm|M)\b)?",
)


@dataclass(frozen=True)
class NumberMention:
    raw: str
    candidates: tuple[float, ...]  # interpretaciones posibles (p. ej. "1.234" -> 1234 o 1,234)
    decimals: int
    scale: float


def _interpretations(token: str) -> tuple[list[float], int]:
    sign = -1 if token.startswith("-") else 1
    t = token.lstrip("-")
    if "." in t and "," in t:
        dec_sep = "." if t.rfind(".") > t.rfind(",") else ","
        thou = "," if dec_sep == "." else "."
        whole, dec = t.replace(thou, "").split(dec_sep)
        return [sign * float(f"{whole}.{dec}")], len(dec)
    for sep in (".", ","):
        if sep in t:
            parts = t.split(sep)
            if len(parts) > 2:  # 1.181.755.800 -> separador de miles
                return [sign * float("".join(parts))], 0
            whole, dec = parts
            if len(dec) == 3:  # ambiguo: 1.234 puede ser 1234 o 1,234
                return [sign * float(whole + dec), sign * float(f"{whole}.{dec}")], 0
            return [sign * float(f"{whole}.{dec}")], len(dec)
    return [sign * float(t)], 0


def extract_numbers(text: str) -> list[NumberMention]:
    mentions = []
    for match in _NUMBER_RE.finditer(text):
        token, scale_word = match.group(1), match.group(2)
        values, decimals = _interpretations(token)
        scale = 1e6 if scale_word else 1.0
        mentions.append(NumberMention(match.group(0).strip(), tuple(values), decimals, scale))
    return mentions


def _is_trivial(m: NumberMention) -> bool:
    """Años, trimestres, conteos pequeños: no aportan riesgo de alucinación numérica."""
    v = abs(m.candidates[0])
    if m.scale == 1.0 and m.decimals == 0 and (v <= 12 or 1900 <= v <= 2100):
        return True
    return False


def evidence_numbers(evidence: list[dict]) -> list[float]:
    values: list[float] = []

    def walk(obj: object) -> None:
        if isinstance(obj, bool):
            return
        if isinstance(obj, (int, float)):
            values.append(float(obj))
        elif isinstance(obj, str):
            for m in extract_numbers(obj):
                values.extend(c * m.scale for c in m.candidates)
        elif isinstance(obj, dict):
            for v in obj.values():
                walk(v)
        elif isinstance(obj, list):
            for v in obj:
                walk(v)

    walk(evidence)
    return values


def _matches(m: NumberMention, pool: list[float]) -> bool:
    tolerance = 0.5 * 10 ** (-m.decimals) * m.scale + 1e-9
    for candidate in m.candidates:
        target = abs(candidate * m.scale)
        for value in pool:
            v = abs(value)
            if abs(v - target) <= tolerance or (v and abs(v - target) / v <= 0.0005):
                return True
    return False


@dataclass
class Verification:
    numeros_revisados: int = 0
    numeros_no_verificados: list[str] = field(default_factory=list)
    fuentes_invalidas: list[str] = field(default_factory=list)

    @property
    def ok(self) -> bool:
        return not self.numeros_no_verificados and not self.fuentes_invalidas

    def to_dict(self) -> dict:
        return {"numeros_revisados": self.numeros_revisados,
                "numeros_no_verificados": self.numeros_no_verificados,
                "fuentes_invalidas": self.fuentes_invalidas,
                "aprobada": self.ok}


def _answer_texts(answer: LLMAnswer) -> list[str]:
    texts = [answer.resumen, *answer.informacion_insuficiente]
    texts += [h.texto for h in answer.hechos]
    for h in answer.hipotesis:
        texts += [h.texto, *h.evidencia_a_favor, *h.evidencia_en_contra]
    texts += [c.descripcion for c in answer.contradicciones]
    return texts


def verify_answer(answer: LLMAnswer, evidence: dict[str, dict]) -> Verification:
    pool = evidence_numbers(list(evidence.values()))
    result = Verification()
    seen: set[str] = set()
    for text in _answer_texts(answer):
        for mention in extract_numbers(text):
            if _is_trivial(mention):
                continue
            result.numeros_revisados += 1
            if not _matches(mention, pool) and mention.raw not in seen:
                seen.add(mention.raw)
                result.numeros_no_verificados.append(mention.raw)
    cited = [s for h in answer.hechos for s in h.fuentes]
    cited += [s for h in answer.hipotesis for s in h.fuentes]
    cited += [s for c in answer.contradicciones for s in c.fuentes]
    result.fuentes_invalidas = sorted({s for s in cited if s not in evidence})
    return result


def strip_invalid_sources(answer: LLMAnswer, valid: set[str]) -> LLMAnswer:
    for item in [*answer.hechos, *answer.hipotesis, *answer.contradicciones]:
        item.fuentes = [s for s in item.fuentes if s in valid]
    return answer


def parse_answer(content: str | None) -> LLMAnswer | None:
    """Extrae y valida el JSON de la respuesta (tolera bloques ```json y texto alrededor)."""
    if not content:
        return None
    text = content.strip()
    fenced = re.search(r"```(?:json)?\s*(\{.*\})\s*```", text, re.DOTALL)
    if fenced:
        text = fenced.group(1)
    else:
        start, end = text.find("{"), text.rfind("}")
        if start == -1 or end == -1:
            return None
        text = text[start:end + 1]
    try:
        return LLMAnswer.model_validate(json.loads(text))
    except (json.JSONDecodeError, ValueError):
        return None
