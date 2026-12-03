"""Phase 13 tests: the :class:`AutonomyStudio` facade."""

from __future__ import annotations

import asyncio

from core.autonomy.studio import AutonomyStudio


def test_studio_status_shape(studio: AutonomyStudio):
    status = studio.status()
    assert len(status["specialists"]) == 5
    assert "research-report" in status["workflows"]
    assert status["jobs"] == 0
    assert status["active_jobs"] == 0
    assert status["schedules"] == 0
    assert status["scheduler_running"] is False
    assert status["remote"]["enabled"] is False


def test_studio_plan_and_coordinate(studio: AutonomyStudio):
    plan = studio.plan("Research X then code Y")
    assert [d["role"] for d in plan] == ["research", "coding"]

    result = asyncio.run(studio.coordinate("Research X"))
    assert result.completed is True
    assert result.goal == "Research X"


def test_studio_run_and_submit_workflow(studio: AutonomyStudio):
    run = asyncio.run(studio.run_workflow("research-report"))
    assert run["status"] == "completed"

    async def scenario():
        job = studio.submit_workflow("research-report", label="demo")
        return await studio.jobs.wait(job.id)

    done = asyncio.run(scenario())
    assert done.status.value == "completed"
    assert done.result["status"] == "completed"


def test_studio_submit_coordination_job(studio: AutonomyStudio):
    async def scenario():
        job = studio.submit_coordination("Research X")
        return await studio.jobs.wait(job.id)

    done = asyncio.run(scenario())
    assert done.status.value == "completed"
    assert done.kind == "coordination"


def test_studio_lifecycle(studio: AutonomyStudio):
    async def scenario():
        await studio.start()
        assert studio.scheduler.running is True
        await studio.stop()
        assert studio.scheduler.running is False

    asyncio.run(scenario())


def test_studio_load_plugins_refused_when_disabled(studio: AutonomyStudio, tmp_path):
    (tmp_path / "plugins" / "p.py").write_text(
        "def register(registry):\n    pass\n", encoding="utf-8"
    )
    infos = studio.load_plugins()
    assert infos and infos[0].loaded is False
