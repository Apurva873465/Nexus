"""Phase 13 tests: the skill marketplace, the plugin loader and remote access."""

from __future__ import annotations

import pytest

from core.autonomy.marketplace import SkillMarketplace
from core.autonomy.plugins import PluginLoader
from core.autonomy.remote import RemoteAccess
from core.skills.errors import SkillError
from core.skills.loader import SKILL_FILENAME, SkillLoader
from core.tools.registry import ToolRegistry

_SKILL_MD = """---
name: demo
description: A demo skill.
version: 1.0.0
---
Do the demo thing.
"""

_PLUGIN_OK = """\
from core.tools.builtin import CalculatorTool


def register(registry):
    registry.register(CalculatorTool())
"""


@pytest.fixture
def marketplace(tmp_path) -> SkillMarketplace:
    catalog = tmp_path / "catalog"
    skill_dir = catalog / "demo"
    skill_dir.mkdir(parents=True)
    (skill_dir / SKILL_FILENAME).write_text(_SKILL_MD, encoding="utf-8")
    return SkillMarketplace(SkillLoader(tmp_path / "skills"), catalog)


# --------------------------------------------------------------------------
# marketplace
# --------------------------------------------------------------------------
def test_marketplace_catalog_search_install_remove(marketplace, tmp_path):
    entries = marketplace.catalog()
    assert [e.id for e in entries] == ["demo"]
    assert entries[0].installed is False
    assert [e.id for e in marketplace.search("demo")] == ["demo"]
    assert marketplace.search("nothing") == []

    entry = marketplace.install("demo")
    assert entry.installed is True
    assert (tmp_path / "skills" / "demo" / SKILL_FILENAME).is_file()
    assert [e.id for e in marketplace.installed()] == ["demo"]
    assert marketplace.catalog()[0].installed is True

    assert marketplace.remove("demo") is True


def test_marketplace_install_unknown_raises(marketplace):
    with pytest.raises(SkillError):
        marketplace.install("ghost")


def test_marketplace_without_catalog_is_empty(tmp_path):
    marketplace = SkillMarketplace(SkillLoader(tmp_path / "skills"), None)
    assert marketplace.catalog() == []


# --------------------------------------------------------------------------
# plugins
# --------------------------------------------------------------------------
def test_plugin_discovery_without_loading(tmp_path):
    root = tmp_path / "plugins"
    (root / "pkg").mkdir(parents=True)
    (root / "pkg" / "plugin.py").write_text("def register(registry):\n    pass\n", encoding="utf-8")
    infos = PluginLoader(root).discover()
    assert [i.name for i in infos] == ["pkg"]
    assert all(i.loaded is False for i in infos)


def test_plugin_load_refused_when_disabled(tmp_path):
    root = tmp_path / "plugins"
    root.mkdir()
    (root / "plug.py").write_text(_PLUGIN_OK, encoding="utf-8")
    infos = PluginLoader(root, allow_code=False).load(ToolRegistry())
    assert infos[0].loaded is False
    assert infos[0].error


def test_plugin_load_enabled_registers_tools(tmp_path):
    root = tmp_path / "plugins"
    root.mkdir()
    (root / "plug.py").write_text(_PLUGIN_OK, encoding="utf-8")
    registry = ToolRegistry()
    infos = PluginLoader(root, allow_code=True).load(registry)
    assert infos[0].loaded is True
    assert registry.has("calculate")


def test_plugin_load_reports_broken(tmp_path):
    root = tmp_path / "plugins"
    root.mkdir()
    (root / "broken.py").write_text("raise ValueError('bad plugin')\n", encoding="utf-8")
    infos = PluginLoader(root, allow_code=True).load(ToolRegistry())
    assert infos[0].loaded is False
    assert "bad plugin" in infos[0].error


def test_plugin_loader_missing_dir(tmp_path):
    loader = PluginLoader(tmp_path / "nope")
    assert loader.discover() == []
    assert loader.load(ToolRegistry()) == []


# --------------------------------------------------------------------------
# remote access
# --------------------------------------------------------------------------
def test_remote_disabled_by_default():
    remote = RemoteAccess()
    status = remote.status()
    assert status.enabled is False
    assert "disabled" in status.note.lower()
    assert remote.verify_token(None) is True  # local mode requires no token


def test_remote_loopback_note():
    status = RemoteAccess(enabled=True, host="127.0.0.1", port=8000).status()
    assert status.token_required is False
    assert "loopback" in status.note.lower()


def test_remote_non_loopback_without_token():
    remote = RemoteAccess(enabled=True, host="0.0.0.0", port=8000)
    assert "token" in remote.status().note.lower()
    assert remote.verify_token("anything") is False


def test_remote_token_authentication():
    remote = RemoteAccess(enabled=True, host="0.0.0.0", port=8000, token="secret")
    assert remote.status().token_required is True
    assert remote.verify_token("secret") is True
    assert remote.verify_token("wrong") is False
    assert remote.verify_token(None) is False
