"""BM25 over bilingual Markdown passages with explicit topic anchors."""

import math
import os
import re
from collections import Counter
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path


@dataclass(frozen=True)
class Passage:
    source: str
    title: str
    terms: tuple[str, ...]
    text: str


def load(directory: Path) -> list[Passage]:
    docs = []
    for path in sorted(directory.glob("KB-*.md")):
        title, terms, *chunks = path.read_text(encoding="utf8").strip().split("\n\n")
        for chunk in chunks:
            docs.append(
                Passage(
                    path.stem,
                    title.removeprefix("# "),
                    tuple(terms.casefold().split()),
                    chunk,
                )
            )
    return docs


def tokens(text: str) -> list[str]:
    result = []
    for word in re.findall(r"[a-z0-9]+|[\u4e00-\u9fff]+", text.casefold()):
        if word.isascii():
            result.append(word)
        else:
            result.extend(word[i : i + 2] for i in range(len(word) - 1))
    return result


CORPUS = load(Path(__file__).with_name("kb"))


class Index:
    def __init__(self, docs: list[Passage]):
        self.docs = docs
        self.rows = [
            Counter(tokens(" ".join([d.title, *d.terms, d.text]))) for d in docs
        ]
        self.frequency = Counter(term for row in self.rows for term in row)
        self.mean_length = sum(row.total() for row in self.rows) / len(docs)

    def retrieve(self, query: str, k: int = 3) -> list[Passage]:
        if k <= 0:
            return []
        terms = set(tokens(query))
        scores = []
        for doc, row in zip(self.docs, self.rows, strict=True):
            # Avoid accepting incidental word overlap in instructions as evidence.
            if not any(t in terms if t.isascii() else t in query for t in doc.terms):
                continue
            norm = 1.2 * (0.25 + 0.75 * row.total() / self.mean_length)
            score = sum(
                math.log(
                    1
                    + (len(self.rows) - self.frequency[t] + 0.5)
                    / (self.frequency[t] + 0.5)
                )
                * row[t]
                * 2.2
                / (row[t] + norm)
                for t in sorted(terms & row.keys())
            )
            if score >= 0.8:
                scores.append((score, doc))
        return [doc for _, doc in sorted(scores, key=lambda x: -x[0])[:k]]


retrieve = Index(CORPUS).retrieve


@lru_cache(maxsize=1)
def _vectors():
    from flowpilot.vectors import VectorIndex

    return VectorIndex(CORPUS)


def search(query: str) -> str:
    mode = os.environ.get("FLOWPILOT_RETRIEVAL", "hybrid")
    docs = (
        retrieve(query, 1)
        if mode == "bm25"
        else _vectors().retrieve(query, 1, mode=mode)
    )
    return f"[{docs[0].source}] {docs[0].text}" if docs else ""
