"""Phase 5 tests: the isolated execution engine and the process registry."""

from __future__ import annotations

import asyncio

import pytest

from core.execution.engine import ExecutionEngine
from core.execution.limits import RunnerLimits
from core.execution.processes import ProcessKind, ProcessRegistry, ProcessStatus
from core.tools.errors import ToolExecutionError


def run(coro):
    return asyncio.run(coro)


# --------------------------------------------------------------------------
# ExecutionEngine
# --------------------------------------------------------------------------
def test_run_python_captures_stdout(tmp_path):
    engine = ExecutionEngine(workspace_root=tmp_path)
    result = run(engine.run_python("print('hello-engine')"))
    assert result.ok
    assert result.exit_code == 0
    assert "hello-engine" in result.stdout


def test_run_python_captures_stderr(tmp_path):
    engine = ExecutionEngine(workspace_root=tmp_path)
    result = run(engine.run_python("import sys; print('out'); sys.stderr.write('boom')"))
    assert result.ok
    assert "boom" in result.stderr
    assert "[stderr]" in result.as_text()


def test_run_python_nonzero_exit(tmp_path):
    engine = ExecutionEngine(workspace_root=tmp_path)
    result = run(engine.run_python("import sys; sys.exit(3)"))
    assert not result.ok
    assert result.exit_code == 3
    assert "code 3" in (result.error or "")


def test_run_command_empty_raises(tmp_path):
    engine = ExecutionEngine(workspace_root=tmp_path)
    with pytest.raises(ToolExecutionError):
        run(engine.run_command("   "))


def test_run_python_empty_raises(tmp_path):
    engine = ExecutionEngine(workspace_root=tmp_path)
    with pytest.raises(ToolExecutionError):
        run(engine.run_python(""))


def test_run_python_timeout(tmp_path):
    engine = ExecutionEngine(workspace_root=tmp_path)
    result = run(engine.run_python("import time; time.sleep(5)", timeout=0.3))
    assert not result.ok
    assert result.timed_out
    assert "time limit" in (result.error or "")


def test_run_python_output_truncated(tmp_path):
    limits = RunnerLimits(max_output_bytes=20)
    engine = ExecutionEngine(workspace_root=tmp_path, limits=limits)
    result = run(engine.run_python("print('x' * 1000)"))
    assert result.truncated
    assert len(result.stdout) <= 20
    assert "[output truncated]" in result.as_text()


def test_engine_enforces_max_processes(tmp_path):
    limits = RunnerLimits(max_processes=0)
    engine = ExecutionEngine(workspace_root=tmp_path, limits=limits)
    with pytest.raises(ToolExecutionError):
        run(engine.run_command("echo hi"))
    with pytest.raises(ToolExecutionError):
        run(engine.spawn_worker("tools.workers.protocol"))


def test_engine_records_process_lifecycle(tmp_path):
    engine = ExecutionEngine(workspace_root=tmp_path)
    run(engine.run_python("print('ok')", run_id="run-42"))
    records = engine.processes.list(run_id="run-42")
    assert len(records) == 1
    assert records[0].kind is ProcessKind.PYTHON
    assert records[0].status is ProcessStatus.DONE
    assert records[0].exit_code == 0


# --------------------------------------------------------------------------
# ProcessRegistry
# --------------------------------------------------------------------------
class FakeHandle:
    def __init__(self) -> None:
        self.killed = False
        self.terminated = False
        self.returncode: int | None = None

    def kill(self) -> None:
        self.killed = True
        self.returncode = -9

    def terminate(self) -> None:
        self.terminated = True
        self.returncode = -15

    async def wait(self) -> int | None:
        return self.returncode


def test_registry_start_and_finish():
    registry = ProcessRegistry()
    record = registry.start(kind=ProcessKind.COMMAND, command="echo", run_id="r")
    assert registry.count_active() == 1
    assert registry.get(record.id) is record
    registry.finish(record.id, status=ProcessStatus.DONE, exit_code=0)
    assert registry.count_active() == 0
    assert record.status is ProcessStatus.DONE
    assert record.finished_at is not None


def test_registry_list_filters():
    registry = ProcessRegistry()
    a = registry.start(kind=ProcessKind.COMMAND, command="a", run_id="x")
    registry.start(kind=ProcessKind.PYTHON, command="b", run_id="y")
    registry.finish(a.id, status=ProcessStatus.DONE)
    assert len(registry.list(run_id="x")) == 1
    assert len(registry.list(active_only=True)) == 1
    assert registry.active()[0].run_id == "y"


def test_registry_terminate_running_process():
    async def scenario():
        registry = ProcessRegistry()
        handle = FakeHandle()
        record = registry.start(
            kind=ProcessKind.COMMAND, command="sleep", handle=handle
        )
        killed = await registry.terminate(record.id)
        return registry, record, handle, killed

    registry, record, handle, killed = run(scenario())
    assert killed and handle.killed
    assert record.status is ProcessStatus.CANCELLED
    assert registry.get(record.id).status is ProcessStatus.CANCELLED


def test_registry_terminate_unknown_or_finished():
    async def scenario():
        registry = ProcessRegistry()
        assert await registry.terminate("missing") is False
        record = registry.start(kind=ProcessKind.COMMAND, command="done")
        registry.finish(record.id, status=ProcessStatus.DONE)
        assert await registry.terminate(record.id) is False

    run(scenario())


def test_registry_terminate_run():
    async def scenario():
        registry = ProcessRegistry()
        x1 = registry.start(kind=ProcessKind.COMMAND, command="x1", run_id="x", handle=FakeHandle())
        x2 = registry.start(kind=ProcessKind.COMMAND, command="x2", run_id="x", handle=FakeHandle())
        y1 = registry.start(kind=ProcessKind.COMMAND, command="y1", run_id="y", handle=FakeHandle())
        killed = await registry.terminate_run("x")
        return registry, x1, x2, y1, killed

    registry, x1, x2, y1, killed = run(scenario())
    assert killed == 2
    assert x1.status is ProcessStatus.CANCELLED and x2.status is ProcessStatus.CANCELLED
    assert registry.get(y1.id).status is ProcessStatus.RUNNING


def test_registry_trims_history_but_keeps_active():
    registry = ProcessRegistry(max_history=2)
    active = registry.start(kind=ProcessKind.COMMAND, command="active", handle=FakeHandle())
    done = registry.start(kind=ProcessKind.COMMAND, command="done")
    registry.finish(done.id, status=ProcessStatus.DONE)
    registry.start(kind=ProcessKind.COMMAND, command="done2")
    registry.start(kind=ProcessKind.COMMAND, command="done3")
    assert registry.get(active.id) is not None
    assert len(registry.list()) <= 3


def test_tracked_process_summary():
    registry = ProcessRegistry()
    record = registry.start(kind=ProcessKind.BROWSER, command="worker:browser", pid=123)
    summary = record.summary()
    assert summary["kind"] == "browser"
    assert summary["status"] == "running"
    assert summary["pid"] == 123
    assert summary["duration_ms"] >= 0


def test_close_terminates_active(tmp_path):
    async def scenario():
        engine = ExecutionEngine(workspace_root=tmp_path)
        handle = FakeHandle()
        engine.processes.start(kind=ProcessKind.COMMAND, command="x", handle=handle)
        await engine.close()
        return handle

    handle = run(scenario())
    assert handle.killed
