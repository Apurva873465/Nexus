"""Shared fixtures for the browser/desktop automation tests (Phase 8).

The real workers need Playwright/PyAutoGUI and live processes, so the tests use
a lightweight :class:`FakeWorker` that records the calls it receives. This keeps
the suite hermetic while still exercising the safety layer end to end.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from core.automation import AutomationStudio
from core.execution.runtime import ToolRuntime
from core.tools.base import ToolContext


class FakeWorker:
    """A stand-in for a PersistentWorker that records calls."""

    def __init__(self, *, fail: bool = False) -> None:
        self.calls: list[tuple[str, dict]] = []
        self.fail = fail

    async def request(self, action: str, params: dict) -> dict:
        self.calls.append((action, dict(params or {})))
        if self.fail:
            raise RuntimeError("worker exploded")
        return {"summary": f"{action} ok", "action": action, "params": dict(params or {})}


@pytest.fixture
def browser_worker() -> FakeWorker:
    return FakeWorker()


@pytest.fixture
def desktop_worker() -> FakeWorker:
    return FakeWorker()


@pytest.fixture
def worker_factory():
    """Return the FakeWorker class so tests can build failing workers."""
    return FakeWorker


@pytest.fixture
def studio(tmp_path: Path, browser_worker: FakeWorker, desktop_worker: FakeWorker) -> AutomationStudio:
    return AutomationStudio.create(
        tmp_path,
        browser_worker=browser_worker,
        desktop_worker=desktop_worker,
        max_history=5,
    )


@pytest.fixture
def automation_context(tmp_path: Path, studio: AutomationStudio):
    runtime = ToolRuntime(automation=studio)
    return ToolContext(
        workspace_root=tmp_path,
        run_id="automation-test",
        metadata={"runtime": runtime},
    )


@pytest.fixture
def failing_context(tmp_path: Path, worker_factory):
    studio = AutomationStudio.create(
        tmp_path,
        browser_worker=worker_factory(fail=True),
        desktop_worker=worker_factory(fail=True),
    )
    return ToolContext(
        workspace_root=tmp_path,
        metadata={"runtime": ToolRuntime(automation=studio)},
    )
