"""Tests for the agent HTTP API (tools, limits, run, stream, cancel)."""

from __future__ import annotations

import json

import pytest
from fastapi.testclient import TestClient

from core.agent.brain import Agent
from core.llm.schemas import ToolCall, ToolCallFunction
from nexus_backend.config_manager import Settings
from nexus_backend.main import create_app


def full_handler(chat_response):
    """Manager handler that drives a complete, tool-using agent run."""
    state = {"executor_calls": 0}

    def handler(request):
        system = request.messages[0].content
        if "Restate the user's request" in system:
            return chat_response(json.dumps({"goal": "Compute 6*7", "requires_tools": True}))
        if "task router" in system:
            return chat_response(
                json.dumps(
                    {"task_type": "action", "complexity": "simple", "needs_planning": True}
                )
            )
        if "decomposition engine" in system:
            return chat_response(
                json.dumps(
                    {
                        "goal": "Compute 6*7",
                        "steps": [
                            {
                                "id": "s1",
                                "description": "Multiply 6 and 7",
                                "expected_output": "42",
                                "suggested_tools": ["calculate"],
                            }
                        ],
                    }
                )
            )
        if "completion verifier" in system:
            return chat_response(
                json.dumps({"completed": True, "summary": "Done: 42", "issues": []})
            )
        state["executor_calls"] += 1
        if state["executor_calls"] == 1:
            return chat_response(
                tool_calls=[
                    ToolCall(
                        id="c1",
                        function=ToolCallFunction(
                            name="calculate", arguments='{"expression": "6*7"}'
                        ),
                    )
                ]
            )
        return chat_response(content="The answer is 42.")

    return handler


@pytest.fixture
def client_factory(tmp_path, scripted_manager):
    clients: list[TestClient] = []

    def _make(handler):
        (tmp_path / "database").mkdir(parents=True, exist_ok=True)
        (tmp_path / "config").mkdir(parents=True, exist_ok=True)
        settings = Settings(
            nexus_root=str(tmp_path),
            nexus_db_path=str(tmp_path / "database" / "nexus.sqlite3"),
            _env_file=None,
        )
        app = create_app(settings)
        app.state.agent = Agent(
            scripted_manager(handler=handler),
            workspace_root=tmp_path,
            logger=app.state.logger.getChild("test-agent"),
        )
        client = TestClient(app)
        client.__enter__()
        clients.append(client)
        return client

    yield _make
    for client in clients:
        client.__exit__(None, None, None)


def test_list_agent_tools(client_factory, chat_response):
    client = client_factory(full_handler(chat_response))
    response = client.get("/api/agent/tools")
    assert response.status_code == 200
    tools = {t["name"]: t for t in response.json()}
    assert {"calculate", "current_time", "list_files", "read_file"} <= set(tools)
    assert tools["read_file"]["permission_level"] == "LOW"
    assert tools["calculate"]["category"] == "compute"


def test_get_agent_limits(client_factory, chat_response):
    client = client_factory(full_handler(chat_response))
    response = client.get("/api/agent/limits")
    assert response.status_code == 200
    body = response.json()
    assert body["limits"]["max_steps"] == 8
    assert body["policy"]["policy"] == "DefaultPolicy"
    assert body["policy"]["auto_approve_max"] == "MODERATE"


def test_run_agent_endpoint(client_factory, chat_response):
    client = client_factory(full_handler(chat_response))
    response = client.post("/api/agent/run", json={"message": "What is 6*7?"})
    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "completed"
    assert body["output"] == "The answer is 42."
    assert body["tool_calls"] == 1
    assert body["completed"] is True
    assert body["steps"][0]["tool_calls"][0]["ok"] is True


def test_run_agent_validation_error(client_factory, chat_response):
    client = client_factory(full_handler(chat_response))
    response = client.post("/api/agent/run", json={})
    assert response.status_code == 422


def test_stream_agent_endpoint(client_factory, chat_response):
    client = client_factory(full_handler(chat_response))
    response = client.post("/api/agent/stream", json={"message": "What is 6*7?"})
    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/event-stream")

    events = [
        json.loads(line[len("data: ") :])
        for line in response.text.splitlines()
        if line.startswith("data: ")
    ]
    types = [e["type"] for e in events]
    assert "plan" in types
    assert "final" in types
    final = next(e for e in events if e["type"] == "final")
    assert final["data"]["status"] == "completed"


def test_cancel_unknown_run(client_factory, chat_response):
    client = client_factory(full_handler(chat_response))
    response = client.post("/api/agent/runs/does-not-exist/cancel")
    assert response.status_code == 200
    assert response.json() == {"run_id": "does-not-exist", "cancelled": False}
