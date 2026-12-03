"""Shared behaviour for the browser and desktop automation facades (Phase 8).

Both facades do the same three things around a worker request: refuse the
action if it is permanently blocked, classify its risk, then dispatch it to the
worker and record the (redacted) outcome in the automation log. The only
difference is which classifier they use.
"""

from __future__ import annotations

import logging
from typing import TYPE_CHECKING, Callable

from .errors import AutomationBlockedError
from .log import AutomationLog
from .safety import ensure_action_allowed, redact_params
from .schemas import ActionOutcome, ActionRecord, ActionRisk

if TYPE_CHECKING:  # pragma: no cover - typing only
    from ..execution.workers import PersistentWorker

Classifier = Callable[[str, dict], ActionRisk]


class AutomationFacade:
    """Common action dispatch for a browser or desktop worker."""

    kind: str = ""
    label: str = ""

    def __init__(
        self,
        worker: "PersistentWorker | None",
        *,
        log: AutomationLog,
        classifier: Classifier,
        logger: logging.Logger | None = None,
    ) -> None:
        self.worker = worker
        self.log = log
        self._classifier = classifier
        self.logger = logger or logging.getLogger(f"nexus.automation.{self.kind}")

    @property
    def available(self) -> bool:
        return self.worker is not None

    def classify(self, action: str, params: dict | None = None) -> ActionRisk:
        """Risk assessment for *action* (never raises)."""
        return self._classifier(action, params or {})

    async def perform(self, action: str, params: dict | None = None) -> ActionOutcome:
        """Dispatch one action, recording its outcome."""
        params = dict(params or {})
        record_id = self.log.next_id()

        try:
            ensure_action_allowed(action)
        except AutomationBlockedError as exc:
            return self._fail(record_id, action, params, str(exc), sensitive="blocked")

        risk = self.classify(action, params)

        if self.worker is None:
            return self._fail(
                record_id,
                action,
                params,
                f"{self.label} automation is not enabled on this Nexus install.",
            )

        try:
            result = await self.worker.request(action, params)
        except Exception as exc:  # noqa: BLE001 - worker failures surface as tool failures
            return self._fail(
                record_id,
                action,
                params,
                f"{self.label} action '{action}' failed: {exc}",
                sensitive=risk.sensitive,
            )

        summary = str(result.get("summary") or f"{self.label} action '{action}' completed.")
        self.log.record(
            ActionRecord(
                id=record_id,
                kind=self.kind,
                action=action,
                params=redact_params(params),
                ok=True,
                summary=summary,
                sensitive=risk.sensitive,
            )
        )
        return ActionOutcome.success(
            self.kind, action, summary, data=result, sensitive=risk.sensitive
        )

    def _fail(
        self,
        record_id: str,
        action: str,
        params: dict,
        error: str,
        *,
        sensitive: str | None = None,
    ) -> ActionOutcome:
        self.logger.debug("%s action '%s' failed: %s", self.kind, action, error)
        self.log.record(
            ActionRecord(
                id=record_id,
                kind=self.kind,
                action=action,
                params=redact_params(params),
                ok=False,
                error=error,
                sensitive=sensitive,
            )
        )
        return ActionOutcome.failure(self.kind, action, error, sensitive=sensitive)
