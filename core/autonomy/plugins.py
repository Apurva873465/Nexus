"""Optional plugin ecosystem (Phase 13).

Plugins are Python modules under a ``plugins/`` directory that expose a
``register(registry)`` function. Because a plugin is arbitrary code, loading is
**refused unless explicitly enabled** (``allow_code=True``); discovery is safe
and never imports anything.
"""

from __future__ import annotations

import importlib.util
import logging
import uuid
from pathlib import Path

from ..tools.registry import ToolRegistry
from .schemas import PluginInfo

PLUGIN_FILENAME = "plugin.py"


class PluginLoader:
    """Discover and (optionally) load tool plugins from disk."""

    def __init__(
        self,
        root: Path | str,
        *,
        allow_code: bool = False,
        logger: logging.Logger | None = None,
    ) -> None:
        self.root = Path(root)
        self.allow_code = allow_code
        self.logger = logger or logging.getLogger("nexus.autonomy.plugins")

    def _plugin_files(self) -> list[Path]:
        if not self.root.exists():
            return []
        files = {p.resolve() for p in self.root.rglob(PLUGIN_FILENAME)}
        files.update(p.resolve() for p in self.root.glob("*.py"))
        return sorted(files)

    def discover(self) -> list[PluginInfo]:
        """List available plugins without importing them."""
        return [
            PluginInfo(name=path.parent.name if path.name == PLUGIN_FILENAME else path.stem, path=str(path))
            for path in self._plugin_files()
        ]

    def load(self, registry: ToolRegistry) -> list[PluginInfo]:
        """Import each plugin and call ``register(registry)``.

        Returns one :class:`PluginInfo` per plugin. When ``allow_code`` is false
        every plugin is reported as not loaded (no code is executed).
        """
        infos: list[PluginInfo] = []
        for path in self._plugin_files():
            name = path.parent.name if path.name == PLUGIN_FILENAME else path.stem
            if not self.allow_code:
                infos.append(
                    PluginInfo(
                        name=name,
                        path=str(path),
                        loaded=False,
                        error="Plugin loading is disabled (set nexus_plugins_enabled=true).",
                    )
                )
                continue
            infos.append(self._load_one(name, path, registry))
        return infos

    def _load_one(self, name: str, path: Path, registry: ToolRegistry) -> PluginInfo:
        info = PluginInfo(name=name, path=str(path))
        try:
            module = self._import(path)
            register = getattr(module, "register", None)
            if not callable(register):
                raise TypeError("plugin must define register(registry)")
            register(registry)
            meta = getattr(module, "__plugin__", {}) or {}
            info.version = str(meta.get("version", ""))
            info.description = str(meta.get("description", ""))
            info.loaded = True
        except Exception as exc:  # noqa: BLE001 - a broken plugin must not crash startup
            self.logger.warning("Plugin '%s' failed to load: %s", name, exc)
            info.error = str(exc)
        return info

    # -- internals --------------------------------------------------------
    @staticmethod
    def _import(path: Path):
        spec = importlib.util.spec_from_file_location(
            f"nexus_plugin_{path.stem}_{uuid.uuid4().hex[:8]}", path
        )
        if spec is None or spec.loader is None:
            raise ImportError(f"Could not import plugin {path}")
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        return module
