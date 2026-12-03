"""Task-completion verification.

Asks the model to judge, honestly, whether the goal was actually achieved given
the execution results. Falls back to a heuristic (output present ⇒ complete)
when the model cannot be parsed.
"""

from __future__ import annotations

import logging

from pydantic import BaseModel, Field

from ..llm.jsonx import extract_json
from ..llm.manager import ProviderManager
from ..llm.schemas import ChatMessage, ChatRequest
from ..planner.prompts import VERIFICATION_PROMPT


class VerificationResult(BaseModel):
    completed: bool = False
    summary: str = ""
    issues: list[str] = Field(default_factory=list)


class Verifier:
    """Judges whether an agent run achieved its goal."""

    def __init__(
        self,
        manager: ProviderManager,
        *,
        task: str = "reasoning",
        logger: logging.Logger | None = None,
        provider: str | None = None,
        model: str | None = None,
    ) -> None:
        self.manager = manager
        self.task = task
        self.logger = logger or logging.getLogger("nexus.agent.verifier")
        self.provider = provider
        self.model = model

    async def verify(
        self, *, goal: str, plan_summary: str, results: str
    ) -> VerificationResult:
        prompt = (
            f"GOAL:\n{goal}\n\nPLAN:\n{plan_summary}\n\nRESULTS:\n{results or '(no results)'}"
        )
        response = await self.manager.chat(
            ChatRequest(
                messages=[
                    ChatMessage(role="system", content=VERIFICATION_PROMPT),
                    ChatMessage(role="user", content=prompt),
                ],
                provider=self.provider,
                model=self.model,
                task=self.task,
                temperature=0.0,
                max_tokens=400,
            )
        )
        data = extract_json(response.content or "")
        if not isinstance(data, dict):
            return VerificationResult(
                completed=bool(results.strip()),
                summary="",
                issues=[] if results.strip() else ["The model could not verify the result."],
            )
        return VerificationResult(
            completed=bool(data.get("completed", False)),
            summary=str(data.get("summary", "")),
            issues=[str(i) for i in (data.get("issues") or []) if i is not None],
        )
