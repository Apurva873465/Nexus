"""Output verification for the document studio (Phase 9).

Confirms a produced file really is a valid document of its claimed format: it
exists, is non-empty, and can be re-opened by the format's own library. Used as
the last step of every create/convert workflow so a "done" answer is backed by
evidence.
"""

from __future__ import annotations

from pathlib import Path

from .errors import DocumentVerificationError
from .formats import format_from_path
from .readers import inspect_document
from .schemas import DocumentFormat, VerificationResult


def verify_document(path: Path | str) -> VerificationResult:
    """Verify the document at *path*; never raises for a bad file, reports it."""
    target = Path(path)
    problems: list[str] = []
    checks: list[str] = []

    try:
        fmt = format_from_path(target)
    except Exception as exc:  # noqa: BLE001 - unknown extension is a problem
        raise DocumentVerificationError(str(exc)) from exc

    if not target.exists():
        return VerificationResult(
            path=str(target), format=fmt, ok=False, problems=["file does not exist"]
        )
    checks.append("file exists")
    size = target.stat().st_size
    if size <= 0:
        problems.append("file is empty")
    else:
        checks.append(f"size {size} bytes")

    try:
        info = inspect_document(target)
        checks.append("format opens")
        if info.format is not fmt:
            problems.append(f"detected format {info.format.value} differs from {fmt.value}")
        if info.pages is not None and info.pages <= 0:
            problems.append("document has no pages")
        if info.slides is not None and info.slides <= 0:
            problems.append("presentation has no slides")
        if info.sheets is not None and info.sheets <= 0:
            problems.append("workbook has no sheets")
    except Exception as exc:  # noqa: BLE001 - any read failure = verification failure
        problems.append(f"could not open: {exc}")

    return VerificationResult(
        path=str(target),
        format=fmt,
        ok=not problems,
        size_bytes=size,
        checks=checks,
        problems=problems,
    )


def ensure_verified(path: Path | str) -> VerificationResult:
    """Verify *path* and raise :class:`DocumentVerificationError` if it fails."""
    result = verify_document(path)
    if not result.ok:
        detail = "; ".join(result.problems) or "unknown verification failure"
        raise DocumentVerificationError(f"Output verification failed for '{path}': {detail}")
    return result
