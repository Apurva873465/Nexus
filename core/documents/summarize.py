"""Extractive document summarisation (Phase 9).

A small, dependency-free summariser: split the text into sentences, score each
by the frequency of its (non-stop) words, then return the highest-scoring
sentences in their original order. No model download and no network — the
summary is always available.
"""

from __future__ import annotations

import re
from collections import Counter
from pathlib import Path

from .readers import read_document
from .schemas import DocumentExtract, SummaryResult

_STOPWORDS = {
    "the", "a", "an", "and", "or", "but", "if", "then", "of", "to", "in", "on",
    "at", "by", "for", "with", "as", "is", "are", "was", "were", "be", "been",
    "being", "it", "its", "this", "that", "these", "those", "from", "we", "you",
    "they", "he", "she", "i", "not", "no", "do", "does", "did", "so", "than",
    "which", "who", "whom", "will", "would", "can", "could", "should", "may",
    "might", "must", "has", "have", "had", "our", "their", "his", "her", "them",
}

_SENTENCE = re.compile(r"[.!?]+")
_WORD = re.compile(r"[A-Za-z0-9']+")


def _split_sentences(text: str) -> list[str]:
    sentences: list[str] = []
    for line in text.splitlines():
        line = line.strip()
        if not line:
            continue
        for part in _SENTENCE.split(line):
            part = part.strip()
            if len(part.split()) >= 3:
                sentences.append(part)
    return sentences


def _words(text: str) -> list[str]:
    return [w.lower() for w in _WORD.findall(text)]


def summarize_text(text: str, *, sentences: int = 5) -> tuple[str, list[str]]:
    """Return an extractive summary and the sentences it was built from."""
    units = _split_sentences(text)
    if not units:
        return "", []
    if len(units) <= sentences:
        return " ".join(units), units

    frequencies: Counter[str] = Counter()
    for word in _words(text):
        if word not in _STOPWORDS and len(word) > 2:
            frequencies[word] += 1
    if not frequencies:
        return " ".join(units[:sentences]), units[:sentences]

    peak = max(frequencies.values())
    scored: list[tuple[float, int, str]] = []
    for index, sentence in enumerate(units):
        words = [w for w in _words(sentence) if w not in _STOPWORDS and len(w) > 2]
        if not words:
            score = 0.0
        else:
            score = sum(frequencies[w] / peak for w in words) / len(words)
        scored.append((score, index, sentence))

    ranked = sorted(scored, key=lambda item: (-item[0], item[1]))[:sentences]
    chosen = sorted(ranked, key=lambda item: item[1])
    chosen_sentences = [sentence for _, _, sentence in chosen]
    return " ".join(chosen_sentences), chosen_sentences


def summarize_document(path: Path | str, *, sentences: int = 5) -> SummaryResult:
    """Summarise the document at *path*."""
    extract: DocumentExtract = read_document(path)
    summary, chosen = summarize_text(extract.text, sentences=max(1, sentences))
    return SummaryResult(
        path=str(path),
        summary=summary,
        word_count=len(summary.split()),
        source_word_count=len(extract.text.split()),
        sentences=chosen,
    )
