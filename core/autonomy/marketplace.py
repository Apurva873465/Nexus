"""Advanced skill marketplace (Phase 13).

The marketplace browses a local *catalog* directory of packaged skills
(any sub-directory containing a ``SKILL.md``), lets callers search it, and
installs/removes skills through the existing :class:`~core.skills.loader.SkillLoader`.
"""

from __future__ import annotations

import logging
from pathlib import Path

from ..skills.errors import SkillError
from ..skills.loader import SKILL_FILENAME, SkillLoader
from .schemas import MarketplaceEntry


class SkillMarketplace:
    """Browse, search and install skills from a local catalog."""

    def __init__(
        self,
        loader: SkillLoader,
        catalog_dir: Path | str | None = None,
        *,
        logger: logging.Logger | None = None,
    ) -> None:
        self.loader = loader
        self.catalog_dir = Path(catalog_dir) if catalog_dir else None
        self.logger = logger or logging.getLogger("nexus.autonomy.marketplace")

    # -- catalog ----------------------------------------------------------
    def _catalog_entries(self) -> list[MarketplaceEntry]:
        entries: list[MarketplaceEntry] = []
        if self.catalog_dir is None or not self.catalog_dir.exists():
            return entries
        for md_file in sorted(self.catalog_dir.rglob(SKILL_FILENAME)):
            source = md_file.parent
            entries.append(self._entry_from_dir(source, source=str(source)))
        return entries

    def _installed_ids(self) -> set[str]:
        try:
            return set(self.loader.discover().ids())
        except Exception:  # noqa: BLE001 - discovery should never break a listing
            return set()

    def _entry_from_dir(self, directory: Path, *, source: str) -> MarketplaceEntry:
        name = directory.name
        description = ""
        version = ""
        md_file = directory / SKILL_FILENAME
        if md_file.is_file():
            try:
                from ..skills.parser import parse_skill_md

                meta, _ = parse_skill_md(md_file.read_text(encoding="utf-8"))
                name = meta.name or name
                description = meta.description
                version = meta.version
            except (OSError, SkillError):
                pass
        return MarketplaceEntry(
            id=directory.name, name=name, description=description, version=version, source=source
        )

    def catalog(self) -> list[MarketplaceEntry]:
        """List catalog skills, marking those already installed."""
        installed = self._installed_ids()
        entries = self._catalog_entries()
        for entry in entries:
            entry.installed = entry.id in installed
        return entries

    def installed(self) -> list[MarketplaceEntry]:
        """List skills currently installed under the skills root."""
        try:
            skills = self.loader.discover()
        except Exception:  # noqa: BLE001
            return []
        return [
            MarketplaceEntry(
                id=skill.id,
                name=skill.meta.name or skill.id,
                description=skill.meta.description,
                version=skill.meta.version,
                source=skill.path,
                installed=True,
            )
            for skill in skills.all()
        ]

    def search(self, query: str) -> list[MarketplaceEntry]:
        """Search the catalog by id/name/description substring."""
        needle = (query or "").strip().lower()
        entries = self.catalog()
        if not needle:
            return entries
        return [
            e
            for e in entries
            if needle in f"{e.id} {e.name} {e.description}".lower()
        ]

    def get(self, entry_id: str) -> MarketplaceEntry | None:
        for entry in self.catalog():
            if entry.id == entry_id:
                return entry
        return None

    # -- mutation ---------------------------------------------------------
    def install(self, entry_id: str, *, overwrite: bool = False) -> MarketplaceEntry:
        """Install a catalog skill by id."""
        entry = self.get(entry_id)
        if entry is None:
            raise SkillError(f"Skill '{entry_id}' not found in the catalog.", skill=entry_id)
        skill = self.loader.install(entry.source, overwrite=overwrite)
        self.logger.info("Marketplace installed skill '%s'.", skill.id)
        entry.installed = True
        entry.source = skill.path
        return entry

    def remove(self, skill_id: str) -> bool:
        """Remove an installed skill."""
        return self.loader.remove(skill_id)
