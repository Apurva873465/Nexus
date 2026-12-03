"""The planning engine.

Turns a natural-language request into a structured :class:`Plan` via three
LLM passes:

1. :meth:`TaskPlanner.understand` - restate the goal and surface constraints.
2. :meth:`TaskPlanner.classify`   - pick a task type / complexity / risk.
3. :meth:`TaskPlanner.decompose`  - split the goal into ordered steps.

:meth:`TaskPlanner.plan` runs all three. When the model returns something that
cannot be parsed, deterministic fallbacks keep the agent usable.
"""

from __future__ import annotations

import logging

from ..llm.jsonx import extract_json
from ..llm.manager import ProviderManager
from ..llm.schemas import ChatMessage, ChatRequest
from .prompts import (
    CLASSIFICATION_PROMPT,
    DECOMPOSITION_PROMPT,
    UNDERSTANDING_PROMPT,
)
from .schemas import (
    Plan,
    PlanStep,
    TaskClassification,
    TaskComplexity,
    TaskType,
    TaskUnderstanding,
)


class PlannerResult:
    """Bundle returned by :meth:`TaskPlanner.plan`."""

    __slots__ = ("understanding", "classification", "plan")

    def __init__(
        self,
        understanding: TaskUnderstanding,
        classification: TaskClassification,
        plan: Plan,
    ) -> None:
        self.understanding = understanding
        self.classification = classification
        self.plan = plan


class TaskPlanner:
    """LLM-backed task understanding, classification and decomposition."""

    def __init__(
        self,
        manager: ProviderManager,
        *,
        task: str = "reasoning",
        logger: logging.Logger | None = None,
        max_tokens: int = 900,
        provider: str | None = None,
        model: str | None = None,
    ) -> None:
        self.manager = manager
        self.task = task
        self.logger = logger or logging.getLogger("nexus.agent.planner")
        self.max_tokens = max_tokens
        self.provider = provider
        self.model = model

    # -- low level --------------------------------------------------------
    async def _chat_json(
        self,
        system: str,
        user: str,
        *,
        history: list[ChatMessage] | None = None,
        task: str | None = None,
        temperature: float = 0.1,
    ):
        messages = [ChatMessage(role="system", content=system)]
        if history:
            messages.extend(history)
        messages.append(ChatMessage(role="user", content=user))
        response = await self.manager.chat(
            ChatRequest(
                messages=messages,
                provider=self.provider,
                model=self.model,
                task=task or self.task,
                temperature=temperature,
                max_tokens=self.max_tokens,
            )
        )
        return extract_json(response.content or "")

    # -- passes -----------------------------------------------------------
    async def understand(
        self, request: str, *, history: list[ChatMessage] | None = None
    ) -> TaskUnderstanding:
        data = await self._chat_json(
            UNDERSTANDING_PROMPT,
            f"USER REQUEST:\n{request}",
            history=history,
        )
        if not isinstance(data, dict) or not data.get("goal"):
            return TaskUnderstanding(goal=request, requires_tools=True)
        return TaskUnderstanding(
            goal=str(data.get("goal", request)),
            constraints=_as_str_list(data.get("constraints")),
            assumptions=_as_str_list(data.get("assumptions")),
            ambiguities=_as_str_list(data.get("ambiguities")),
            requires_tools=bool(data.get("requires_tools", True)),
        )

    async def classify(self, understanding: TaskUnderstanding) -> TaskClassification:
        data = await self._chat_json(
            CLASSIFICATION_PROMPT,
            f"GOAL:\n{understanding.goal}",
        )
        if not isinstance(data, dict):
            return TaskClassification()
        return TaskClassification(
            task_type=_coerce_enum(TaskType, data.get("task_type"), TaskType.OTHER),
            complexity=_coerce_enum(
                TaskComplexity, data.get("complexity"), TaskComplexity.COMPOUND
            ),
            risk=str(data.get("risk", "low")),
            needs_planning=bool(data.get("needs_planning", True)),
            rationale=str(data.get("rationale", "")),
        )

    async def decompose(
        self,
        understanding: TaskUnderstanding,
        classification: TaskClassification,
        *,
        tools_block: str = "(no tools available)",
    ) -> Plan:
        user = (
            f"GOAL:\n{understanding.goal}\n\n"
            f"CONSTRAINTS: {understanding.constraints or 'none'}\n"
            f"COMPLEXITY: {classification.complexity.value}"
        )
        data = await self._chat_json(
            DECOMPOSITION_PROMPT.replace("{tools}", tools_block),
            user,
        )
        steps = _parse_steps(data)
        if not steps:
            steps = [
                PlanStep(
                    id="s1",
                    description=understanding.goal,
                    expected_output="The completed result for the goal.",
                )
            ]
        goal = str(data.get("goal")) if isinstance(data, dict) and data.get("goal") else understanding.goal
        notes = str(data.get("notes", "")) if isinstance(data, dict) else ""
        return Plan(goal=goal, steps=steps, notes=notes)

    # -- orchestration ----------------------------------------------------
    async def plan(
        self,
        request: str,
        *,
        history: list[ChatMessage] | None = None,
        tools_block: str = "(no tools available)",
    ) -> PlannerResult:
        understanding = await self.understand(request, history=history)
        classification = await self.classify(understanding)
        plan = await self.decompose(understanding, classification, tools_block=tools_block)
        self.logger.info(
            "Planned task: type=%s complexity=%s steps=%d",
            classification.task_type.value,
            classification.complexity.value,
            len(plan.steps),
        )
        return PlannerResult(understanding, classification, plan)


# -- parsing helpers ------------------------------------------------------
def _as_str_list(value) -> list[str]:
    if not value:
        return []
    if isinstance(value, str):
        return [value]
    if isinstance(value, list):
        return [str(item) for item in value if item is not None]
    return [str(value)]


def _coerce_enum(enum_cls, value, default):
    if value is None:
        return default
    try:
        return enum_cls(str(value).strip().lower())
    except ValueError:
        return default


def _parse_steps(data) -> list[PlanStep]:
    if not isinstance(data, dict):
        return []
    raw_steps = data.get("steps")
    if not isinstance(raw_steps, list):
        return []
    steps: list[PlanStep] = []
    for index, item in enumerate(raw_steps, start=1):
        if not isinstance(item, dict):
            continue
        description = str(item.get("description") or "").strip()
        if not description:
            continue
        steps.append(
            PlanStep(
                id=str(item.get("id") or f"s{index}"),
                description=description,
                expected_output=str(item.get("expected_output") or ""),
                suggested_tools=_as_str_list(item.get("suggested_tools")),
                depends_on=_as_str_list(item.get("depends_on")),
            )
        )
    return steps
