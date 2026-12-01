"""Carga única (por proceso) de la base de ventas y el índice documental."""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path

from .config import get_settings
from .security import verify_manifest
from .ingestion.csv_loader import SalesDataset, load_sales
from .ingestion.documents import load_documents
from .retrieval.bm25 import DocumentIndex

logger = logging.getLogger(__name__)


@dataclass
class KnowledgeBase:
    sales: SalesDataset
    index: DocumentIndex
    document_errors: list[str]
    integrity_issues: list[str] = field(default_factory=list)


def build_knowledge(data_dir: Path) -> KnowledgeBase:
    csv_files = sorted(data_dir.glob("*.csv"))
    if not csv_files:
        raise FileNotFoundError(f"No hay archivo CSV de ventas en {data_dir}")
    sales = load_sales(csv_files[0])
    chunks, errors = load_documents(data_dir)
    logger.info("Ventas: %s filas válidas. Documentos: %s fragmentos.", len(sales.df), len(chunks))
    integrity = verify_manifest(data_dir)  # OWASP LLM04: detectar insumos alterados o no registrados
    for issue in integrity:
        logger.warning("Integridad de insumos: %s", issue)
    return KnowledgeBase(sales=sales, index=DocumentIndex(chunks), document_errors=errors,
                         integrity_issues=integrity)


@lru_cache
def get_knowledge() -> KnowledgeBase:
    return build_knowledge(get_settings().data_dir)
