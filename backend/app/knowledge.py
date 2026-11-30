"""Carga única (por proceso) de la base de ventas y el índice documental."""

from __future__ import annotations

import logging
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

from .config import get_settings
from .ingestion.csv_loader import SalesDataset, load_sales
from .ingestion.documents import load_documents
from .retrieval.bm25 import DocumentIndex

logger = logging.getLogger(__name__)


@dataclass
class KnowledgeBase:
    sales: SalesDataset
    index: DocumentIndex
    document_errors: list[str]


def build_knowledge(data_dir: Path, include_public_context: bool = True) -> KnowledgeBase:
    csv_files = sorted(data_dir.glob("*.csv"))
    if not csv_files:
        raise FileNotFoundError(f"No hay archivo CSV de ventas en {data_dir}")
    sales = load_sales(csv_files[0])
    chunks, errors = load_documents(data_dir, include_public_context)
    logger.info("Ventas: %s filas válidas. Documentos: %s fragmentos.", len(sales.df), len(chunks))
    return KnowledgeBase(sales=sales, index=DocumentIndex(chunks), document_errors=errors)


@lru_cache
def get_knowledge() -> KnowledgeBase:
    settings = get_settings()
    return build_knowledge(settings.data_dir, settings.include_public_context)
