"""Tests for the skills HTTP API (list, detail, select, test, lifecycle)."""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from nexus_backend.config_manager import Settings
from nexus_backend.main import create_app

_RESEARCH_MD = """---
name: research
description: Research the workspace documents and summarise them.
version: 1.0.0
tags: [research, search]
requires_tools: [read_file]
permissions:
  tools: [read_file]
  filesystem: read
examples:
  - "Research the notes in projects"
---
# Research

1. Read the relevant documents.
2. Summarise the findings.
"""


@pytest.fixture
def client_factory(tmp_path):
    clients: list[TestClient] = []

    def _make():
        (tmp_path / "database").mkdir(parents=True, exist_ok=True)
        (tmp_path / "config").mkdir(parents=True, exist_ok=True)
        skill_dir = tmp_path / "skills" / "research"
        skill_dir.mkdir(parents=True, exist_ok=True)
        (skill_dir / "SKILL.md").write_text(_RESEARCH_MD, encoding="utf-8")
        settings = Settings(
            nexus_root=str(tmp_path),
            nexus_db_path=str(tmp_path / "database" / "nexus.sqlite3"),
            _env_file=None,
        )
        app = create_app(settings)
        client = TestClient(app)
        client.__enter__()
        clients.append(client)
        return client

    yield _make
    for client in clients:
        client.__exit__(None, None, None)


# --------------------------------------------------------------------------
# read
# --------------------------------------------------------------------------
def test_list_skills(client_factory):
    client = client_factory()
    response = client.get("/api/skills")
    assert response.status_code == 200
    skills = {s["id"]: s for s in response.json()}
    assert "research" in skills
    assert skills["research"]["validation"]["ok"] is True
    assert skills["research"]["permission_tools"] == ["read_file"]


def test_get_skill_detail(client_factory):
    client = client_factory()
    response = client.get("/api/skills/research")
    assert response.status_code == 200
    body = response.json()
    assert body["name"] == "research"
    assert "Summarise the findings" in body["instructions"]
    assert body["permissions"]["filesystem"] == "read"
    assert body["dependencies"][0]["name"] == "read_file"


def test_get_unknown_skill_returns_404(client_factory):
    client = client_factory()
    response = client.get("/api/skills/does-not-exist")
    assert response.status_code == 404
    assert response.json()["error"]["type"] == "skill_error"


def test_select_skills(client_factory):
    client = client_factory()
    response = client.get("/api/skills/select", params={"query": "Research the notes in projects"})
    assert response.status_code == 200
    matches = response.json()
    assert matches
    assert matches[0]["skill_id"] == "research"


def test_test_skill_endpoint(client_factory):
    client = client_factory()
    response = client.post("/api/skills/research/test")
    assert response.status_code == 200
    report = response.json()
    assert report["ok"] is True
    assert {c["name"] for c in report["checks"]} >= {"has_instructions", "dependencies"}


# --------------------------------------------------------------------------
# authoring / lifecycle (need confirm)
# --------------------------------------------------------------------------
def test_create_skill_requires_confirm(client_factory):
    client = client_factory()
    body = {"name": "My Notes", "description": "Note taking."}
    assert client.post("/api/skills", json=body).status_code == 428

    body["confirm"] = True
    response = client.post("/api/skills", json=body)
    assert response.status_code == 201
    assert response.json()["id"] == "my-notes"
    assert client.get("/api/skills/my-notes").status_code == 200


def test_remove_skill_requires_confirm(client_factory):
    client = client_factory()
    assert client.delete("/api/skills/research").status_code == 428

    response = client.delete("/api/skills/research", params={"confirm": "true"})
    assert response.status_code == 200
    assert response.json() == {"removed": True, "skill_id": "research"}
    assert client.get("/api/skills/research").status_code == 404


def test_install_skill_endpoint(client_factory, tmp_path):
    client = client_factory()
    source = tmp_path / "incoming" / "alpha"
    source.mkdir(parents=True, exist_ok=True)
    (source / "SKILL.md").write_text(
        "---\nname: alpha\ndescription: The alpha skill.\nversion: 1.0.0\n---\nDo alpha.\n",
        encoding="utf-8",
    )

    assert client.post("/api/skills/install", json={"source": str(source)}).status_code == 428
    response = client.post(
        "/api/skills/install", json={"source": str(source), "confirm": True}
    )
    assert response.status_code == 201
    assert response.json()["id"] == "alpha"
    assert "alpha" in {s["id"] for s in client.get("/api/skills").json()}
