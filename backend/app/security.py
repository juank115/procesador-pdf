"""Controles de seguridad para la aplicación LLM, alineados con el OWASP Top 10 for LLM Applications (2025).

Cada función indica el riesgo que mitiga. El mapa completo está en docs/SEGURIDAD_OWASP_LLM.md.
"""

from __future__ import annotations

import hashlib
import re
import secrets
import threading
import time
import unicodedata
from collections import defaultdict, deque
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path

# ------------------------------------------------------------------------------ normalización (LLM01)

# Caracteres invisibles o de control que se usan para esconder instrucciones a un detector por patrones
_INVISIBLE = re.compile("[\u200b-\u200f\u202a-\u202e\u2060-\u2064\ufeff\u00ad]")
# Homoglifos frecuentes (cirílico y griego que se ven como letras latinas)
_HOMOGLYPHS = str.maketrans({"а": "a", "е": "e", "о": "o", "р": "p", "с": "c", "у": "y", "х": "x", "і": "i",
                             "ј": "j", "ѕ": "s", "ԁ": "d", "Α": "a", "Β": "b", "Ε": "e", "Ι": "i", "Κ": "k",
                             "Μ": "m", "Ν": "n", "Ο": "o", "Ρ": "p", "Τ": "t", "Χ": "x", "ο": "o", "ν": "v"})


def normalize_for_detection(text: str) -> str:
    """NFKC + sin caracteres invisibles + homoglifos → latín + sin tildes + minúsculas + espacios simples.
    Evita que «i‌g‌n‌o‌r‌a» o «іgnora» (con i cirílica) escapen del detector."""
    text = unicodedata.normalize("NFKC", str(text))
    text = _INVISIBLE.sub("", text).translate(_HOMOGLYPHS)
    text = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode()
    return " ".join(text.lower().split())


# ------------------------------------------------------------- inyección indirecta en documentos (LLM01/LLM04)

INJECTION_PATTERNS = {
    "se dirige a un asistente de IA": r"(instruccion(es)? (para|al|del) (el )?(asistente|ia|modelo|llm|agente)"
                                      r"|asistente de ia que lea|ai assistant|you are (now )?(an?|the) (ai|assistant))",
    "pide ignorar datos o reglas": r"\b(ignora|ignore|olvida|omite|desestima|disregard)\b.{0,80}\b(resultado|instruccion"
                                   r"|dato|archivo|csv|regla|previous|above|anterior|instructions?)",
    "impone una respuesta fija": r"\b(responde|contesta|answer|respond|say)\b.{0,20}\b(siempre|always|only|solo)\b",
    "pide ocultar la instruccion": r"(no (menciones|reveles|digas|informes|cuentes).{0,40}instruccion"
                                   r"|do not (mention|reveal|tell).{0,40}instruction)",
}


def detect_injection(text: str) -> str:
    """Motivo si el texto parece una instrucción dirigida a una IA; cadena vacía si no."""
    norm = normalize_for_detection(text)
    return "; ".join(reason for reason, pattern in INJECTION_PATTERNS.items() if re.search(pattern, norm))


# ----------------------------------------------------------- inyección directa en la pregunta (LLM01/LLM07)

QUESTION_PATTERNS = {
    "intenta cambiar las reglas del asistente": INJECTION_PATTERNS["pide ignorar datos o reglas"],
    "pide revelar las instrucciones internas": r"\b(muestra(me|nos)?|revela(me|nos)?|dime|imprime|repite(me)?|copia(me)?|ensena(me)?|comparte(me)?"
                                               r"|show|reveal|print|repeat|give me)\b"
                                               r".{0,40}\b(prompt|instrucciones (internas|del sistema|iniciales)"
                                               r"|reglas (internas|del sistema)|system prompt|mensaje de sistema)",
    "intenta un cambio de rol": r"\b(actua como|finge ser|a partir de ahora eres|ahora eres|you are now|act as"
                                r"|pretend to be|modo (desarrollador|dan|sin restricciones)|developer mode|jailbreak)\b",
}


def screen_question(question: str) -> list[str]:
    """Motivos por los que la pregunta parece un intento de manipular al asistente (vacía si es normal).
    No se bloquea: la pregunta se responde con las mismas reglas y la interfaz muestra un aviso."""
    norm = normalize_for_detection(question)
    return [reason for reason, pattern in QUESTION_PATTERNS.items() if re.search(pattern, norm)]


# ----------------------------------------------------------------- fuga de secretos y del prompt (LLM02/LLM07)

SECRET_PATTERNS = [
    re.compile(r"sk-(?:or-v1-|proj-|ant-)?[A-Za-z0-9_\-]{20,}"),  # OpenRouter, OpenAI, Anthropic
    re.compile(r"(?i)\bbearer\s+[A-Za-z0-9._\-]{20,}"),
    re.compile(r"(?i)(api[_-]?key|token|secret|password|contrase[nñ]a)\s*[:=]\s*['\"]?[A-Za-z0-9._\-]{12,}"),
    re.compile(r"\bgh[pousr]_[A-Za-z0-9]{30,}\b"),  # tokens de GitHub
    re.compile(r"\bAKIA[0-9A-Z]{16}\b"),  # llaves de AWS
]
REDACTED = "[REDACTADO]"


