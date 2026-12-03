"""Storyboard and scene planning for automated video creation (Phase 6, Step B).

Turns a script (or a raw topic) into an ordered list of scenes with narration,
a visual prompt and an estimated duration. Planning is deterministic and needs
no model call, so it is fast and reproducible; a script written by the agent
(or the user) can be passed straight in.
"""

from __future__ import annotations

import re

from .schemas import ScenePlan, Storyboard

DEFAULT_WORDS_PER_MINUTE = 150.0


def _sentences(script: str) -> list[str]:
    text = " ".join(script.split())
    if not text:
        return []
    parts = re.split(r"(?<=[.!?])\s+", text)
    return [p.strip() for p in parts if p.strip()]


def _paragraphs(script: str) -> list[str]:
    blocks = [b.strip() for b in re.split(r"\n\s*\n", script) if b.strip()]
    return blocks or ([script.strip()] if script.strip() else [])


def _visual_prompt(text: str, limit: int = 80) -> str:
    cleaned = re.sub(r"\s+", " ", text).strip()
    if len(cleaned) <= limit:
        return cleaned
    return cleaned[:limit].rsplit(" ", 1)[0] + "..."


def plan_scenes(
    script: str,
    *,
    max_scenes: int = 12,
    max_scene_seconds: float = 8.0,
    min_scene_seconds: float = 2.5,
    words_per_minute: float = DEFAULT_WORDS_PER_MINUTE,
) -> list[ScenePlan]:
    """Split *script* into scenes with narration, visuals and durations."""
    blocks = _paragraphs(script)
    target_words = max(8, int(words_per_minute * max_scene_seconds / 60))

    groups: list[str] = []
    current: list[str] = []
    current_words = 0
    for block in blocks:
        for sentence in _sentences(block) or [block]:
            word_count = len(sentence.split())
            if current and current_words + word_count > target_words:
                groups.append(" ".join(current))
                current = []
                current_words = 0
            current.append(sentence)
            current_words += word_count
        if current:
            groups.append(" ".join(current))
            current = []
            current_words = 0
    if not groups:
        groups = [script.strip()] if script.strip() else []

    if len(groups) > max_scenes:
        head = groups[: max_scenes - 1]
        tail = " ".join(groups[max_scenes - 1 :])
        groups = head + [tail]

    scenes: list[ScenePlan] = []
    for index, group in enumerate(groups):
        words = len(group.split())
        seconds = (words / words_per_minute) * 60 if words else min_scene_seconds
        seconds = max(min_scene_seconds, min(max_scene_seconds * 2, seconds))
        scenes.append(
            ScenePlan(
                index=index,
                narration=group,
                visual_prompt=_visual_prompt(group),
                duration=round(seconds, 2),
            )
        )
    return scenes


def build_storyboard(
    title: str,
    script: str,
    *,
    metadata: dict | None = None,
    **plan_kwargs: object,
) -> Storyboard:
    """Build a :class:`Storyboard` for *script*."""
    scenes = plan_scenes(script, **plan_kwargs)  # type: ignore[arg-type]
    return Storyboard(
        title=title,
        script=script,
        scenes=scenes,
        metadata=metadata or {},
    )
