"""Corpus-local latent semantic vectors and reciprocal rank fusion."""

from collections import Counter

import numpy as np

from flowpilot.knowledge import Index, Passage, tokens


def normalize(rows: np.ndarray) -> np.ndarray:
    return rows / np.maximum(np.linalg.norm(rows, axis=-1, keepdims=True), 1e-10)


class VectorIndex:
    """Fit an in-memory TF-IDF/SVD projection once per small knowledge base."""

    def __init__(self, docs: list[Passage]):
        if not docs:
            raise ValueError("Empty corpus.")
        self.lexical = Index(docs)
        self.columns = {
            word: i for i, word in enumerate(sorted(self.lexical.frequency))
        }
        self.idf = np.array(
            [
                1 + np.log((1 + len(docs)) / (1 + self.lexical.frequency[t]))
                for t in self.columns
            ]
        )
        matrix = normalize(np.stack([self.encode(row) for row in self.lexical.rows]))
        _, _, vt = np.linalg.svd(matrix, full_matrices=False)
        self.projection = vt[: max(1, int(0.9 * len(docs)))].T
        self.vectors = normalize(matrix @ self.projection)

    def encode(self, counts: Counter) -> np.ndarray:
        row = np.zeros(len(self.columns))
        for token, count in counts.items():
            if token in self.columns:
                row[self.columns[token]] = 1 + np.log(count)
        return row * self.idf

    def retrieve(
        self, query: str, k: int = 3, *, mode: str = "hybrid"
    ) -> list[Passage]:
        if mode not in {"hybrid", "vector"}:
            raise ValueError("Unknown vector retrieval mode.")
        if k <= 0:
            return []
        raw = self.encode(Counter(tokens(query)))
        if not raw.any():
            return []
        projected = normalize(raw) @ self.projection
        similarities = self.vectors @ normalize(projected)
        dense = [
            self.lexical.docs[i]
            for i in np.argsort(-similarities, kind="stable")
            if similarities[i] >= 0.55 and np.linalg.norm(projected) >= 0.10
        ][: max(8, k)]
        if mode == "vector":
            return dense[:k]
        ranks = {}
        for ranking in (self.lexical.retrieve(query, max(8, k)), dense):
            for i, doc in enumerate(ranking, 1):
                ranks[doc] = ranks.get(doc, 0.0) + 1 / (60 + i)
        return sorted(ranks, key=ranks.get, reverse=True)[:k]
