"""Approval requests and history (Phase 5).

When the permission policy returns ``REQUIRE_APPROVAL`` for a risky tool call,
the :class:`ApprovalBroker` pauses the run, records the request, emits an event
so a client can react, and waits for a decision. Decisions can arrive from the
desktop UI (``POST /api/permissions/approvals/{id}``) or a direct API call; if
none arrives within the configured timeout the request *expires* and is denied
(fail-safe).

Approval history is persisted through an :class:`ApprovalHistory` sink. The
core stays storage-agnostic: the backend supplies a SQLite-backed sink.
"""

from __future__ import annotations

import asyncio
import inspect
import logging
import uuid
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from enum import Enum
from typing import Awaitable, Callable, Protocol, runtime_checkable

_SECRET_HINTS = ("key", "token", "secret", "password", "passwd", "credential", "auth")


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def redact_arguments(arguments: dict | None) -> dict:
    """Return a copy of *arguments* with obvious secret values masked.

    Credentials must not be stored in approval history or surfaced to clients.
    """
    if not arguments:
        return {}
    redacted: dict = {}
    for key, value in arguments.items():
        if any(hint in key.lower() for hint in _SECRET_HINTS):
            redacted[key] = "***redacted***"
        elif isinstance(value, dict):
            redacted[key] = redact_arguments(value)
        else:
            redacted[key] = value
    return redacted


async def _maybe_await(value) -> None:
    if inspect.isawaitable(value):
        await value


class ApprovalStatus(str, Enum):
    PENDING = "pending"
    APPROVED = "approved"
    DENIED = "denied"
    EXPIRED = "expired"


@dataclass
class ApprovalRecord:
    """A single approval request and how it was resolved."""

    id: str
    tool_name: str
    level: str
    reason: str = ""
    category: str = "general"
    arguments: dict = field(default_factory=dict)
    run_id: str | None = None
    status: ApprovalStatus = ApprovalStatus.PENDING
    created_at: str = field(default_factory=_now)
    resolved_at: str | None = None
    decided_by: str | None = None
    note: str | None = None

    def summary(self) -> dict:
        """Serialisable view for API responses (arguments redacted)."""
        data = asdict(self)
        data["status"] = self.status.value
        data["arguments"] = redact_arguments(self.arguments)
        return data


@dataclass
class ApprovalDecision:
    """The outcome of an approval request."""

    approved: bool
    status: ApprovalStatus
    reason: str = ""
    decided_by: str | None = None


@runtime_checkable
class ApprovalHistory(Protocol):
    """Persistence sink for approval records."""

    def record(self, record: ApprovalRecord) -> None: ...

    def update(self, record: ApprovalRecord) -> None: ...

    def list(
        self, *, limit: int = 50, status: ApprovalStatus | None = None
    ) -> list[ApprovalRecord]: ...


ApprovalEventSink = Callable[[ApprovalRecord], Awaitable[None] | None]


class ApprovalBroker:
    """Creates, tracks and resolves approval requests across a single loop."""

    def __init__(
        self,
        *,
        timeout: float = 120.0,
        history: ApprovalHistory | None = None,
        logger: logging.Logger | None = None,
    ) -> None:
        self.timeout = timeout
        self.history = history
        self.logger = logger or logging.getLogger("nexus.permissions.approvals")
        self._pending: dict[str, asyncio.Future[tuple[bool, str | None, str | None]]] = {}
        self._records: dict[str, ApprovalRecord] = {}

    # -- request ----------------------------------------------------------
    async def request(
        self,
        *,
        tool_name: str,
        level: str,
        reason: str,
        category: str = "general",
        arguments: dict | None = None,
        run_id: str | None = None,
        on_event: ApprovalEventSink | None = None,
    ) -> ApprovalDecision:
        """Create an approval request and wait for a decision (or timeout)."""
        record = ApprovalRecord(
            id=uuid.uuid4().hex,
            tool_name=tool_name,
            level=level,
            reason=reason,
            category=category,
            arguments=dict(arguments or {}),
            run_id=run_id,
        )
        loop = asyncio.get_running_loop()
        future: asyncio.Future[tuple[bool, str | None, str | None]] = loop.create_future()
        self._pending[record.id] = future
        self._records[record.id] = record
        self._persist(self.history.record if self.history else None, record)

        if on_event is not None:
            try:
                await _maybe_await(on_event(record))
            except Exception:  # noqa: BLE001 - an event sink must not break the run
                self.logger.exception("Approval event sink failed")

        try:
            approved, decided_by, note = await asyncio.wait_for(
                future, timeout=self.timeout
            )
        except (asyncio.TimeoutError, TimeoutError):
            record.status = ApprovalStatus.EXPIRED
            record.resolved_at = _now()
            record.note = f"No decision within {self.timeout:g}s."
            self._persist(self.history.update if self.history else None, record)
            self.logger.warning("Approval %s expired for '%s'", record.id, tool_name)
            return ApprovalDecision(
                approved=False, status=ApprovalStatus.EXPIRED, reason=record.note
            )
        finally:
            self._pending.pop(record.id, None)

        if approved:
            record.status = ApprovalStatus.APPROVED
        else:
            record.status = ApprovalStatus.DENIED
        record.resolved_at = _now()
        record.decided_by = decided_by
        record.note = note
        self._persist(self.history.update if self.history else None, record)
        return ApprovalDecision(
            approved=approved,
            status=record.status,
            reason=note or ("Approved." if approved else "Denied by user."),
            decided_by=decided_by,
        )

    # -- resolution -------------------------------------------------------
    def resolve(
        self,
        request_id: str,
        approved: bool,
        *,
        decided_by: str | None = "user",
        note: str | None = None,
    ) -> bool:
        """Resolve a pending request. Returns False if it is unknown/already done."""
        future = self._pending.get(request_id)
        if future is None or future.done():
            return False
        future.set_result((approved, decided_by, note))
        return True

    # -- introspection ----------------------------------------------------
    def pending(self) -> list[ApprovalRecord]:
        return [
            record
            for record in self._records.values()
            if record.id in self._pending and record.status is ApprovalStatus.PENDING
        ]

    def get(self, request_id: str) -> ApprovalRecord | None:
        return self._records.get(request_id)

    def history_records(
        self, *, limit: int = 50, status: ApprovalStatus | None = None
    ) -> list[ApprovalRecord]:
        if self.history is not None:
            return self.history.list(limit=limit, status=status)
        records = list(self._records.values())
        if status is not None:
            records = [r for r in records if r.status is status]
        return sorted(records, key=lambda r: r.created_at, reverse=True)[:limit]

    @staticmethod
    def _persist(func, record: ApprovalRecord) -> None:
        if func is None:
            return
        try:
            func(record)
        except Exception:  # noqa: BLE001 - persistence must not break approvals
            logging.getLogger("nexus.permissions.approvals").exception(
                "Failed to persist approval record %s", record.id
            )
