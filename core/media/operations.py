"""High-level video/audio editing operations (Phase 6, Step A).

:class:`MediaEditor` wraps the FFmpeg client with the operations the agent and
the API expose: trim, merge, crop/resize, aspect conversion, audio
extraction/replacement/background music, compression, thumbnails, profile
exports and cross-fade transitions. Every method takes and returns
workspace-relative or absolute paths and reports progress for long encodes.
"""

from __future__ import annotations

from pathlib import Path

from .errors import FFmpegError, MediaError
from .ffmpeg import FFmpegClient, ProgressCallback
from .probe import probe
from .profiles import get_profile
from .schemas import ExportProfile


def _ensure_parent(path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)


class MediaEditor:
    """Applies single-purpose FFmpeg transforms."""

    def __init__(
        self,
        client: FFmpegClient,
        *,
        outputs_dir: Path | str | None = None,
        timeout: float = 900.0,
    ) -> None:
        self.client = client
        self.outputs_dir = Path(outputs_dir) if outputs_dir else None
        self.timeout = timeout

    # -- internals --------------------------------------------------------
    async def _execute(
        self,
        args: list[str],
        *,
        output: Path,
        duration: float | None,
        on_progress: ProgressCallback | None,
        timeout: float | None = None,
    ) -> Path:
        _ensure_parent(output)
        if on_progress is not None:
            result = await self.client.run_with_progress(
                args, duration=duration, on_progress=on_progress, timeout=timeout or self.timeout
            )
        else:
            result = await self.client.run(args, timeout=timeout or self.timeout)
        if not result.ok:
            raise FFmpegError(
                result.error or "FFmpeg operation failed.",
                command=" ".join(args),
                stderr=result.tail(),
            )
        if not output.exists():
            raise FFmpegError(
                "FFmpeg reported success but produced no output file.",
                command=" ".join(args),
                stderr=result.tail(1000),
            )
        return output

    @staticmethod
    def _resolve(inputs: list[Path | str]) -> list[Path]:
        paths = [Path(p) for p in inputs]
        missing = [str(p) for p in paths if not p.exists()]
        if missing:
            raise MediaError(f"Input file(s) not found: {', '.join(missing)}")
        return paths

    # -- trim -------------------------------------------------------------
    async def trim(
        self,
        input_path: Path | str,
        output_path: Path | str,
        *,
        start: float,
        end: float | None = None,
        duration: float | None = None,
        reencode: bool = True,
        on_progress: ProgressCallback | None = None,
    ) -> Path:
        """Cut ``[start, end)`` (or ``start`` for ``duration`` seconds)."""
        source = self._resolve([input_path])[0]
        target = Path(output_path)
        if start < 0:
            raise MediaError("'start' must be zero or greater.")
        if end is None and duration is None:
            raise MediaError("Provide either 'end' or 'duration'.")
        if end is not None and end <= start:
            raise MediaError("'end' must be greater than 'start'.")
        span = (end - start) if end is not None else float(duration)  # type: ignore[arg-type]
        args = ["-y", "-ss", f"{start:g}", "-i", str(source), "-t", f"{span:g}"]
        if reencode:
            args += [
                "-c:v",
                "libx264",
                "-crf",
                "21",
                "-preset",
                "medium",
                "-pix_fmt",
                "yuv420p",
                "-c:a",
                "aac",
                "-b:a",
                "128k",
                "-movflags",
                "+faststart",
            ]
        else:
            args += ["-c", "copy"]
        args.append(str(target))
        return await self._execute(
            args, output=target, duration=span, on_progress=on_progress
        )

    # -- merge ------------------------------------------------------------
    async def merge(
        self,
        inputs: list[Path | str],
        output_path: Path | str,
        *,
        width: int | None = None,
        height: int | None = None,
        fps: int = 30,
        on_progress: ProgressCallback | None = None,
    ) -> Path:
        """Concatenate clips (scaled/padded to a common size) in order."""
        paths = self._resolve(inputs)
        if len(paths) < 2:
            raise MediaError("merge requires at least two input files.")
        target = Path(output_path)
        infos = [await probe(self.client, p) for p in paths]
        base_size = (width, height) if width and height else (infos[0].resolution or (1080, 1920))
        w, h = base_size
        total = sum(info.duration or 0.0 for info in infos) or None

        args: list[str] = ["-y"]
        for path in paths:
            args += ["-i", str(path)]
        # append silent-audio lavfi inputs for clips without an audio stream
        silent_index: dict[int, int] = {}
        next_extra = len(paths)
        for i, info in enumerate(infos):
            if not info.has_audio:
                silent_index[i] = next_extra
                args += [
                    "-f",
                    "lavfi",
                    "-t",
                    f"{(info.duration or 5.0):g}",
                    "-i",
                    "anullsrc=channel_layout=stereo:sample_rate=44100",
                ]
                next_extra += 1

        parts: list[str] = []
        v_labels: list[str] = []
        a_labels: list[str] = []
        for i in range(len(paths)):
            parts.append(
                f"[{i}:v]scale={w}:{h}:force_original_aspect_ratio=decrease,"
                f"pad={w}:{h}:(ow-iw)/2:(oh-ih)/2,setsar=1,fps={fps},format=yuv420p[v{i}]"
            )
            v_labels.append(f"[v{i}]")
            audio_idx = i if infos[i].has_audio else silent_index[i]
            parts.append(
                f"[{audio_idx}:a]aresample=44100,aformat=sample_fmts=fltp:"
                f"channel_layouts=stereo[a{i}]"
            )
            a_labels.append(f"[a{i}]")
        parts.append(
            "".join(f"{v_labels[i]}{a_labels[i]}" for i in range(len(paths)))
            + f"concat=n={len(paths)}:v=1:a=1[v][a]"
        )
        filter_complex = ";".join(parts)
        args += [
            "-filter_complex",
            filter_complex,
            "-map",
            "[v]",
            "-map",
            "[a]",
            "-c:v",
            "libx264",
            "-crf",
            "21",
            "-preset",
            "medium",
            "-pix_fmt",
            "yuv420p",
            "-c:a",
            "aac",
            "-b:a",
            "128k",
            "-movflags",
            "+faststart",
            str(target),
        ]
        return await self._execute(args, output=target, duration=total, on_progress=on_progress)

    # -- crop / resize ----------------------------------------------------
    async def crop(
        self,
        input_path: Path | str,
        output_path: Path | str,
        *,
        x: int,
        y: int,
        width: int,
        height: int,
        on_progress: ProgressCallback | None = None,
    ) -> Path:
        source = self._resolve([input_path])[0]
        target = Path(output_path)
        if width <= 0 or height <= 0:
            raise MediaError("Crop width/height must be positive.")
        args = [
            "-y",
            "-i",
            str(source),
            "-vf",
            f"crop={width}:{height}:{x}:{y}",
            "-c:v",
            "libx264",
            "-crf",
            "21",
            "-preset",
            "medium",
            "-pix_fmt",
            "yuv420p",
            "-c:a",
            "copy",
            str(target),
        ]
        info = await probe(self.client, source)
        return await self._execute(args, output=target, duration=info.duration, on_progress=on_progress)

    async def resize(
        self,
        input_path: Path | str,
        output_path: Path | str,
        *,
        width: int,
        height: int,
        on_progress: ProgressCallback | None = None,
    ) -> Path:
        source = self._resolve([input_path])[0]
        target = Path(output_path)
        if width <= 0 or height <= 0:
            raise MediaError("Resize width/height must be positive.")
        args = [
            "-y",
            "-i",
            str(source),
            "-vf",
            f"scale={width}:{height}:flags=lanczos,setsar=1",
            "-c:v",
            "libx264",
            "-crf",
            "21",
            "-preset",
            "medium",
            "-pix_fmt",
            "yuv420p",
            "-c:a",
            "copy",
            str(target),
        ]
        info = await probe(self.client, source)
        return await self._execute(args, output=target, duration=info.duration, on_progress=on_progress)

    async def set_aspect(
        self,
        input_path: Path | str,
        output_path: Path | str,
        *,
        aspect: str,
        mode: str = "pad",
        background: str = "black",
        target_height: int = 1920,
        on_progress: ProgressCallback | None = None,
    ) -> Path:
        """Convert to an aspect ratio, padding (``pad``) or cropping (``crop``)."""
        source = self._resolve([input_path])[0]
        target = Path(output_path)
        try:
            num_s, den_s = aspect.split(":")
            num, den = int(num_s), int(den_s)
            if num <= 0 or den <= 0:
                raise ValueError
        except ValueError as exc:
            raise MediaError(f"Invalid aspect '{aspect}', expected e.g. '9:16'.") from exc
        height = int(target_height)
        width = int(round(height * num / den / 2) * 2)
        if mode == "pad":
            vf = (
                f"scale={width}:{height}:force_original_aspect_ratio=decrease,"
                f"pad={width}:{height}:(ow-iw)/2:(oh-ih)/2:{background},setsar=1"
            )
        elif mode == "crop":
            vf = (
                f"scale={width}:{height}:force_original_aspect_ratio=increase,"
                f"crop={width}:{height},setsar=1"
            )
        else:
            raise MediaError("mode must be 'pad' or 'crop'.")
        args = [
            "-y",
            "-i",
            str(source),
            "-vf",
            vf,
            "-c:v",
            "libx264",
            "-crf",
            "21",
            "-preset",
            "medium",
            "-pix_fmt",
            "yuv420p",
            "-c:a",
            "copy",
            str(target),
        ]
        info = await probe(self.client, source)
        return await self._execute(args, output=target, duration=info.duration, on_progress=on_progress)

    # -- audio ------------------------------------------------------------
    async def extract_audio(
        self,
        input_path: Path | str,
        output_path: Path | str,
        *,
        fmt: str = "mp3",
        bitrate: str = "192k",
    ) -> Path:
        source = self._resolve([input_path])[0]
        target = Path(output_path)
        codecs = {"mp3": "libmp3lame", "m4a": "aac", "aac": "aac", "wav": "pcm_s16le", "opus": "libopus"}
        codec = codecs.get(fmt.lower(), "libmp3lame")
        args = ["-y", "-i", str(source), "-vn", "-c:a", codec]
        if codec != "pcm_s16le":
            args += ["-b:a", bitrate]
        args.append(str(target))
        return await self._execute(args, output=target, duration=None, on_progress=None)

    async def replace_audio(
        self,
        input_path: Path | str,
        output_path: Path | str,
        *,
        audio_path: Path | str,
        on_progress: ProgressCallback | None = None,
    ) -> Path:
        source, audio = self._resolve([input_path, audio_path])
        target = Path(output_path)
        args = [
            "-y",
            "-i",
            str(source),
            "-i",
            str(audio),
            "-map",
            "0:v:0",
            "-map",
            "1:a:0",
            "-c:v",
            "copy",
            "-c:a",
            "aac",
            "-b:a",
            "192k",
            "-shortest",
            str(target),
        ]
        info = await probe(self.client, source)
        return await self._execute(args, output=target, duration=info.duration, on_progress=on_progress)

    async def add_background_music(
        self,
        input_path: Path | str,
        output_path: Path | str,
        *,
        music_path: Path | str,
        music_volume: float = 0.3,
        original_volume: float = 1.0,
        loop: bool = True,
        on_progress: ProgressCallback | None = None,
    ) -> Path:
        """Mix background music under the existing audio track."""
        source, music = self._resolve([input_path, music_path])
        target = Path(output_path)
        args = ["-y", "-i", str(source)]
        if loop:
            args += ["-stream_loop", "-1"]
        args += [
            "-i",
            str(music),
            "-filter_complex",
            (
                f"[0:a]volume={original_volume:g}[a0];"
                f"[1:a]volume={music_volume:g}[a1];"
                f"[a0][a1]amix=inputs=2:duration=first:dropout_transition=0[a]"
            ),
            "-map",
            "0:v:0",
            "-map",
            "[a]",
            "-c:v",
            "copy",
            "-c:a",
            "aac",
            "-b:a",
            "192k",
            "-shortest",
            str(target),
        ]
        info = await probe(self.client, source)
        return await self._execute(args, output=target, duration=info.duration, on_progress=on_progress)

    # -- audio cleanup ----------------------------------------------------
    async def clean_audio(
        self,
        input_path: Path | str,
        output_path: Path | str,
        *,
        denoise: bool = True,
        normalize: bool = True,
        highpass: int = 80,
        lowpass: int = 12000,
        target_loudness: float = -16.0,
        on_progress: ProgressCallback | None = None,
    ) -> Path:
        """Clean up a speech track: high/low-pass, denoise and loudness-normalise."""
        source = self._resolve([input_path])[0]
        target = Path(output_path)
        chain: list[str] = []
        if highpass:
            chain.append(f"highpass=f={int(highpass)}")
        if lowpass:
            chain.append(f"lowpass=f={int(lowpass)}")
        if denoise:
            chain.append("afftdn=nf=-25")
        if normalize:
            chain.append(f"loudnorm=I={target_loudness:g}:TP=-1.5:LRA=11")
        if not chain:
            raise MediaError("Enable at least one audio-cleanup step.")
        args = [
            "-y",
            "-i",
            str(source),
            "-vn",
            "-af",
            ",".join(chain),
            "-c:a",
            "aac",
            "-b:a",
            "192k",
            str(target),
        ]
        info = await probe(self.client, source)
        return await self._execute(args, output=target, duration=info.duration, on_progress=on_progress)

    # -- compress / thumbnail --------------------------------------------
    async def compress(
        self,
        input_path: Path | str,
        output_path: Path | str,
        *,
        crf: int = 28,
        preset: str = "medium",
        on_progress: ProgressCallback | None = None,
    ) -> Path:
        source = self._resolve([input_path])[0]
        target = Path(output_path)
        if not 0 <= crf <= 51:
            raise MediaError("crf must be between 0 and 51.")
        args = [
            "-y",
            "-i",
            str(source),
            "-c:v",
            "libx264",
            "-crf",
            str(crf),
            "-preset",
            preset,
            "-pix_fmt",
            "yuv420p",
            "-c:a",
            "aac",
            "-b:a",
            "128k",
            "-movflags",
            "+faststart",
            str(target),
        ]
        info = await probe(self.client, source)
        return await self._execute(args, output=target, duration=info.duration, on_progress=on_progress)

    async def thumbnail(
        self,
        input_path: Path | str,
        output_path: Path | str,
        *,
        at: float = 0.0,
        width: int | None = None,
    ) -> Path:
        source = self._resolve([input_path])[0]
        target = Path(output_path)
        args = ["-y", "-ss", f"{at:g}", "-i", str(source), "-frames:v", "1"]
        if width:
            args += ["-vf", f"scale={width}:-1"]
        args.append(str(target))
        return await self._execute(args, output=target, duration=None, on_progress=None)

    # -- profile export ---------------------------------------------------
    async def convert(
        self,
        input_path: Path | str,
        output_path: Path | str,
        *,
        profile: str | ExportProfile,
        fit: str = "pad",
        on_progress: ProgressCallback | None = None,
    ) -> Path:
        """Export the input to a named profile's target format."""
        source = self._resolve([input_path])[0]
        target = Path(output_path)
        spec = profile if isinstance(profile, ExportProfile) else get_profile(profile)
        if fit == "crop":
            vf = (
                f"scale={spec.width}:{spec.height}:force_original_aspect_ratio=increase,"
                f"crop={spec.width}:{spec.height},setsar=1"
            )
        else:
            vf = (
                f"scale={spec.width}:{spec.height}:force_original_aspect_ratio=decrease,"
                f"pad={spec.width}:{spec.height}:(ow-iw)/2:(oh-ih)/2,setsar=1"
            )
        args = [
            "-y",
            "-i",
            str(source),
            "-vf",
            vf,
            "-r",
            str(spec.fps),
            "-c:v",
            spec.video_codec,
            "-crf",
            str(spec.crf),
            "-preset",
            spec.preset,
            "-pix_fmt",
            spec.pix_fmt,
            "-c:a",
            spec.audio_codec,
            "-b:a",
            spec.audio_bitrate,
            "-movflags",
            "+faststart",
            str(target),
        ]
        info = await probe(self.client, source)
        return await self._execute(args, output=target, duration=info.duration, on_progress=on_progress)

    # -- transitions ------------------------------------------------------
    async def add_transition(
        self,
        first_path: Path | str,
        second_path: Path | str,
        output_path: Path | str,
        *,
        duration: float = 0.5,
        transition: str = "fade",
        on_progress: ProgressCallback | None = None,
    ) -> Path:
        """Cross-fade two clips into one (video ``xfade`` + audio ``acrossfade``)."""
        first, second = self._resolve([first_path, second_path])
        target = Path(output_path)
        info_a = await probe(self.client, first)
        info_b = await probe(self.client, second)
        if info_a.duration is None or info_a.duration <= duration:
            raise MediaError("First clip must be longer than the transition duration.")
        offset = round(info_a.duration - duration, 3)
        filter_complex = (
            f"[0:v][1:v]xfade=transition={transition}:duration={duration:g}:offset={offset}[v];"
            f"[0:a][1:a]acrossfade=d={duration:g}[a]"
        )
        args = [
            "-y",
            "-i",
            str(first),
            "-i",
            str(second),
            "-filter_complex",
            filter_complex,
            "-map",
            "[v]",
            "-map",
            "[a]",
            "-c:v",
            "libx264",
            "-crf",
            "21",
            "-preset",
            "medium",
            "-pix_fmt",
            "yuv420p",
            "-c:a",
            "aac",
            "-b:a",
            "128k",
            str(target),
        ]
        total = (info_a.duration or 0) + (info_b.duration or 0) - duration
        return await self._execute(args, output=target, duration=total, on_progress=on_progress)
