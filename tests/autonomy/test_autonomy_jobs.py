"""Phase 13 tests: background jobs, the job store and the workflow scheduler."""

from __future__ import annotations

import asyncio

from core.autonomy.jobs import JobManager, JobStore
from core.autonomy.scheduler import ScheduleStore, WorkflowScheduler
from core.autonomy.schemas import JobRecord, JobStatus


# --------------------------------------------------------------------------
# job store
# --------------------------------------------------------------------------
def test_job_store_roundtrip(tmp_path):
    store = JobStore(tmp_path / "jobs.json")
    assert store.load() == []

    records = [JobRecord(id="a", kind="task", label="x", status=JobStatus.COMPLETED)]
    store.save(records)
    loaded = store.load()
    assert [r.id for r in loaded] == ["a"]
    assert loaded[0].status == JobStatus.COMPLETED


def test_job_store_ignores_corrupt_file(tmp_path):
    path = tmp_path / "jobs.json"
    path.write_text("not json", encoding="utf-8")
    assert JobStore(path).load() == []


# --------------------------------------------------------------------------
# job manager
# --------------------------------------------------------------------------
def test_job_manager_runs_to_completion(jobs: JobManager):
    async def scenario():
        async def factory(progress):
            progress("step 1")
            return {"value": 42}

        job = jobs.submit(factory, kind="task", label="demo")
        assert job.status in (JobStatus.QUEUED, JobStatus.RUNNING)
        return await jobs.wait(job.id)

    done = asyncio.run(scenario())
    assert done.status == JobStatus.COMPLETED
    assert done.result == {"value": 42}
    assert done.progress == ["step 1"]
    assert len(jobs.active()) == 0


def test_job_manager_captures_failure(jobs: JobManager):
    async def scenario():
        async def factory(progress):
            raise RuntimeError("boom")

        job = jobs.submit(factory, kind="task")
        return await jobs.wait(job.id)

    done = asyncio.run(scenario())
    assert done.status == JobStatus.FAILED
    assert done.error == "boom"


def test_job_manager_cancel(jobs: JobManager):
    async def scenario():
        started = asyncio.Event()

        async def factory(progress):
            started.set()
            await asyncio.sleep(30)
            return {}

        job = jobs.submit(factory, kind="task")
        await started.wait()
        assert jobs.cancel(job.id) is True
        return await jobs.wait(job.id)

    done = asyncio.run(scenario())
    assert done.status == JobStatus.CANCELLED


def test_job_manager_delete_terminal_only(jobs: JobManager):
    async def scenario():
        async def factory(progress):
            return {"ok": True}

        job = jobs.submit(factory, kind="task")
        await jobs.wait(job.id)
        assert jobs.delete(job.id) is True
        assert jobs.get(job.id) is None
        assert jobs.delete("ghost") is False

    asyncio.run(scenario())


# --------------------------------------------------------------------------
# scheduler
# --------------------------------------------------------------------------
def test_scheduler_add_toggle_remove(scheduler):
    entry = scheduler.add("research-report", 60, label="r", first_delay_seconds=0)
    assert scheduler.get(entry.id) is entry
    assert entry.enabled is True
    assert scheduler.running is False

    assert scheduler.set_enabled(entry.id, False).enabled is False
    assert scheduler.set_enabled("ghost", True) is None

    assert scheduler.remove(entry.id) is True
    assert scheduler.remove(entry.id) is False


def test_scheduler_tick_submits_due(scheduler, jobs: JobManager):
    entry = scheduler.add("research-report", 60, first_delay_seconds=0)

    async def scenario():
        await scheduler._tick()
        job = jobs.list()[0]
        return await jobs.wait(job.id)

    done = asyncio.run(scenario())
    assert entry.runs == 1
    assert entry.last_run_at is not None
    assert done.status == JobStatus.COMPLETED
    assert done.schedule_id == entry.id


def test_scheduler_start_stop(scheduler):
    async def scenario():
        await scheduler.start()
        assert scheduler.running is True
        await scheduler.stop()
        assert scheduler.running is False

    asyncio.run(scenario())


def test_scheduler_persists_entries(tmp_path, jobs: JobManager):
    store = ScheduleStore(tmp_path / "schedules.json")

    async def runner(workflow_id, progress):
        return {"workflow_id": workflow_id}

    scheduler = WorkflowScheduler(jobs, runner, store=store)
    scheduler.add("research-report", 30)
    reloaded = WorkflowScheduler(jobs, runner, store=store)
    assert [e.workflow_id for e in reloaded.list()] == ["research-report"]
