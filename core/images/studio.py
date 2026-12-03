"""The image studio bundle (Phase 7).

Bundles the image subsystem's long-lived objects — the Pillow engine, the
editor and the generation-provider registry — mirroring the Phase 6 media
studio. The backend creates one per process and hands it to image tools through
``context.metadata['runtime'].images``.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass
from pathlib import Path

from .capabilities import capability_names
from .engine import ImageEngine
from .operations import ImageEditor
from .profiles import profile_names
from .providers import ComfyUIProvider, ImageProviderManager, LocalCanvasProvider, find_system_font

logger = logging.getLogger("nexus.images")


@dataclass
class ImageStudio:
    """The image subsystem's shared services."""

    workspace_root: Path
    outputs_dir: Path
    engine: ImageEngine
    editor: ImageEditor
    providers: ImageProviderManager

    @classmethod
    def create(
        cls,
        workspace_root: Path | str,
        *,
        generation_url: str = "",
        default_provider: str = "",
        logger: logging.Logger | None = None,
    ) -> "ImageStudio":
        log = logger or logging.getLogger("nexus.images")
        root = Path(workspace_root)
        outputs = root / "outputs" / "images"
        outputs.mkdir(parents=True, exist_ok=True)

        engine = ImageEngine()
        editor = ImageEditor(engine, outputs_dir=outputs)

        providers = ImageProviderManager([LocalCanvasProvider()])
        if generation_url:
            providers.register(ComfyUIProvider(generation_url))
            providers.set_default(default_provider or "comfyui")
        elif default_provider:
            providers.set_default(default_provider)

        return cls(
            workspace_root=root,
            outputs_dir=outputs,
            engine=engine,
            editor=editor,
            providers=providers,
        )

    @property
    def available(self) -> bool:
        return self.engine.available

    def status(self) -> dict[str, object]:
        """Diagnostics for health checks and the image API."""
        return {
            "available": self.available,
            "engine": self.engine.status(),
            "font": find_system_font(),
            "profiles": profile_names(),
            "capabilities": capability_names(),
            "providers": {
                "default": self.providers.default_provider,
                "registered": self.providers.list_providers(),
            },
        }

    async def close(self) -> None:
        """Nothing to release: the image engine holds no external resources."""
        return None
