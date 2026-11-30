"""Recuperación léxica BM25 sobre los fragmentos de documentos.

Se eligió BM25 (sin embeddings) porque el corpus es pequeño, es determinista, explicable,
no requiere descargar modelos y cabe en el límite de tamaño de una función serverless.
"""

from __future__ import annotations

import re

from rank_bm25 import BM25Okapi

from ..ingestion.csv_loader import normalize_text
from ..ingestion.documents import Chunk

STOPWORDS = set(
    "a al algo ante antes como con contra cual cuando de del desde donde durante e el ella ellas ellos en "
    "entre era es esa ese eso esta este esto estos fue fueron ha han hay la las le les lo los mas me mi muy "
    "no nos o otra otro para pero por porque que se segun ser si sin sobre son su sus tambien te tiene "
    "todo tu un una uno unos y ya cual cuales qué cómo podria podrian puede pueden ayudar explicar".split()
)


def _stem(token: str) -> str:
    for suffix in ("aciones", "acion", "es", "s"):
        if len(token) > 4 and token.endswith(suffix):
            return token[: -len(suffix)]
    return token


def tokenize(text: str) -> list[str]:
    tokens = re.findall(r"[a-z0-9]+", normalize_text(text))
    return [_stem(t) for t in tokens if t not in STOPWORDS and len(t) > 1]


class DocumentIndex:
    def __init__(self, chunks: list[Chunk]):
        self.chunks = chunks
        self._by_id = {c.id: c for c in chunks}
        corpus = [tokenize(f"{c.source} {c.location} {c.text}") for c in chunks]
        self._bm25 = BM25Okapi(corpus) if chunks else None

    def get(self, chunk_id: str) -> Chunk | None:
        return self._by_id.get(chunk_id)

    def search(self, query: str, k: int = 5, source: str | None = None) -> list[tuple[Chunk, float]]:
        if not self._bm25:
            return []
        scores = self._bm25.get_scores(tokenize(query))
        ranked = sorted(zip(self.chunks, scores), key=lambda x: x[1], reverse=True)
        if source:
            ranked = [(c, s) for c, s in ranked if normalize_text(source) in normalize_text(c.source)]
        return [(c, float(s)) for c, s in ranked[:k] if s > 0]

    def flagged(self) -> list[Chunk]:
        """Fragmentos que parecen instrucciones dirigidas a una IA (posible inyección de prompt)."""
        return [c for c in self.chunks if c.flagged]

    def sources(self) -> list[dict]:
        out: dict[str, int] = {}
        for c in self.chunks:
            out[c.source] = out.get(c.source, 0) + 1
        return [{"archivo": name, "fragmentos": n} for name, n in out.items()]
