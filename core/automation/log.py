"""A bounded, in-memory log of automation actions (Phase 8).

Every browser/desktop action is recorded (with credentials redacted) so the
agent and the user can see what was done. The log is capped so it can never
grow without bound.
"""

from __future__ import annotations

import itertools
from collections import deque

from .schemas import ActionRecord


class AutomationLog:
    """An in-memory ring buffer of :class:`ActionRecord`s."""

    def __init__(self, max_records: int = 200) -> None:
        self._max = max(1, int(max_records))
        self._records: deque[ActionRecord] = deque(maxlen=self._max)
        self._counter = itertools.count(1)
        self._total = 0

    def next_id(self) -> str:
        """A stable, human-readable id for the next action."""
        return f"act-{next(self._counter)}"

    def record(self, record: ActionRecord) -> ActionRecord:
        self._records.append(record)
        self._total += 1
        return record

    def recent(self, limit: int | None = None) -> list[ActionRecord]:
        records = list(self._records)
        if limit is None:
            return records
        if limit <= 0:
            return []
        return records[-limit:]

    def clear(self) -> None:
        self._records.clear()

    def summary(self) -> dict:
        by_kind: dict[str, int] = {}
        failures = 0
        for record in self._records:
            by_kind[record.kind] = by_kind.get(record.kind, 0) + 1
            if not record.ok:
                failures += 1
        return {
            "total": self._total,
            "kept": len(self._records),
            "max": self._max,
            "failures": failures,
            "by_kind": by_kind,
            "last": self._records[-1].as_dict() if self._records else None,
        }
