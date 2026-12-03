"""Phase 13 tests: automatic error diagnosis and test-and-repair cycles."""

from __future__ import annotations

import asyncio

import pytest

from core.autonomy.diagnostics import Diagnoser, RepairCycle


@pytest.mark.parametrize(
    "error, category",
    [
        ("ModuleNotFoundError: No module named 'requests'", "missing_dependency"),
        ("ImportError: cannot import name 'x'", "import_error"),
        ("SyntaxError: invalid syntax", "syntax_error"),
        ("TypeError: unsupported operand", "type_error"),
        ("KeyError: 'missing'", "key_error"),
        ("TimeoutError: timed out", "timeout"),
        ("FileNotFoundError: No such file or directory", "missing_file"),
        ("ConnectionError: Connection refused", "connection_error"),
        ("AssertionError: assert 1 == 2", "assertion_failure"),
    ],
)
def test_diagnose_known_categories(diagnoser: Diagnoser, error, category):
    diagnosis = diagnoser.diagnose(error)
    assert diagnosis.category == category
    assert diagnosis.suggested_fix
    assert diagnosis.confidence == 0.8


def test_diagnose_empty_and_unknown(diagnoser: Diagnoser):
    assert diagnoser.diagnose("").category == "unknown"

    unknown = diagnoser.diagnose("something inexplicable happened", context="run 7")
    assert unknown.category == "unknown"
    # Context is appended to the cause only for the unclassified bucket.
    assert "run 7" in unknown.likely_cause


def test_diagnose_records_evidence(diagnoser: Diagnoser):
    diagnosis = diagnoser.diagnose("Traceback\nValueError: bad value\n  more")
    assert diagnosis.category == "invalid_value"
    assert any("ValueError" in line for line in diagnosis.evidence)


# --------------------------------------------------------------------------
# repair cycle
# --------------------------------------------------------------------------
def test_repair_succeeds_first_attempt(repair: RepairCycle):
    async def action():
        return True, "all good"

    report = asyncio.run(repair.run(action))
    assert report.resolved is True
    assert len(report.attempts) == 1
    assert "attempt 1" in report.summary.lower()


def test_repair_recovers_after_fix(repair: RepairCycle):
    state = {"calls": 0}

    async def action():
        state["calls"] += 1
        if state["calls"] == 1:
            return False, "ModuleNotFoundError: No module named 'x'"
        return True, "fixed"

    async def fix(diagnosis):
        assert diagnosis.category == "missing_dependency"
        return True

    report = asyncio.run(repair.run(action, fix))
    assert report.resolved is True
    assert len(report.attempts) == 2
    assert report.attempts[0].ok is False
    assert report.attempts[0].diagnosis.category == "missing_dependency"


def test_repair_unresolved_after_max_attempts(repair: RepairCycle):
    async def action():
        return False, "ValueError: still broken"

    report = asyncio.run(repair.run(action))
    assert report.resolved is False
    assert len(report.attempts) == 3
    assert "Unresolved" in report.summary


def test_repair_records_events(repair: RepairCycle):
    events: list[str] = []

    async def action():
        return False, "TypeError: nope"

    asyncio.run(repair.run(action, on_event=events.append))
    assert any("failed" in event for event in events)
    assert any("Unresolved" in event for event in events)
