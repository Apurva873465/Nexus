"""The media studio bundle (Phase 6).

Bundles the media engine's long-lived objects — the FFmpeg client, the editor,
the render-job manager, the TTS registry and the asset-generation registry —
plus the automated assembler. The backend creates one per process and hands it
to media tools through ``context.metadata['runtime'].media``, mirroring how the
execution runtime is passed around.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass
from pathlib import Path

from .assemble import VideoAssembler
from .assets import (
    AssetManager,
    ComfyUIProvider,
    StickFigureProvider,
    TitleCardProvider,
    find_system_font,
)
from .capabilities import capability_names
from .ffmpeg import FFmpegClient
from .operations import MediaEditor
from .profiles import profile_names
from .render import RenderManager
from .tts import EdgeTTSProvider, TTSManager

logger = logging.getLogger("nexus.media")


@dataclass
class MediaStudio:
    """The media subsystem's shared services."""

    workspace_root: Path
    outputs_dir: Path
    client: FFmpegClient
    editor: MediaEditor
    render: RenderManager
    tts: TTSManager
    assets: AssetManager
    assembler: VideoAssembler

    @classmethod
    def create(
        cls,
        workspace_root: Path | str,
        *,
        comfyui_url: str = "",
        default_tts_voice: str = "",
        logger: logging.Logger | None = None,
    ) -> "MediaStudio":
        log = logger or logging.getLogger("nexus.media")
        root = Path(workspace_root)
        outputs = root / "outputs" / "videos"
        outputs.mkdir(parents=True, exist_ok=True)

        client = FFmpegClient()
        editor = MediaEditor(client, outputs_dir=outputs)
        render = RenderManager(logger=log.getChild("render"))

        tts = TTSManager(providers=[EdgeTTSProvider()])
        if default_tts_voice:
            provider = tts.get()
            if isinstance(provider, EdgeTTSProvider):
                provider.DEFAULT_VOICE = default_tts_voice

        assets = AssetManager([TitleCardProvider(client), StickFigureProvider(client)])
        if comfyui_url:
            assets.register(ComfyUIProvider(comfyui_url))
            assets.set_default("comfyui")

        assembler = VideoAssembler(client, editor=editor, tts=tts, assets=assets)
        return cls(
            workspace_root=root,
            outputs_dir=outputs,
            client=client,
            editor=editor,
            render=render,
            tts=tts,
            assets=assets,
            assembler=assembler,
        )

    @property
    def available(self) -> bool:
        return self.client.available

    def status(self) -> dict[str, object]:
        """Diagnostics for health checks and the media API."""
        return {
            "available": self.available,
            "ffmpeg": self.client.status(),
            "font": find_system_font(),
            "profiles": profile_names(),
            "capabilities": capability_names(),
            "tts": {
                "default": self.tts.default_provider,
                "providers": self.tts.list_providers(),
            },
            "assets": {
                "default": self.assets.default_provider,
                "providers": self.assets.list_providers(),
            },
            "renders": self.render.summary(),
        }

    async def close(self) -> None:
        await self.render.close()
        await self.tts.close()
