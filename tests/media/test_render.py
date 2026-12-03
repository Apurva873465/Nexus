"""Phase 6: the render job manager (background encodes + progress)."""

from __future__ import annotations

import asyncio
from pathlib import Path

import pytest

from core.media import RenderManager, RenderStatus


def test_submit_and_wait_success(tmp_path) -> None:
    async def scenario() -> None:
        manager = RenderManager()
        seen: list[float] = []

        async def work(on_progress):
            await on_progress(5.0, 10.0)
            seen.append(1.0)
            return tmp_path / "out.mp4"

        job = manager.submit(work, label="encode", output=str(tmp_path / "out.mp4"), duration=10.0)
        assert job.status is RenderStatus.QUEUED
        finished = await manager.wait(job.id, timeout=5.0)
        assert finished.status is RenderStatus.DONE
        assert finished.progress == 1.0
        assert finished.duration_s is not None
        assert seen == [1.0]

    asyncio.run(scenario())


def test_failed_render_is_recorded(tmp_path) -> None:
    async def scenario() -> None:
        manager = RenderManager()

        async def work(on_progress):
            raise RuntimeError("boom")

        job = manager.submit(work, label="bad", output=str(tmp_path / "x.mp4"))
        finished = await manager.wait(job.id, timeout=5.0)
        assert finished.status is RenderStatus.FAILED
        assert "boom" in (finished.error or "")

    asyncio.run(scenario())


def test_cancel_running_job(tmp_path) -> None:
    async def scenario() -> None:
        manager = RenderManager()

        async def work(on_progress):
            await asyncio.sleep(10)
            return tmp_path / "x.mp4"

        job = manager.submit(work, label="slow", output=str(tmp_path / "x.mp4"))
        await asyncio.sleep(0.05)
        assert manager.cancel(job.id) is True
        assert manager.get(job.id).status is RenderStatus.CANCELLED

    asyncio.run(scenario())


def test_get_unknown_and_summary(tmp_path) -> None:
    manager = RenderManager()
    with pytest.raises(KeyError):
        manager.get("nope")
    assert manager.has("nope") is False
    assert manager.summary() == {}

    async def scenario() -> None:
        async def work(on_progress):
            return Path(tmp_path / "x.mp4")

        manager.submit(work, label="a", output="x.mp4")
        await asyncio.sleep(0.05)
        assert manager.summary().get("done") == 1
        assert manager.list(active_only=True) == []

    asyncio.run(scenario())
