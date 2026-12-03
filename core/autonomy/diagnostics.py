"""Automatic error diagnosis and test-and-repair cycles (Phase 13).

:class:`Diagnoser` classifies an error string into a category with a likely
cause and a suggested fix using a deterministic pattern table (no model call
required). :class:`RepairCycle` drives a bounded test → diagnose → repair loop
around a caller-supplied action, which is how automatic test-and-repair works.
"""

from __future__ import annotations

import logging
import re
from typing import Awaitable, Callable

from .schemas import Diagnosis, RepairAttempt, RepairReport

# (regex, category, likely cause, suggested fix)
_PATTERNS: list[tuple[str, str, str, str]] = [
    (
        r"ModuleNotFoundError|No module named",
        "missing_dependency",
        "A required Python package is not installed.",
        "Install the missing dependency (pip install <package>) and retry.",
    ),
    (
        r"ImportError|cannot import name",
        "import_error",
        "A module or symbol could not be imported (wrong name or path).",
        "Check the import path and exported names; fix typos or reinstall the package.",
    ),
    (
        r"SyntaxError|IndentationError",
        "syntax_error",
        "The code contains invalid Python syntax.",
        "Fix the reported line/indentation and re-run.",
    ),
    (
        r"NameError|UnboundLocalError",
        "name_error",
        "A variable or function is referenced before it is defined.",
        "Define or import the name before use; check for typos.",
    ),
    (
        r"TypeError",
        "type_error",
        "A value of an unexpected type was passed to an operation.",
        "Coerce or validate the argument types at the call site.",
    ),
    (
        r"KeyError",
        "key_error",
        "A dictionary key was not present.",
        "Use dict.get() with a default, or guard the key before access.",
    ),
    (
        r"IndexError",
        "index_error",
        "A sequence index was out of range.",
        "Check the sequence length before indexing (guard for empty sequences).",
    ),
    (
        r"AttributeError",
        "attribute_error",
        "An object lacks the referenced attribute/method.",
        "Verify the object type; use the correct attribute or guard with hasattr.",
    ),
    (
        r"FileNotFoundError|No such file or directory",
        "missing_file",
        "A required file or directory does not exist.",
        "Create the path or correct the location; verify working directory.",
    ),
    (
        r"PermissionError|Access is denied",
        "permission_error",
        "The operation lacks filesystem permission.",
        "Request approval or adjust the target path/permissions.",
    ),
    (
        r"TimeoutError|timed out|Timeout",
        "timeout",
        "An operation exceeded its allowed time.",
        "Increase the timeout or optimise/split the slow operation.",
    ),
    (
        r"ConnectionError|Connection refused|Max retries|connect",
        "connection_error",
        "A network service was unreachable or rejected the connection.",
        "Verify the endpoint/base URL and that the service is running, then retry.",
    ),
    (
        r"AssertionError|assert ",
        "assertion_failure",
        "A test assertion failed.",
        "Inspect the assertion's expected vs actual values and fix the code or test.",
    ),
    (
        r"JSONDecodeError|Expecting value",
        "bad_json",
        "A JSON payload could not be parsed.",
        "Validate the payload; guard parsing and handle malformed input.",
    ),
    (
        r"ValueError|ValidationError",
        "invalid_value",
        "A value was semantically invalid for the operation.",
        "Validate and normalise inputs before use.",
    ),
]

_DEFAULT = Diagnosis(
    category="unknown",
    summary="Unclassified failure.",
    likely_cause="No known signature matched the error output.",
    suggested_fix="Inspect the full output and reproduce the failure in isolation.",
    confidence=0.25,
)


class Diagnoser:
    """Classify error output into an actionable diagnosis."""

    def __init__(self, logger: logging.Logger | None = None) -> None:
        self.logger = logger or logging.getLogger("nexus.autonomy.diagnostics")

    def diagnose(self, error_text: str, *, context: str = "") -> Diagnosis:
        """Return a diagnosis for *error_text* (never raises)."""
        text = (error_text or "").strip()
        if not text:
            return _DEFAULT.model_copy(deep=True)

        evidence: list[str] = []
        for line in text.splitlines():
            stripped = line.strip()
            if stripped and ("Error" in stripped or "Exception" in stripped or "assert" in stripped):
                evidence.append(stripped[:200])
            if len(evidence) >= 3:
                break

        for pattern, category, cause, fix in _PATTERNS:
            if re.search(pattern, text):
                return Diagnosis(
                    category=category,
                    summary=f"Detected {category.replace('_', ' ')}.",
                    likely_cause=cause,
                    suggested_fix=fix,
                    confidence=0.8,
                    evidence=evidence,
                )

        diagnosis = _DEFAULT.model_copy(deep=True)
        diagnosis.evidence = evidence
        if context:
            diagnosis.likely_cause += f" (context: {context[:120]})"
        return diagnosis


# action() -> (ok, detail); repair(diagnosis) -> bool (True = attempted a fix)
Action = Callable[[], Awaitable[tuple[bool, str]]]
Repair = Callable[[Diagnosis], Awaitable[bool]]


class RepairCycle:
    """Run an action, diagnose failures and attempt bounded repairs."""

    def __init__(
        self,
        diagnoser: Diagnoser | None = None,
        *,
        max_attempts: int = 3,
        logger: logging.Logger | None = None,
    ) -> None:
        self.diagnoser = diagnoser or Diagnoser()
        self.max_attempts = max(1, int(max_attempts))
        self.logger = logger or logging.getLogger("nexus.autonomy.repair")

    async def run(
        self,
        action: Action,
        repair: Repair | None = None,
        *,
        on_event: Callable[[str], None] | None = None,
    ) -> RepairReport:
        """Execute *action*, repairing and retrying up to ``max_attempts`` times."""
        report = RepairReport()

        def note(message: str) -> None:
            if on_event is not None:
                on_event(message)

        for attempt in range(1, self.max_attempts + 1):
            ok, detail = await action()
            if ok:
                report.attempts.append(RepairAttempt(attempt=attempt, ok=True, detail=detail))
                report.resolved = True
                report.summary = f"Succeeded on attempt {attempt}."
                note(report.summary)
                return report

            diagnosis = self.diagnoser.diagnose(detail)
            report.attempts.append(
                RepairAttempt(attempt=attempt, ok=False, diagnosis=diagnosis, detail=detail)
            )
            note(f"Attempt {attempt} failed: {diagnosis.category} — {diagnosis.suggested_fix}")

            if repair is None:
                continue
            try:
                applied = await repair(diagnosis)
            except Exception as exc:  # noqa: BLE001 - a failed repair is not fatal
                self.logger.warning("Repair attempt raised: %s", exc)
                applied = False
            if not applied:
                note(f"Repair for {diagnosis.category} could not be applied.")

        report.resolved = False
        report.summary = f"Unresolved after {self.max_attempts} attempt(s)."
        note(report.summary)
        return report
