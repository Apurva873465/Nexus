"""Deterministic skill selection.

Selecting a skill for a task must be predictable and cheap — it runs on every
agent turn. This selector scores each skill against the task text using a
weighted keyword overlap (name/tags weigh most, then examples, then the
description) plus a phrase bonus, and returns the best matches above a
threshold. No model call is involved, so results are reproducible and testable.
"""

from __future__ import annotations

import re
from collections.abc import Iterable

from .registry import SkillRegistry
from .schemas import Skill, SkillMatch

_TOKEN = re.compile(r"[a-z0-9]+")

_STOPWORDS = frozenset(
    """a an and the to of for in on at by with from into over under is are was were
    be been being do does did i you he she it we they me my your this that these
    those please can could would should will shall may might must use using
    write make create get give show tell me""".split()
)

_NAME_WEIGHT = 3.0
_TAG_WEIGHT = 3.0
_EXAMPLE_WEIGHT = 1.5
_DESCRIPTION_WEIGHT = 1.0
_PHRASE_BONUS = 5.0


def tokenize(text: str) -> list[str]:
    """Lowercase word tokens, dropping stopwords and 1-char tokens."""
    return [
        tok
        for tok in _TOKEN.findall(text.lower())
        if len(tok) > 1 and tok not in _STOPWORDS
    ]


class SkillSelector:
    """Scores and selects skills for a task description."""

    def __init__(self, registry: SkillRegistry) -> None:
        self.registry = registry

    # -- scoring ----------------------------------------------------------
    def score(self, skill: Skill, query_tokens: set[str], query_text: str) -> SkillMatch:
        matched: dict[str, float] = {}
        meta = skill.meta

        for token in tokenize(skill.id):
            if token in query_tokens:
                matched[token] = max(matched.get(token, 0.0), _NAME_WEIGHT)
        for token in tokenize(meta.name):
            if token in query_tokens:
                matched[token] = max(matched.get(token, 0.0), _NAME_WEIGHT)
        for tag in meta.tags:
            if tag.lower() in query_tokens:
                matched[tag.lower()] = max(matched.get(tag.lower(), 0.0), _TAG_WEIGHT)
        for example in meta.examples:
            for token in tokenize(example):
                if token in query_tokens:
                    matched[token] = max(matched.get(token, 0.0), _EXAMPLE_WEIGHT)
        for token in tokenize(meta.description):
            if token in query_tokens:
                matched.setdefault(token, _DESCRIPTION_WEIGHT)

        score = sum(matched.values())
        lowered = query_text.lower()
        if skill.id.lower() in lowered or meta.name.lower() in lowered:
            score += _PHRASE_BONUS

        reason = ""
        if matched:
            top = sorted(matched.items(), key=lambda kv: kv[1], reverse=True)[:5]
            reason = "matched: " + ", ".join(f"{name}({weight:g})" for name, weight in top)
        return SkillMatch(
            skill_id=skill.id,
            name=meta.name,
            score=round(score, 3),
            reason=reason,
            matched=sorted(matched),
        )

    # -- selection --------------------------------------------------------
    def select(
        self,
        query: str,
        *,
        limit: int = 3,
        min_score: float = 3.0,
        allowed_ids: Iterable[str] | None = None,
    ) -> list[SkillMatch]:
        """Return the best-matching skills for *query* above *min_score*."""
        tokens = set(tokenize(query))
        if not tokens:
            return []
        allow = set(allowed_ids) if allowed_ids is not None else None
        matches: list[SkillMatch] = []
        for skill in self.registry.all():
            if allow is not None and skill.id not in allow:
                continue
            match = self.score(skill, tokens, query)
            if match.score >= min_score:
                matches.append(match)
        matches.sort(key=lambda m: (-m.score, m.skill_id))
        return matches[:limit]
