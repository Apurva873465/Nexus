"""Reusable workflow templates and pipelines (Phase 13).

A :class:`WorkflowDefinition` is an ordered task pipeline made of role-tagged
steps. :class:`WorkflowRunner` executes a definition through a dispatcher,
honouring step dependencies, and returns a :class:`WorkflowRun`.
"""

from __future__ import annotations

import logging

from .bus import MessageBus
from .coordinator import Dispatcher
from .schemas import (
    AgentRole,
    SpecialistResult,
    WorkflowDefinition,
    WorkflowRun,
    WorkflowStep,
)
from .specialists import DEFAULT_SPECIALISTS, SpecialistRegistry

_D = AgentRole


def _default_templates() -> dict[str, WorkflowDefinition]:
    return {
        "research-report": WorkflowDefinition(
            id="research-report",
            name="Research report",
            description="Research a topic, then write a structured report.",
            tags=["research", "documents"],
            steps=[
                WorkflowStep(
                    id="research",
                    role=_D.RESEARCH,
                    instruction="Research the topic thoroughly and list key findings with sources.",
                ),
                WorkflowStep(
                    id="report",
                    role=_D.GENERAL,
                    instruction=(
                        "Using the research findings, write a clear, well-structured report "
                        "and save it as a document."
                    ),
                    depends_on=["research"],
                ),
            ],
        ),
        "code-and-test": WorkflowDefinition(
            id="code-and-test",
            name="Code and test",
            description="Implement a coding task, then test and repair it.",
            tags=["coding"],
            steps=[
                WorkflowStep(
                    id="implement",
                    role=_D.CODING,
                    instruction="Implement the requested code, complete and runnable.",
                ),
                WorkflowStep(
                    id="test",
                    role=_D.CODING,
                    instruction=(
                        "Write and run tests for the implementation from the previous step, "
                        "diagnose any failures and repair the code until it passes."
                    ),
                    depends_on=["implement"],
                ),
            ],
        ),
        "media-pipeline": WorkflowDefinition(
            id="media-pipeline",
            name="Media pipeline",
            description="Concept, asset production and assembly for a media task.",
            tags=["media"],
            steps=[
                WorkflowStep(
                    id="concept",
                    role=_D.MEDIA,
                    instruction="Plan the media concept and list the assets required.",
                ),
                WorkflowStep(
                    id="produce",
                    role=_D.MEDIA,
                    instruction="Produce the required media assets using the media tools.",
                    depends_on=["concept"],
                ),
                WorkflowStep(
                    id="assemble",
                    role=_D.GENERAL,
                    instruction="Assemble the assets into the final deliverable and verify it.",
                    depends_on=["produce"],
                ),
            ],
        ),
        "full-package": WorkflowDefinition(
            id="full-package",
            name="Full multi-agent package",
            description="Research, build, produce media and verify — the full pipeline.",
            tags=["multi-agent"],
            steps=[
                WorkflowStep(
                    id="research",
                    role=_D.RESEARCH,
                    instruction="Research the request and identify what must be built.",
                ),
                WorkflowStep(
                    id="build",
                    role=_D.CODING,
                    instruction="Build any code or scripts the task requires (depends on research).",
                    depends_on=["research"],
                ),
                WorkflowStep(
                    id="media",
                    role=_D.MEDIA,
                    instruction="Produce any media assets the task requires.",
                ),
                WorkflowStep(
                    id="verify",
                    role=_D.QUALITY,
                    instruction=(
                        "Review all produced work against the original goal and report whether "
                        "it is complete and correct."
                    ),
                    depends_on=["research", "build", "media"],
                ),
            ],
        ),
    }


class WorkflowLibrary:
    """A registry of workflow templates (built-in + user-defined)."""

    def __init__(self, templates: dict[str, WorkflowDefinition] | None = None) -> None:
        self._items: dict[str, WorkflowDefinition] = dict(templates or _default_templates())

    def list(self) -> list[WorkflowDefinition]:
        return list(self._items.values())

    def get(self, workflow_id: str) -> WorkflowDefinition | None:
        return self._items.get(workflow_id)

    def add(self, definition: WorkflowDefinition) -> WorkflowDefinition:
        self._items[definition.id] = definition
        return definition

    def remove(self, workflow_id: str) -> bool:
        return self._items.pop(workflow_id, None) is not None

    def search(self, query: str) -> list[WorkflowDefinition]:
        needle = (query or "").strip().lower()
        if not needle:
            return self.list()
        matches = []
        for definition in self._items.values():
            haystack = f"{definition.id} {definition.name} {definition.description} {' '.join(definition.tags)}"
            if needle in haystack.lower():
                matches.append(definition)
        return matches


class WorkflowRunner:
    """Execute :class:`WorkflowDefinition`s through a dispatcher."""

    def __init__(
        self,
        dispatcher: Dispatcher,
        *,
        specialists: SpecialistRegistry | None = None,
        library: WorkflowLibrary | None = None,
        bus: MessageBus | None = None,
        logger: logging.Logger | None = None,
    ) -> None:
        self.dispatcher = dispatcher
        self.specialists = specialists or SpecialistRegistry(DEFAULT_SPECIALISTS)
        self.library = library or WorkflowLibrary()
        self.bus = bus
        self.logger = logger or logging.getLogger("nexus.autonomy.workflows")

    async def run(self, workflow_id: str) -> WorkflowRun:
        definition = self.library.get(workflow_id)
        if definition is None:
            return WorkflowRun(
                workflow_id=workflow_id,
                status="failed",
                completed=False,
                issues=[f"Unknown workflow '{workflow_id}'."],
            )

        if self.bus is not None:
            self.bus.publish("workflow", "start", f"Running workflow '{definition.name}'.")

        results: dict[str, SpecialistResult] = {}
        order: list[str] = []
        pending = list(definition.steps)

        while pending:
            progressed = False
            for step in list(pending):
                if all(dep in results for dep in step.depends_on):
                    pending.remove(step)
                    result = await self._run_step(step)
                    results[step.id] = result
                    order.append(step.id)
                    progressed = True
            if not progressed:
                # Unresolvable dependency graph — run the remainder to avoid a hang.
                for step in pending:
                    result = await self._run_step(step)
                    results[step.id] = result
                    order.append(step.id)
                pending.clear()

        ordered = [results[step_id] for step_id in order]
        issues: list[str] = []
        for step_id, result in results.items():
            if result.error:
                issues.append(f"{step_id}: {result.error}")
            elif result.status not in ("completed", "partial"):
                issues.append(f"{step_id}: {result.status}")

        output = self._aggregate(definition, ordered)
        completed = not issues
        status = "completed" if completed else ("partial" if output else "failed")

        if self.bus is not None:
            self.bus.publish("workflow", "finish", f"Workflow '{definition.name}': {status}.")

        return WorkflowRun(
            workflow_id=workflow_id,
            status=status,
            steps=ordered,
            output=output,
            completed=completed,
            issues=issues,
        )

    async def _run_step(self, step: WorkflowStep) -> SpecialistResult:
        spec = self.specialists.get(step.role)
        if self.bus is not None:
            self.bus.publish("workflow", "step", f"{spec.name}: {step.instruction}")
        return await self.dispatcher.dispatch(spec, step.instruction)

    @staticmethod
    def _aggregate(definition: WorkflowDefinition, results: list[SpecialistResult]) -> str:
        blocks = [f"# Workflow: {definition.name}"]
        for result in results:
            body = result.output.strip() or result.error or "(no output)"
            blocks.append(f"## {result.role.value.title()} agent\n{body}")
        return "\n\n".join(blocks)
