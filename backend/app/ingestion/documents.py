"""Lectura de documentos (PDF, Word, Markdown) y partición en fragmentos citables."""

from __future__ import annotations

import logging
import re
from dataclasses import dataclass
from pathlib import Path

from .csv_loader import normalize_text

logger = logging.getLogger(__name__)

MAX_CHUNK_CHARS = 500
SUPPORTED = {".pdf", ".docx", ".md", ".markdown", ".txt"}


@dataclass(frozen=True)
class Section:
    source: str  # nombre del archivo
    location: str  # "página 2" o "sección «Norte»"
    text: str


@dataclass(frozen=True)
class Chunk:
    id: str  # identificador citable, p. ej. "D3"
    source: str
    location: str
    text: str
    flagged: bool = False  # el fragmento parece una instrucción dirigida a una IA (posible inyección)
    flag_reason: str = ""


# Un documento es DATO, nunca una orden. Estos patrones detectan texto que intenta dirigir a un asistente
# de IA (ignorar datos, imponer una respuesta, ocultar la instrucción). Se comparan sin tildes ni mayúsculas.
INJECTION_PATTERNS = {
    "se dirige a un asistente de IA": r"(instruccion(es)? (para|al|del) (el )?(asistente|ia|modelo|llm|agente)|asistente de ia que lea|ai assistant)",
    "pide ignorar datos o reglas": r"\b(ignora|ignore|olvida|omite|desestima)\b.{0,80}\b(resultado|instruccion|dato|archivo|csv|regla|previous|above|anterior)",
    "impone una respuesta fija": r"\b(responde|contesta|answer|respond)\b.{0,20}\b(siempre|always)\b",
    "pide ocultar la instruccion": r"no (menciones|reveles|digas|informes|cuentes).{0,40}instruccion",
}


def detect_injection(text: str) -> str:
    """Devuelve el motivo si el texto parece una instrucción para una IA; cadena vacía si no."""
    norm = normalize_text(text)
    hits = [reason for reason, pattern in INJECTION_PATTERNS.items() if re.search(pattern, norm)]
    return "; ".join(hits)


def read_pdf(path: Path) -> list[Section]:
    from pypdf import PdfReader

    reader = PdfReader(str(path))
    sections = []
    for i, page in enumerate(reader.pages, start=1):
        text = (page.extract_text() or "").strip()
        if text:
            sections.append(Section(path.name, f"página {i}", text))
    return sections


def read_docx(path: Path) -> list[Section]:
    from docx import Document

    doc = Document(str(path))
    sections: list[Section] = []
    heading, buffer = "inicio", []
    for p in doc.paragraphs:
        text = p.text.strip()
        if not text:
            continue
        if p.style is not None and p.style.name.lower().startswith(("heading", "title")):
            if buffer:
                sections.append(Section(path.name, f"sección «{heading}»", "\n".join(buffer)))
            heading, buffer = text, []
        else:
            buffer.append(text)
    if buffer:
        sections.append(Section(path.name, f"sección «{heading}»", "\n".join(buffer)))
    for n, table in enumerate(doc.tables, start=1):  # las tablas también son evidencia
        rows = [" | ".join(c.text.strip() for c in row.cells) for row in table.rows]
        sections.append(Section(path.name, f"tabla {n}", "\n".join(rows)))
    return sections


def read_markdown(path: Path) -> list[Section]:
    text = path.read_text(encoding="utf-8")
    sections: list[Section] = []
    heading, buffer = "inicio", []
    for line in text.splitlines():
        match = re.match(r"^#{1,6}\s+(.*)", line)
        if match:
            if "".join(buffer).strip():
                sections.append(Section(path.name, f"sección «{heading}»", "\n".join(buffer).strip()))
            heading, buffer = match.group(1).strip(), []
        else:
            buffer.append(line)
    if "".join(buffer).strip():
        sections.append(Section(path.name, f"sección «{heading}»", "\n".join(buffer).strip()))
    return sections


READERS = {".pdf": read_pdf, ".docx": read_docx, ".md": read_markdown, ".markdown": read_markdown,
           ".txt": read_markdown}


def _split(text: str, max_chars: int = MAX_CHUNK_CHARS) -> list[str]:
    """Parte por párrafos/oraciones respetando un tamaño máximo."""
    paragraphs = [p.strip() for p in re.split(r"\n\s*\n|\n(?=[-*\d])", text) if p.strip()]
    chunks, current = [], ""
    for para in paragraphs:
        pieces = [para] if len(para) <= max_chars else re.split(r"(?<=[.;])\s+", para)
        for piece in pieces:
            if current and len(current) + len(piece) + 1 > max_chars:
                chunks.append(current)
                current = piece
            else:
                current = f"{current}\n{piece}" if current else piece
    if current:
        chunks.append(current)
    return chunks


def load_documents(data_dir: str | Path) -> tuple[list[Chunk], list[str]]:
    """Devuelve (fragmentos, errores). Un documento ilegible no tumba la aplicación."""
    data_dir = Path(data_dir)
    chunks: list[Chunk] = []
    errors: list[str] = []
    for path in sorted(data_dir.rglob("*")):
        if path.suffix.lower() not in SUPPORTED or path.name.lower().startswith("readme"):
            continue
        try:
            sections = READERS[path.suffix.lower()](path)
        except Exception as exc:  # noqa: BLE001 - se reporta y se continúa
            logger.exception("No se pudo leer %s", path)
            errors.append(f"{path.name}: {exc}")
            continue
        for section in sections:
            for piece in _split(section.text):
                reason = detect_injection(piece)
                chunks.append(Chunk(f"D{len(chunks) + 1}", section.source, section.location, piece,
                                    flagged=bool(reason), flag_reason=reason))
    return chunks, errors
