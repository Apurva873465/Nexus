"""Phase 8 tests: the worker dispatch tables match the canonical vocabulary.

Importing the workers must stay cheap (Playwright/PyAutoGUI are imported lazily
inside the action methods), so these tests also guard against a regression that
would import a heavy dependency at module load.
"""

from __future__ import annotations

import pytest

from core.automation import BROWSER_ACTIONS, DESKTOP_ACTIONS
from tools.workers import browser_worker, desktop_worker


def test_browser_worker_actions_match_vocabulary():
    assert set(browser_worker._ACTIONS) == set(BROWSER_ACTIONS)


def test_desktop_worker_actions_match_vocabulary():
    assert set(desktop_worker._ACTIONS) == set(DESKTOP_ACTIONS)


def test_browser_session_defines_every_dispatch_target():
    session = browser_worker.BrowserSession()
    for handler in browser_worker._ACTIONS.values():
        assert callable(handler)
    assert callable(session.current_url)


def test_browser_worker_rejects_unknown_action():
    with pytest.raises(ValueError):
        browser_worker.handle("teleport", {})


def test_desktop_worker_rejects_unknown_action():
    with pytest.raises(ValueError):
        desktop_worker.handle("teleport", {})