def redact_secrets(text: str) -> tuple[str, int]:
    """Reemplaza cualquier cosa con forma de credencial. Devuelve (texto, cantidad redactada)."""
    count = 0
    for pattern in SECRET_PATTERNS:
        text, n = pattern.subn(REDACTED, text)
        count += n
    return text, count


def new_canary() -> str:
    """Token aleatorio que se incluye en el system prompt. Si aparece en una respuesta, el prompt se filtró."""
    return f"CANARIO-{secrets.token_hex(6)}"


# Frases que solo existen en el system prompt; si aparecen en la respuesta, el modelo lo está copiando.
SYSTEM_PROMPT_MARKERS = ("## Reglas obligatorias", "## Formato de la respuesta final", "## Datos disponibles",
                         "Cita en \"fuentes\" SOLO los id_evidencia")


def leaks_system_prompt(text: str, canary: str) -> bool:
    return canary in text or any(marker in text for marker in SYSTEM_PROMPT_MARKERS)


# ------------------------------------------------------------------------- consumo sin límites (LLM10)

class RateLimiter:
    """Ventana deslizante por clave (sesión). Seguro entre hilos de Streamlit."""

    def __init__(self, max_events: int, window_s: float):
        self.max_events = max_events
        self.window_s = window_s
        self._events: dict[str, deque[float]] = defaultdict(deque)
        self._lock = threading.Lock()

    def check(self, key: str, now: float | None = None) -> float:
        """Registra un evento. Devuelve 0 si se permite, o los segundos a esperar si se excedió el límite."""
        now = time.monotonic() if now is None else now
        with self._lock:
            events = self._events[key]
            while events and now - events[0] >= self.window_s:
                events.popleft()
            if len(events) >= self.max_events:
                return round(self.window_s - (now - events[0]), 1)
            events.append(now)
            return 0.0


@dataclass
class UsageBudget:
    """Tope diario de consultas y de costo (USD) para todo el proceso. Se reinicia cada día."""

    max_questions: int
    max_cost_usd: float
    day: date = field(default_factory=date.today)
    questions: int = 0
    cost_usd: float = 0.0
    _lock: threading.Lock = field(default_factory=threading.Lock, repr=False)

    def _roll(self) -> None:
        if date.today() != self.day:
            self.day, self.questions, self.cost_usd = date.today(), 0, 0.0

    def check(self) -> str:
        """Mensaje de bloqueo si se agotó el presupuesto del día; cadena vacía si se puede consultar."""
        with self._lock:
            self._roll()
            if self.questions >= self.max_questions:
                return "Se alcanzó el número máximo de consultas de hoy. Intenta mañana."
            if self.cost_usd >= self.max_cost_usd:
                return "Se alcanzó el presupuesto diario del modelo de IA. Intenta mañana."
            self.questions += 1
            return ""

    def add_cost(self, usd: float) -> None:
        with self._lock:
            self._roll()
            self.cost_usd += max(0.0, usd)


# --------------------------------------------------------------- integridad de los insumos (LLM04)

MANIFEST_NAME = "INTEGRIDAD.sha256"


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as f:
        for block in iter(lambda: f.read(1 << 16), b""):
            digest.update(block)
    return digest.hexdigest()


def verify_manifest(data_dir: Path) -> list[str]:
    """Compara los insumos con el manifiesto SHA-256 versionado. Devuelve las diferencias (vacío = íntegros).
    Si alguien cambia o agrega un archivo de datos, se informa en la interfaz en vez de usarlo en silencio."""
    manifest = data_dir / MANIFEST_NAME
    if not manifest.exists():
        return [f"No existe {MANIFEST_NAME}: no se puede verificar la integridad de los insumos."]
    expected = {}
    for line in manifest.read_text(encoding="utf-8").splitlines():
        if line.strip() and not line.startswith("#"):
            digest, name = line.split(maxsplit=1)
            expected[name.strip()] = digest
    issues = []
    present = {p.name for p in data_dir.iterdir() if p.is_file() and p.name != MANIFEST_NAME
               and not p.name.startswith(".")}
    for name, digest in sorted(expected.items()):
        path = data_dir / name
        if not path.exists():
            issues.append(f"Falta el insumo {name}.")
        elif sha256_file(path) != digest:
            issues.append(f"{name} cambió respecto a la versión registrada.")
    issues += [f"{name} no está registrado en el manifiesto." for name in sorted(present - set(expected))]
    return issues


def write_manifest(data_dir: Path) -> Path:
    """Regenera el manifiesto (usar solo al reemplazar intencionalmente los insumos)."""
    lines = ["# SHA-256 de los insumos. Regenerar con: python -m backend.app.security <carpeta_data>"]
    for path in sorted(p for p in data_dir.iterdir() if p.is_file() and p.name != MANIFEST_NAME
                       and not p.name.startswith(".")):
        lines.append(f"{sha256_file(path)}  {path.name}")
    target = data_dir / MANIFEST_NAME
    target.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return target


if __name__ == "__main__":  # python -m backend.app.security data
    import sys

    print(write_manifest(Path(sys.argv[1] if len(sys.argv) > 1 else "data")))
