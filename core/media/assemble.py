"""Automated video assembly (Phase 6, Step B).

:class:`VideoAssembler` turns a :class:`~core.media.schemas.Storyboard` into a
finished, rendered MP4: it acquires a visual per scene (supplied image or a
generated title card), narrates each scene (supplied audio or TTS), builds a
clip per scene, concatenates them, optionally mixes background music, generates
and burns captions, and exports to the requested profile.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

from .assets import AssetManager
from .operations import MediaEditor
from .ffmpeg import FFmpegClient, ProgressCallback
from .probe import probe
from .profiles import get_profile
from .schemas import Storyboard
from .subtitles import burn_subtitles, cues_from_text, write_srt
from .tts import TTSManager


@dataclass
class AssemblyResult:
    """The outcome of an automated video build."""

    ok: bool
    output: str
    duration: float | None = None
    scenes: int = 0
    subtitles: str | None = None
    stages: list[str] = field(default_factory=list)
    storyboard: Storyboard | None = None


class VideoAssembler:
    """Builds a rendered video from a storyboard."""

    def __init__(
        self,
        client: FFmpegClient,
        *,
        editor: MediaEditor | None = None,
        tts: TTSManager | None = None,
        assets: AssetManager | None = None,
        timeout: float = 1200.0,
    ) -> None:
        self.client = client
        self.editor = editor or MediaEditor(client)
        self.tts = tts
        self.assets = assets
        self.timeout = timeout

    async def build_scene_clip(
        self,
        image_path: Path,
        audio_path: Path | None,
        output_path: Path,
        *,
        duration: float,
        width: int,
        height: int,
        fps: int = 30,
    ) -> Path:
        """Render one scene: a still image held for *duration* (with audio)."""
        output_path.parent.mkdir(parents=True, exist_ok=True)
        vf = (
            f"scale={width}:{height}:force_original_aspect_ratio=decrease,"
            f"pad={width}:{height}:(ow-iw)/2:(oh-ih)/2,setsar=1,format=yuv420p"
        )
        args = ["-y", "-loop", "1", "-framerate", str(fps), "-i", str(image_path)]
        if audio_path is not None:
            args += ["-i", str(audio_path)]
        args += [
            "-vf",
            vf,
            "-c:v",
            "libx264",
            "-tune",
            "stillimage",
            "-pix_fmt",
            "yuv420p",
            "-r",
            str(fps),
        ]
        if audio_path is not None:
            args += ["-c:a", "aac", "-b:a", "128k", "-shortest"]
        args += ["-t", f"{duration:g}", str(output_path)]
        result = await self.client.run(args, timeout=self.timeout)
        if not result.ok:
            from .errors import FFmpegError

            raise FFmpegError(
                f"Scene build failed: {result.error}",
                command=" ".join(args),
                stderr=result.tail(),
            )
        return output_path

    async def build(
        self,
        storyboard: Storyboard,
        *,
        output_path: Path | str,
        work_dir: Path | str,
        profile: str = "youtube_shorts",
        width: int | None = None,
        height: int | None = None,
        fps: int | None = None,
        voice: str | None = None,
        music_path: Path | str | None = None,
        visual_style: str | None = None,
        burn_captions: bool = True,
        generate_visuals: bool = True,
        on_progress: ProgressCallback | None = None,
    ) -> AssemblyResult:
        """Assemble and render *storyboard* to *output_path*."""
        spec = get_profile(profile)
        w = width or spec.width
        h = height or spec.height
        frame_rate = fps or spec.fps
        output = Path(output_path)
        work = Path(work_dir)
        work.mkdir(parents=True, exist_ok=True)
        output.parent.mkdir(parents=True, exist_ok=True)
        if not storyboard.scenes:
            raise ValueError("storyboard has no scenes to render.")

        stages: list[str] = []
        scene_clips: list[Path] = []
        all_cues = []
        cursor = 0.0

        for scene in storyboard.scenes:
            # 1. visual
            if scene.image_path:
                image = Path(scene.image_path)
            elif generate_visuals and self.assets is not None:
                provider = self.assets.get()
                if visual_style and self.assets.has(visual_style):
                    candidate = self.assets.get(visual_style)
                    if candidate.available:
                        provider = candidate
                image = work / f"scene_{scene.index:03d}.png"
                await provider.generate_image(
                    scene.visual_prompt or scene.narration, image, width=w, height=h
                )
                stages.append(f"scene {scene.index}: generated visual")
            else:
                raise ValueError(
                    f"scene {scene.index} has no image and visual generation is disabled."
                )

            # 2. narration
            audio: Path | None = None
            if scene.audio_path:
                audio = Path(scene.audio_path)
            elif self.tts is not None and self.tts.available_providers():
                audio = work / f"scene_{scene.index:03d}.mp3"
                await self.tts.synthesize(scene.narration, audio, voice=voice)
                stages.append(f"scene {scene.index}: synthesised narration")

            duration = scene.duration
            if audio is not None:
                info = await probe(self.client, audio)
                if info.duration:
                    duration = round(info.duration, 3)

            clip = await self.build_scene_clip(
                image,
                audio,
                work / f"scene_{scene.index:03d}.mp4",
                duration=duration,
                width=w,
                height=h,
                fps=frame_rate,
            )
            scene_clips.append(clip)
            all_cues.extend(
                cues_from_text(scene.narration, start=cursor, total_duration=duration)
            )
            cursor += duration

        # 3. concatenate (a single scene is used directly; merge needs >= 2 clips)
        if len(scene_clips) == 1:
            working = scene_clips[0]
            stages.append("single scene")
        else:
            working = await self.editor.merge(
                scene_clips, work / "merged.mp4", width=w, height=h, fps=frame_rate
            )
            stages.append("merged scenes")

        # 4. background music
        if music_path is not None:
            working = await self.editor.add_background_music(
                working, work / "with_music.mp4", music_path=music_path
            )
            stages.append("mixed background music")

        # 5. captions + final export
        srt = write_srt(work / "captions.srt", all_cues)
        if burn_captions and all_cues:
            await burn_subtitles(
                self.client,
                working,
                output,
                srt,
                scale=(w, h),
                fps=frame_rate,
                crf=spec.crf,
            )
            stages.append("burned captions")
        else:
            await self.editor.convert(working, output, profile=spec)
            stages.append(f"exported profile {spec.name}")

        final_info = await probe(self.client, output)
        return AssemblyResult(
            ok=True,
            output=str(output),
            duration=final_info.duration,
            scenes=len(storyboard.scenes),
            subtitles=str(srt),
            stages=stages,
            storyboard=storyboard,
        )
