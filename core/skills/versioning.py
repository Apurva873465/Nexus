"""Minimal Semantic Versioning helpers.

Nexus skills carry a ``version`` field. We implement just enough of SemVer
2.0.0 (parse, validate, compare) to support skill versioning and update
notifications without pulling in an extra dependency.
"""

from __future__ import annotations

import re

_SEMVER = re.compile(
    r"^(?P<major>\d+)\.(?P<minor>\d+)\.(?P<patch>\d+)"
    r"(?:-(?P<prerelease>[0-9A-Za-z.-]+))?"
    r"(?:\+(?P<build>[0-9A-Za-z.-]+))?$"
)


def parse_version(value: str) -> tuple[int, int, int, str | None, str | None]:
    """Parse *value* into ``(major, minor, patch, prerelease, build)``.

    Raises :class:`ValueError` if *value* is not a valid semantic version.
    """
    match = _SEMVER.match(str(value).strip())
    if not match:
        raise ValueError(f"Invalid semantic version: {value!r}")
    return (
        int(match.group("major")),
        int(match.group("minor")),
        int(match.group("patch")),
        match.group("prerelease"),
        match.group("build"),
    )


def is_valid_version(value: str) -> bool:
    """True if *value* is a valid semantic version string."""
    try:
        parse_version(value)
    except ValueError:
        return False
    return True


def _prerelease_key(prerelease: str | None) -> tuple:
    """Order prerelease identifiers per SemVer (None sorts higher than any)."""
    if prerelease is None:
        return (1,)
    parts: list[tuple[int, object]] = []
    for ident in prerelease.split("."):
        if ident.isdigit():
            parts.append((0, int(ident)))
        else:
            parts.append((1, ident))
    return (0, parts)


def compare_versions(left: str, right: str) -> int:
    """Compare two versions: ``-1`` if left < right, ``1`` if left > right, ``0`` equal."""
    lmaj, lmin, lpat, lpre, _ = parse_version(left)
    rmaj, rmin, rpat, rpre, _ = parse_version(right)
    if (lmaj, lmin, lpat) != (rmaj, rmin, rpat):
        return -1 if (lmaj, lmin, lpat) < (rmaj, rmin, rpat) else 1
    lkey, rkey = _prerelease_key(lpre), _prerelease_key(rpre)
    if lkey == rkey:
        return 0
    return -1 if lkey < rkey else 1
