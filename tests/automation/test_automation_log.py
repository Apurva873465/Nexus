"""Phase 8 tests: the bounded automation action log."""

from __future__ import annotations

from core.automation import AutomationLog
from core.automation.schemas import ActionRecord


def _record(log: AutomationLog, *, kind: str = "browser", ok: bool = True) -> ActionRecord:
    return log.record(
        ActionRecord(
            id=log.next_id(),
            kind=kind,
            action="click",
            params={},
            ok=ok,
            summary="done" if ok else "",
            error=None if ok else "boom",
        )
    )


def test_ids_increment():
    log = AutomationLog()
    assert log.next_id() == "act-1"
    assert log.next_id() == "act-2"


def test_log_is_bounded_and_tracks_total():
    log = AutomationLog(max_records=3)
    for _ in range(5):
        _record(log)
    assert len(log.recent()) == 3
    summary = log.summary()
    assert summary["total"] == 5
    assert summary["kept"] == 3
    assert summary["max"] == 3


def test_recent_limit_and_clear():
    log = AutomationLog()
    for _ in range(4):
        _record(log)
    assert len(log.recent(2)) == 2
    assert log.recent(0) == []
    log.clear()
    assert log.recent() == []


def test_summary_counts_failures_by_kind():
    log = AutomationLog()
    _record(log, kind="browser", ok=True)
    _record(log, kind="desktop", ok=False)
    summary = log.summary()
    assert summary["failures"] == 1
    assert summary["by_kind"] == {"browser": 1, "desktop": 1}
    assert summary["last"]["ok"] is False


def test_empty_summary_has_no_last():
    assert AutomationLog().summary()["last"] is None
