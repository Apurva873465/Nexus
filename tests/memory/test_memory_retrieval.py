"""Phase 10 tests: relevance retrieval (keyword + vector) and scoring helpers."""

from __future__ import annotations

from core.memory import HashingEmbedder, MemoryEntry, cosine, keyword_score, select_relevant, tokenize


def test_tokenize_drops_stopwords_and_short_tokens():
    assert tokenize("The cat and a dog") == ["cat", "dog"]
    assert tokenize("") == []
    assert tokenize("D: drive caches") == ["drive", "caches"]


def test_keyword_score_overlap_and_miss():
    tokens = set(tokenize("caches live on drive"))
    assert keyword_score(tokens, "all caches live on the D drive") > 0
    assert keyword_score(tokens, "unrelated sentence") == 0.0
    # Tag matches contribute a bonus.
    assert keyword_score(tokens, "nothing in here", ["caches"]) > 0


def test_cosine_and_embedder_determinism():
    embedder = HashingEmbedder(dim=64)
    a = embedder.embed("persistent project memory")
    b = embedder.embed("persistent project memory")
    assert a == b
    assert abs(cosine(a, a) - 1.0) < 1e-9
    assert cosine(a, [0.0] * 64) == 0.0


def _entries() -> list[MemoryEntry]:
    return [
        MemoryEntry(id="1", project="p", text="All caches are stored on the D drive", tags=["storage"], importance=0.8),
        MemoryEntry(id="2", project="p", text="Phase 10 adds persistent memory", tags=["memory"]),
        MemoryEntry(id="3", project="p", text="The frontend is built in Phase 11", tags=["ui"]),
    ]


def test_select_relevant_keyword_ranks_best_match_first():
    hits = select_relevant(_entries(), "where are the caches stored", limit=3)
    assert hits and hits[0].entry.id == "1"
    assert hits[0].score > 0


def test_select_relevant_vector_returns_sorted_hits():
    hits = select_relevant(_entries(), "persistent memory phase", method="vector", limit=3)
    ids = [h.entry.id for h in hits]
    assert ids[0] == "2"
    assert hits == sorted(hits, key=lambda h: h.score, reverse=True)


def test_select_relevant_min_score_filters():
    hits = select_relevant(_entries(), "totally unrelated zzz", limit=3, min_score=0.05)
    assert hits == []


def test_select_relevant_empty_query_returns_recent():
    entries = _entries()
    hits = select_relevant(entries, "", limit=2)
    assert len(hits) == 2
