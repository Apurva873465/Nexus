"""Relevance retrieval for the memory system (Phase 10).

Two offline scoring strategies, both dependency-free:

* **keyword** — token overlap between the query and a memory entry (text + tags),
  the default.
* **vector** — a deterministic hashing embedding of each entry compared with the
  query by cosine similarity. This is the "vector search when needed" seam from
  the roadmap: it needs no model download and produces stable, reproducible
  rankings, while leaving room to swap in a real embedder later.

``select_relevant`` ranks candidate entries with a small importance/recency
boost so the most useful memories surface first.
"""

from __future__ import annotations

import math
import re
from datetime import datetime, timezone

from .schemas import MemoryEntry, MemoryHit

_TOKEN_RE = re.compile(r"[a-z0-9]+")

STOPWORDS = frozenset(
    {
        "the", "a", "an", "and", "or", "but", "if", "then", "of", "to", "in",
        "on", "at", "for", "with", "by", "as", "is", "are", "was", "were",
        "be", "been", "being", "it", "its", "this", "that", "these", "those",
        "i", "you", "we", "they", "he", "she", "them", "his", "her", "our",
        "my", "me", "us", "do", "does", "did", "so", "not", "no", "yes", "can",
        "will", "would", "should", "could", "have", "has", "had", "from", "into",
        "about", "over", "up", "out", "than", "too", "very", "just",
    }
)


def tokenize(text: str) -> list[str]:
    """Lower-case word tokens, dropping stopwords and single characters."""
    return [
        token
        for token in _TOKEN_RE.findall((text or "").lower())
        if len(token) > 1 and token not in STOPWORDS
    ]


def keyword_score(query_tokens: set[str], text: str, tags: list[str] | None = None) -> float:
    """Overlap score between the query tokens and an entry's text/tags."""
    if not query_tokens:
        return 0.0
    doc_tokens = set(tokenize(text))
    tag_tokens = {t.lower() for t in (tags or [])}
    overlap = query_tokens & doc_tokens
    tag_overlap = query_tokens & tag_tokens
    # Query-coverage (how much of the query the entry matches) dominates, with
    # a smaller bonus for exact tag matches.
    score = len(overlap) / math.sqrt(len(query_tokens))
    score += 0.5 * len(tag_overlap)
    return score


class HashingEmbedder:
    """Deterministic bag-of-words hashing embedder (no external model)."""

    def __init__(self, dim: int = 256) -> None:
        self.dim = dim

    def embed(self, text: str) -> list[float]:
        vector = [0.0] * self.dim
        for token in tokenize(text):
            vector[hash(token) % self.dim] += 1.0
        norm = math.sqrt(sum(v * v for v in vector))
        if norm:
            vector = [v / norm for v in vector]
        return vector


def cosine(a: list[float], b: list[float]) -> float:
    """Cosine similarity between two equal-length vectors."""
    if not a or not b or len(a) != len(b):
        return 0.0
    dot = sum(x * y for x, y in zip(a, b))
    na = math.sqrt(sum(x * x for x in a))
    nb = math.sqrt(sum(y * y for y in b))
    if na == 0 or nb == 0:
        return 0.0
    return dot / (na * nb)


def _recency_boost(updated_at: str, *, half_life_days: float = 14.0) -> float:
    """A small decay boost in [0, 1] for recently-updated entries."""
    raw = updated_at or ""
    try:
        stamp = datetime.fromisoformat(raw)
    except ValueError:
        return 0.0
    if stamp.tzinfo is None:
        stamp = stamp.replace(tzinfo=timezone.utc)
    age_days = max(0.0, (datetime.now(timezone.utc) - stamp).total_seconds() / 86400.0)
    return math.pow(0.5, age_days / half_life_days)


def select_relevant(
    entries: list[MemoryEntry],
    query: str,
    *,
    limit: int = 8,
    min_score: float = 0.0,
    method: str = "keyword",
    embedder: HashingEmbedder | None = None,
) -> list[MemoryHit]:
    """Rank *entries* against *query* and return the most relevant hits."""
    query = (query or "").strip()
    hits: list[MemoryHit] = []
    if method == "vector":
        embedder = embedder or HashingEmbedder()
        query_vector = embedder.embed(query)
        for entry in entries:
            base = cosine(query_vector, embedder.embed(f"{entry.text} {' '.join(entry.tags)}"))
            hits.append(MemoryHit(entry=entry, score=base))
    else:
        query_tokens = set(tokenize(query))
        for entry in entries:
            base = keyword_score(query_tokens, entry.text, entry.tags)
            hits.append(MemoryHit(entry=entry, score=base))

    for hit in hits:
        # Only boost entries that already match: importance and recency break
        # ties among relevant memories, they do not make an unrelated one match.
        if query and hit.score <= 0:
            continue
        hit.score += 0.25 * (hit.entry.importance - 0.5)
        hit.score += 0.15 * _recency_boost(hit.entry.updated_at)
        hit.score = round(hit.score, 6)

    # When there is no query we still return entries (useful for "show memory").
    if not query:
        ordered = sorted(hits, key=lambda h: (h.entry.updated_at, h.score), reverse=True)
        return ordered[: max(1, limit)]

    filtered = [h for h in hits if h.score > min_score]
    filtered.sort(key=lambda h: h.score, reverse=True)
    return filtered[: max(1, limit)]
