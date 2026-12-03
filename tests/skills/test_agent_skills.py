"""Tests for skill integration in the agent brain (selection, scoping, injection)."""

from __future__ import annotations

import asyncio
import json

from core.agent.brain import Agent
from core.agent.schemas import AgentRequest, AgentStatus
from core.skills import SKILL_FILENAME, SkillLoader

_TOOLS_PY = '''\
from core.permissions.base import PermissionLevel
from core.tools.base import Tool, ToolResult


class EchoTool(Tool):
    name = "echo"
    description = "Echo text."
    parameters = {"type": "object", "properties": {"text": {"type": "string"}}}
    permission_level = PermissionLevel.SAFE
    category = "test"

    async def run(self, arguments, context):
        return ToolResult.success(str(arguments.get("text", "")))


def register(registry):
    registry.register(EchoTool())
'''


def run(coro):
    return asyncio.run(coro)


def direct_handler(chat_response, final="The answer is done."):
    """A manager handler that answers directly (no planning, no tool use)."""

    def handler(request):
        system = request.messages[0].content
        if "Restate the user's request" in system:
            return chat_response(json.dumps({"goal": "answer", "requires_tools": False}))
        if "task router" in system:
            return chat_response(
                json.dumps(
                    {"task_type": "chat", "complexity": "simple", "needs_planning": False}
                )
            )
        if "completion verifier" in system:
            return chat_response(
                json.dumps({"completed": True, "summary": "ok", "issues": []})
            )
        return chat_response(content=final)

    return handler


def build_research_loader(tmp_path) -> SkillLoader:
    loader = SkillLoader(tmp_path / "skills")
    loader.create(
        "research",
        description="Research the workspace documents and summarise them.",
        tags=["research"],
        requires_tools=["read_file"],
    )
    return loader


def write_echo_skill(tmp_path) -> SkillLoader:
    root = tmp_path / "skills"
    directory = root / "echoer"
    directory.mkdir(parents=True)
    (directory / SKILL_FILENAME).write_text(
        "---\n"
        "name: echoer\n"
        "description: The echoer skill echoes text.\n"
        "version: 1.0.0\n"
        "requires_tools: []\n"
        "provides_tools: [echo]\n"
        "permissions:\n"
        "  tools: [echo]\n"
        "---\n"
        "Echo the user's text back verbatim.\n",
        encoding="utf-8",
    )
    (directory / "tools.py").write_text(_TOOLS_PY, encoding="utf-8")
    return SkillLoader(root)


def executor_requests(manager):
    return [r for r in manager.requests if getattr(r, "tools", None)]


# --------------------------------------------------------------------------
# selection
# --------------------------------------------------------------------------
def test_agent_selects_matching_skill(tmp_path, scripted_manager, chat_response):
    loader = build_research_loader(tmp_path)
    agent = Agent(
        scripted_manager(handler=direct_handler(chat_response)),
        workspace_root=tmp_path,
        skill_loader=loader,
    )
    matches = agent.select_skills("Research the notes in projects")
    assert matches
    assert matches[0].skill_id == "research"


def test_agent_selects_nothing_for_unrelated_task(tmp_path, scripted_manager, chat_response):
    loader = build_research_loader(tmp_path)
    agent = Agent(
        scripted_manager(handler=direct_handler(chat_response)),
        workspace_root=tmp_path,
        skill_loader=loader,
    )
    assert agent.select_skills("unrelated gibberish") == []


# --------------------------------------------------------------------------
# tool scoping + instruction injection
# --------------------------------------------------------------------------
def test_agent_scopes_tools_and_injects_skill_instructions(
    tmp_path, scripted_manager, chat_response
):
    loader = build_research_loader(tmp_path)
    manager = scripted_manager(handler=direct_handler(chat_response))
    agent = Agent(manager, workspace_root=tmp_path, skill_loader=loader)

    result = run(agent.run(AgentRequest(message="Research the notes in projects")))

    calls = executor_requests(manager)
    assert calls, "the executor should have been called with tool schemas"
    tool_names = [t["function"]["name"] for t in calls[-1].tools]
    assert tool_names == ["read_file"]  # scoped down from the full tool set

    system_prompt = calls[-1].messages[0].content
    assert "## Skill: research" in system_prompt
    assert "ONLY call these tools" in system_prompt

    assert result.status is AgentStatus.COMPLETED
    assert [s.skill_id for s in result.skills] == ["research"]
    assert any(e.type == "skills" for e in result.events)


def test_agent_without_skill_uses_full_toolset(tmp_path, scripted_manager, chat_response):
    manager = scripted_manager(handler=direct_handler(chat_response))
    agent = Agent(manager, workspace_root=tmp_path)  # no skills configured

    result = run(agent.run(AgentRequest(message="just answer the question")))

    calls = executor_requests(manager)
    tool_names = sorted(t["function"]["name"] for t in calls[-1].tools)
    assert {"calculate", "current_time", "list_files", "read_file"} <= set(tool_names)
    assert result.skills == []
    assert not any(e.type == "skills" for e in result.events)


# --------------------------------------------------------------------------
# provided tools (executable skill code)
# --------------------------------------------------------------------------
def test_agent_warns_when_skill_code_disabled(tmp_path, scripted_manager, chat_response):
    loader = write_echo_skill(tmp_path)
    manager = scripted_manager(handler=direct_handler(chat_response))
    agent = Agent(
        manager, workspace_root=tmp_path, skill_loader=loader, allow_skill_code=False
    )

    result = run(agent.run(AgentRequest(message="echoer echo the text")))

    assert any(e.type == "warning" for e in result.events)
    calls = executor_requests(manager)
    # The provided tool is not available, so no tools are exposed.
    assert not calls  # registry ended up empty -> no tool schemas sent


def test_agent_loads_provided_tools_when_allowed(tmp_path, scripted_manager, chat_response):
    loader = write_echo_skill(tmp_path)
    manager = scripted_manager(handler=direct_handler(chat_response))
    agent = Agent(
        manager, workspace_root=tmp_path, skill_loader=loader, allow_skill_code=True
    )

    run(agent.run(AgentRequest(message="echoer echo the text")))

    calls = executor_requests(manager)
    assert calls
    tool_names = [t["function"]["name"] for t in calls[-1].tools]
    assert "echo" in tool_names


# --------------------------------------------------------------------------
# reload
# --------------------------------------------------------------------------
def test_reload_skills_picks_up_new_skill(tmp_path, scripted_manager, chat_response):
    loader = SkillLoader(tmp_path / "skills")
    agent = Agent(
        scripted_manager(handler=direct_handler(chat_response)),
        workspace_root=tmp_path,
        skill_loader=loader,
    )
    assert agent.select_skills("research the documents") == []

    loader.create("research", description="Research documents.", tags=["research"])
    agent.reload_skills()
    assert agent.select_skills("research the documents")[0].skill_id == "research"
