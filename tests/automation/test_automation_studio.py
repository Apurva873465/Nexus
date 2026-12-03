"""Phase 8 tests: the automation studio bundle."""

from __future__ import annotations

import asyncio

from core.automation import FORBIDDEN_ACTIONS, AutomationStudio


def test_studio_status_reports_surfaces(studio):
    status = studio.status()
    assert status["enabled"] is True
    assert status["browser"]["available"] is True
    assert status["desktop"]["available"] is True
    assert set(status["forbidden_actions"]) == set(FORBIDDEN_ACTIONS)
    assert status["log"]["total"] == 0


def test_studio_history_after_actions(studio):
    asyncio.run(studio.browser.perform("navigate", {"url": "https://example.com"}))
    asyncio.run(studio.desktop.perform("position", {}))
    history = studio.history()
    assert [r["action"] for r in history] == ["navigate", "position"]
    assert {r["kind"] for r in history} == {"browser", "desktop"}


def test_studio_history_limit(studio):
    for _ in range(4):
        asyncio.run(studio.browser.perform("get_text", {"selector": "body"}))
    assert len(studio.history(2)) == 2


def test_studio_disabled_has_no_facades(tmp_path):
    studio = AutomationStudio.create(tmp_path, enabled=False)
    assert studio.browser is None
    assert studio.desktop is None
    status = studio.status()
    assert status["enabled"] is False
    assert status["browser"]["available"] is False
    assert status["desktop"]["available"] is False


def test_studio_close_is_noop(studio):
    assert asyncio.run(studio.close()) is None
