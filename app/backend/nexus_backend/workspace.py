"""Workspace path management for Nexus.

Encapsulates the project root and guarantees that all runtime data lives
inside it. Later phases use :meth:`Workspace.is_within_workspace` to enforce
filesystem restrictions.
"""

from __future__ import annotations

from pathlib import Path

OUTPUT_KINDS = ("videos", "images", "audio", "documents", "presentations", "code")

_REQUIRED_DIRS = (
    "app",
    "core",
    "skills",
    "skill_catalog",
    "plugins",
    "integrations",
    "tools",
    "projects",
    "outputs",
    "models",
    "database",
    "config",
    "logs",
    "backups",
    "tests",
    "docs",
)


class Workspace:
    """Owner of the on-disk project layout."""

    def __init__(self, root: Path | str) -> None:
        self.root = Path(root).resolve()

    # -- construction -----------------------------------------------------
    def ensure_structure(self) -> list[Path]:
        """Create any missing standard directories. Returns those created."""
        created: list[Path] = []
        targets = [self.root / name for name in _REQUIRED_DIRS]
        targets += [self.root / "outputs" / kind for kind in OUTPUT_KINDS]
        for target in targets:
            if not target.exists():
                target.mkdir(parents=True, exist_ok=True)
                created.append(target)
        return created

    # -- helpers ----------------------------------------------------------
    def path(self, *parts: str) -> Path:
        """Join parts onto the workspace root."""
        return self.root.joinpath(*parts)

    @property
    def logs_dir(self) -> Path:
        return self.root / "logs"

    @property
    def database_dir(self) -> Path:
        return self.root / "database"

    @property
    def config_dir(self) -> Path:
        return self.root / "config"

    @property
    def models_dir(self) -> Path:
        return self.root / "models"

    @property
    def projects_dir(self) -> Path:
        return self.root / "projects"

    @property
    def outputs_dir(self) -> Path:
        return self.root / "outputs"

    def output_dir(self, kind: str) -> Path:
        """Return (and create) an outputs sub-directory such as ``videos``."""
        if kind not in OUTPUT_KINDS:
            raise ValueError(
                f"Unknown output kind '{kind}'. Allowed: {list(OUTPUT_KINDS)}"
            )
        target = self.outputs_dir / kind
        target.mkdir(parents=True, exist_ok=True)
        return target

    def is_within_workspace(self, candidate: Path | str) -> bool:
        """True if *candidate* resolves to a path inside the workspace."""
        try:
            Path(candidate).resolve().relative_to(self.root)
            return True
        except (ValueError, OSError):
            return False

    def info(self) -> dict[str, object]:
        """Small summary used by health checks / diagnostics."""
        return {
            "root": str(self.root),
            "exists": self.root.exists(),
            "outputs": sorted(p.name for p in self.outputs_dir.glob("*") if p.is_dir())
            if self.outputs_dir.exists()
            else [],
        }
