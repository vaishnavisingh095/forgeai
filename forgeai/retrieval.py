"""
ForgeAI – TF-IDF based retrieval engine.

Provides simple but effective semantic search over document chunks
using scikit-learn's TfidfVectorizer and cosine similarity.
No external vector database required.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from typing import Sequence

import numpy as np
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity

from forgeai.models import Chunk, Document

logger = logging.getLogger(__name__)


# ── Result container ──────────────────────────────────────────

@dataclass
class RetrievalResult:
    """A single retrieval hit."""
    chunk_text: str
    score: float
    source_doc: str
    chunk_index: int


# ── Retrieval Engine ──────────────────────────────────────────

class RetrievalEngine:
    """TF-IDF based retrieval over pre-chunked documents.

    Usage::

        engine = RetrievalEngine(top_k=5, similarity_threshold=0.3)
        engine.index(documents)
        results = engine.query("What is the annual leave policy?")
    """

    def __init__(
        self,
        top_k: int = 5,
        similarity_threshold: float = 0.3,
        max_features: int = 10_000,
    ) -> None:
        self.top_k = top_k
        self.similarity_threshold = similarity_threshold
        self.max_features = max_features

        self._vectorizer: TfidfVectorizer | None = None
        self._tfidf_matrix = None
        self._chunk_registry: list[tuple[str, int, str]] = []  # (source_doc, chunk_index, text)

    # ── Indexing ──────────────────────────────────────────────

    def index(self, documents: Sequence[Document]) -> int:
        """Build the TF-IDF index from a list of Documents.

        Returns the number of chunks indexed.
        """
        self._chunk_registry = []
        corpus: list[str] = []

        for doc in documents:
            if not doc.chunks:
                # Fall back to treating the entire content as a single chunk
                if doc.content.strip():
                    self._chunk_registry.append((doc.name, 0, doc.content))
                    corpus.append(doc.content)
                continue
            for chunk in doc.chunks:
                self._chunk_registry.append((doc.name, chunk.index, chunk.text))
                corpus.append(chunk.text)

        if not corpus:
            logger.warning("No chunks to index — retrieval will return empty results.")
            self._vectorizer = None
            self._tfidf_matrix = None
            return 0

        self._vectorizer = TfidfVectorizer(
            max_features=self.max_features,
            stop_words="english",
            ngram_range=(1, 2),
            sublinear_tf=True,
        )
        self._tfidf_matrix = self._vectorizer.fit_transform(corpus)

        logger.info("Indexed %d chunks from %d documents.", len(corpus), len(documents))
        return len(corpus)

    # ── Querying ──────────────────────────────────────────────

    def query(self, question: str, top_k: int | None = None) -> list[RetrievalResult]:
        """Return the most relevant chunks for *question*.

        Args:
            question: Natural-language query.
            top_k: Override the default top_k for this query.

        Returns:
            Ranked list of :class:`RetrievalResult`, highest score first.
        """
        if self._vectorizer is None or self._tfidf_matrix is None:
            logger.warning("Retrieval engine has no index — returning empty results.")
            return []

        k = top_k if top_k is not None else self.top_k
        query_vec = self._vectorizer.transform([question])
        similarities = cosine_similarity(query_vec, self._tfidf_matrix).flatten()

        # Get top-k indices sorted by descending score
        if k >= len(similarities):
            ranked_indices = np.argsort(similarities)[::-1]
        else:
            # partial sort is O(n) instead of O(n log n)
            top_indices = np.argpartition(similarities, -k)[-k:]
            ranked_indices = top_indices[np.argsort(similarities[top_indices])[::-1]]

        results: list[RetrievalResult] = []
        for idx in ranked_indices:
            score = float(similarities[idx])
            if score < self.similarity_threshold:
                continue
            source_doc, chunk_index, text = self._chunk_registry[idx]
            results.append(
                RetrievalResult(
                    chunk_text=text,
                    score=score,
                    source_doc=source_doc,
                    chunk_index=chunk_index,
                )
            )
            if len(results) >= k:
                break

        return results

    # ── Utilities ─────────────────────────────────────────────

    @property
    def num_chunks(self) -> int:
        """Number of indexed chunks."""
        return len(self._chunk_registry)

    def reset(self) -> None:
        """Clear the index."""
        self._vectorizer = None
        self._tfidf_matrix = None
        self._chunk_registry = []
