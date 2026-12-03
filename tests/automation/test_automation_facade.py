"""Phase 8 tests: the browser/desktop automation facades."""

from __future__ import annotations

import asyncio

from core.automation import AutomationLog
from core.automation.browser import BrowserAutomation
from core.automation.desktop import DesktopAutomation


def _browser(worker) -> BrowserAutomation:
    return BrowserAutomation(worker, log=AutomationLog())


def test_perform_dispatches_and_records(browser_worker):
    facade = _browser(browser_worker)
    outcome = asyncio.run(facade.perform("navigate", {"url": "https://example.com"}))
    assert outcome.ok
    assert outcome.summary == "navigate ok"
    assert outcome.kind == "browser"
    assert browser_worker.calls == [("navigate", {"url": "https://example.com"})]
    assert facade.log.summary()["total"] == 1


def test_perform_redacts_secrets_in_log(browser_worker):
    facade = _browser(browser_worker)
    asyncio.run(facade.perform("type", {"selector": "#pw", "password": "s3cret"}))
    record = facade.log.recent()[-1]
    assert record.params["selector"] == "#pw"
    assert record.params["password"] == "***redacted***"


def test_perform_blocks_forbidden_actions(browser_worker):
    facade = _browser(browser_worker)
    outcome = asyncio.run(facade.perform("bypass_captcha", {}))
    assert not outcome.ok
    assert outcome.sensitive == "blocked"
    assert browser_worker.calls == []
    assert facade.log.recent()[-1].ok is False


def test_perform_without_worker_fails_and_available_is_false():
    facade = BrowserAutomation(None, log=AutomationLog())
    assert facade.available is False
    outcome = asyncio.run(facade.perform("navigate", {"url": "https://x"}))
    assert not outcome.ok
    assert "not enabled" in outcome.error


def test_perform_worker_error_is_recorded(worker_factory):
    facade = _browser(worker_factory(fail=True))
    outcome = asyncio.run(facade.perform("click", {"selector": "#a"}))
    assert not outcome.ok
    assert "failed" in outcome.error
    assert facade.log.recent()[-1].ok is False


def test_desktop_facade_classifies_risk(desktop_worker):
    facade = DesktopAutomation(desktop_worker, log=AutomationLog())
    assert facade.classify("position").risky is False
    assert facade.classify("click").risky is True


def test_classify_does_not_raise_on_unknown_action(desktop_worker):
    facade = DesktopAutomation(desktop_worker, log=AutomationLog())
    assert facade.classify("teleport", {}).risky is False
