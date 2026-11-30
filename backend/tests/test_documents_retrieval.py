from pathlib import Path

from docx import Document

from backend.app.ingestion.documents import load_documents
from backend.app.retrieval.bm25 import DocumentIndex, tokenize


def _make_corpus(tmp_path: Path) -> Path:
    (tmp_path / "reporte.md").write_text(
        "# Reporte\n\n## Resumen\nLa caída se concentró en Centro.\n\n## Precio\nEl alza de precio fue bien recibida.\n",
        encoding="utf-8")
    doc = Document()
    doc.add_heading("Norte", level=1)
    doc.add_paragraph("Quiebres de stock en tiendas de barrio; el distribuidor no pasó.")
    doc.save(str(tmp_path / "pdv.docx"))
    try:
        from reportlab.pdfgen import canvas

        c = canvas.Canvas(str(tmp_path / "estudio.pdf"))
        c.drawString(72, 750, "El 34% de los abandonadores menciona el precio como motivo.")
        c.showPage()
        c.drawString(72, 750, "Limitaciones: no permite establecer causalidad.")
        c.save()
    except ImportError:  # reportlab es dependencia de desarrollo
        pass
    (tmp_path / "roto.pdf").write_bytes(b"esto no es un pdf")
    return tmp_path


def test_load_documents_with_locations_and_errors(tmp_path):
    chunks, errors = load_documents(_make_corpus(tmp_path))
    sources = {(c.source, c.location) for c in chunks}
    assert ("reporte.md", "sección «Precio»") in sources
    assert ("pdv.docx", "sección «Norte»") in sources
    assert ("estudio.pdf", "página 2") in sources
    assert any("roto.pdf" in e for e in errors)  # un archivo dañado no tumba la carga
    assert [c.id for c in chunks] == [f"D{i}" for i in range(1, len(chunks) + 1)]


def test_bm25_ranks_relevant_chunk_first(tmp_path):
    chunks, _ = load_documents(_make_corpus(tmp_path))
    index = DocumentIndex(chunks)
    top = index.search("quiebres de stock en el Norte", k=1)[0][0]
    assert top.source == "pdv.docx"
    top_price = index.search("precio", k=3, source="reporte")[0][0]
    assert top_price.location == "sección «Precio»"
    assert index.search("xyzzy inexistente") == []


def test_tokenize_ignores_accents_and_stopwords():
    assert tokenize("Las promociones de la Región") == tokenize("promocion region")


def test_public_context_can_be_excluded(tmp_path):
    (tmp_path / "caso.md").write_text("# Caso\nVentas de Brío.\n", encoding="utf-8")
    (tmp_path / "contexto_quala").mkdir()
    (tmp_path / "contexto_quala" / "perfil.md").write_text("# Perfil\nContexto real.\n", encoding="utf-8")
    with_ctx, _ = load_documents(tmp_path)
    without_ctx, _ = load_documents(tmp_path, include_public_context=False)
    assert {c.source for c in with_ctx} == {"caso.md", "perfil.md"}
    assert {c.source for c in without_ctx} == {"caso.md"}
