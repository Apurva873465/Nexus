"""Skills routes.

Exposes the universal skills engine to the desktop UI: list and inspect
skills, preview which skill the agent would select for a task, run a skill's
self-test, and create / install / update / remove skills.

Mutating operations (create, install, update, remove) require an explicit
``confirm: true`` in the request body because installing a skill may add
executable code (``tools.py``) to the workspace.
"""

from __future__ import annotations

from fastapi import APIRouter, HTTPException, Query, Request
from pydantic import BaseModel, Field

from core.agent.brain import Agent
from core.skills import (
    Skill,
    SkillLoader,
    SkillMatch,
    SkillSelector,
    SkillTestReport,
    resolve_dependencies,
)

router = APIRouter(prefix="/skills", tags=["skills"])


# -- request bodies -------------------------------------------------------
class CreateSkillRequest(BaseModel):
    name: str
    description: str
    author: str = "Nexus"
    version: str = "1.0.0"
    tags: list[str] = Field(default_factory=list)
    requires_tools: list[str] = Field(default_factory=list)
    instructions: str | None = None
    confirm: bool = False


class InstallSkillRequest(BaseModel):
    source: str
    overwrite: bool = False
    confirm: bool = False


class UpdateSkillRequest(BaseModel):
    source: str
    confirm: bool = False


# -- helpers --------------------------------------------------------------
def _loader(request: Request) -> SkillLoader:
    return request.app.state.skill_loader


def _agent(request: Request) -> Agent:
    return request.app.state.agent


def _require_confirm(confirm: bool, action: str) -> None:
    if not confirm:
        raise HTTPException(
            status_code=428,
            detail=f"'{action}' installs or removes files and requires confirm=true.",
        )


def _skill_payload(loader: SkillLoader, agent: Agent, skill: Skill) -> dict:
    """A skill summary enriched with validation and resolved dependencies."""
    tool_names = agent.registry.names()
    skill_ids = agent.skill_registry.ids()
    validation = loader.validate(skill, tool_names=tool_names, skill_ids=skill_ids)
    deps = resolve_dependencies(skill, tool_names=tool_names, skill_ids=skill_ids)
    return {
        **skill.summary().model_dump(),
        "validation": validation.model_dump(),
        "dependencies": [dep.model_dump(mode="json") for dep in deps],
    }


# -- read -----------------------------------------------------------------
@router.get("", response_model=list[dict])
async def list_skills(request: Request) -> list[dict]:
    """List every discovered skill with its validation and dependencies."""
    loader = _loader(request)
    agent = _agent(request)
    return [_skill_payload(loader, agent, skill) for skill in agent.skill_registry.all()]


@router.get("/select", response_model=list[SkillMatch])
async def select_skills(
    request: Request,
    query: str = Query(..., description="The task text to match skills against"),
    limit: int = Query(3, ge=1, le=10),
    min_score: float = Query(3.0, ge=0.0),
) -> list[SkillMatch]:
    """Preview which skills the agent would select for *query* (deterministic)."""
    selector = SkillSelector(_agent(request).skill_registry)
    return selector.select(query, limit=limit, min_score=min_score)


@router.get("/{skill_id}", response_model=dict)
async def get_skill(skill_id: str, request: Request) -> dict:
    """Get a single skill's metadata, instructions, permissions and checks."""
    loader = _loader(request)
    agent = _agent(request)
    skill = agent.skill_registry.get(skill_id)
    payload = _skill_payload(loader, agent, skill)
    payload["instructions"] = skill.instructions
    payload["permissions"] = skill.meta.permissions.model_dump(mode="json")
    payload["examples"] = list(skill.meta.examples)
    return payload


@router.post("/{skill_id}/test", response_model=SkillTestReport)
async def test_skill(skill_id: str, request: Request) -> SkillTestReport:
    """Run a skill's self-test (structure, version, dependencies, tool mapping)."""
    loader = _loader(request)
    agent = _agent(request)
    skill = agent.skill_registry.get(skill_id)
    return loader.test(
        skill,
        tool_names=agent.registry.names(),
        skill_ids=agent.skill_registry.ids(),
    )


# -- authoring / lifecycle (require confirm) ------------------------------
@router.post("", response_model=dict, status_code=201)
async def create_skill(payload: CreateSkillRequest, request: Request) -> dict:
    """Scaffold a new custom skill under the skills tree."""
    _require_confirm(payload.confirm, "create")
    loader = _loader(request)
    agent = _agent(request)
    skill = loader.create(
        payload.name,
        description=payload.description,
        author=payload.author,
        version=payload.version,
        tags=payload.tags,
        requires_tools=payload.requires_tools,
        instructions=payload.instructions,
    )
    agent.reload_skills()
    return _skill_payload(loader, agent, agent.skill_registry.get(skill.id))


@router.post("/install", response_model=dict, status_code=201)
async def install_skill(payload: InstallSkillRequest, request: Request) -> dict:
    """Install a skill from a local source directory."""
    _require_confirm(payload.confirm, "install")
    loader = _loader(request)
    agent = _agent(request)
    skill = loader.install(payload.source, overwrite=payload.overwrite)
    agent.reload_skills()
    return _skill_payload(loader, agent, agent.skill_registry.get(skill.id))


@router.post("/{skill_id}/update", response_model=dict)
async def update_skill(
    skill_id: str, payload: UpdateSkillRequest, request: Request
) -> dict:
    """Replace an installed skill with a newer version from a local source."""
    _require_confirm(payload.confirm, "update")
    loader = _loader(request)
    agent = _agent(request)
    skill = loader.update(skill_id, payload.source)
    agent.reload_skills()
    return _skill_payload(loader, agent, agent.skill_registry.get(skill.id))


@router.delete("/{skill_id}", response_model=dict)
async def remove_skill(
    skill_id: str,
    request: Request,
    confirm: bool = Query(False, description="Must be true to remove files"),
) -> dict:
    """Remove an installed skill from the skills tree."""
    _require_confirm(confirm, "remove")
    loader = _loader(request)
    agent = _agent(request)
    loader.remove(skill_id)
    agent.reload_skills()
    return {"removed": True, "skill_id": skill_id}
