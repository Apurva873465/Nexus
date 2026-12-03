"""Image generation and editing tools (Phase 7).

These tools expose the Phase 7 image studio to the agent and the API. Every
call goes through the same Phase 5 :class:`~core.execution.runner.ToolRunner`
pipeline (validate -> risk -> policy -> approval -> execute -> audit), so image
work is governed exactly like every other capability.

Read-only inspection is SAFE; anything that writes, edits, cuts out or generates
is MODERATE (and held for approval only when the guard policy judges it risky).
Inputs are resolved inside the workspace; a path that escapes it is rejected.
"""

from __future__ import annotations

import re
import uuid
from pathlib import Path
from typing import TYPE_CHECKING, Any

from ..permissions.base import PermissionLevel
from .base import Tool, ToolContext, ToolResult
from .errors import ToolExecutionError, ToolValidationError
from .paths import resolve_within

if TYPE_CHECKING:  # pragma: no cover - typing only
    from ..images.studio import ImageStudio


# --------------------------------------------------------------------------
# helpers
# --------------------------------------------------------------------------
def _studio(context: ToolContext) -> "ImageStudio":
    runtime = context.metadata.get("runtime")
    studio = getattr(runtime, "images", None) if runtime is not None else None
    if studio is None:
        raise ToolExecutionError("The image studio is not available for this run.")
    if not studio.available:
        raise ToolExecutionError("The image engine (Pillow) is not available.")
    return studio


def _resolve(context: ToolContext, value: str, *, must_exist: bool = False) -> Path:
    """Resolve a workspace-relative (or in-workspace absolute) path."""
    root = Path(context.workspace_root).resolve()
    candidate = Path(str(value))
    if candidate.is_absolute():
        try:
            candidate.resolve().relative_to(root)
        except (ValueError, OSError) as exc:
            raise ToolValidationError(
                f"Path '{value}' is outside the Nexus workspace."
            ) from exc
        target = candidate.resolve()
    else:
        target = resolve_within(root, candidate)
    if must_exist and not target.exists():
        raise ToolExecutionError(f"File not found: {value}")
    return target


def _output(context: ToolContext, value: str | None, *, default_name: str) -> Path:
    if value:
        return _resolve(context, value)
    out_dir = Path(context.workspace_root) / "outputs" / "images"
    out_dir.mkdir(parents=True, exist_ok=True)
    return out_dir / default_name


def _slug(text: str, *, fallback: str = "image") -> str:
    slug = re.sub(r"[^a-zA-Z0-9]+", "-", text.strip().lower()).strip("-")
    return (slug or fallback)[:48]


def _relative(context: ToolContext, path: Path | str) -> str:
    candidate = Path(path)
    try:
        return str(candidate.relative_to(Path(context.workspace_root).resolve()))
    except ValueError:
        return str(candidate)


class _ImageTool(Tool):
    """Shared base for image tools."""

    category = "image"
    run_timeout = 300.0


# --------------------------------------------------------------------------
# status / catalog (read-only)
# --------------------------------------------------------------------------
class ImageStatusTool(_ImageTool):
    name = "image_status"
    description = (
        "Report the image engine diagnostics: Pillow/OpenCV/Numpy availability, "
        "export profiles, capability presets and generation providers."
    )
    parameters = {"type": "object", "properties": {}, "additionalProperties": False}
    permission_level = PermissionLevel.SAFE

    async def run(self, arguments: dict[str, Any], context: ToolContext) -> ToolResult:
        studio = _studio(context)
        status = studio.status()
        engine = status["engine"]
        lines = [
            f"Image engine: {'available' if status['available'] else 'unavailable'} "
            f"(pillow {engine['pillow']}, opencv={engine['opencv']}, numpy={engine['numpy']})"
        ]
        lines.append("Export profiles: " + ", ".join(status["profiles"]))
        lines.append("Capabilities: " + ", ".join(status["capabilities"]))
        lines.append(
            "Generation providers: "
            + ", ".join(
                f"{p['name']}{'' if p['available'] else ' (unavailable)'} "
                f"{'(default)' if p['default'] else ''}".strip()
                for p in status["providers"]["registered"]
            )
        )
        return ToolResult.success("\n".join(lines), data=status)


class ListImageProfilesTool(_ImageTool):
    name = "list_image_profiles"
    description = "List the available image export profiles and their settings."
    parameters = {"type": "object", "properties": {}, "additionalProperties": False}
    permission_level = PermissionLevel.SAFE

    async def run(self, arguments: dict[str, Any], context: ToolContext) -> ToolResult:
        from ..images.profiles import list_profiles

        _studio(context)
        profiles = list_profiles()
        lines = [
            f"- {p.name}: {p.format.value} q{p.quality}"
            + (f" {p.target_width}x{p.target_height} ({p.fit})" if p.target_width else "")
            + f" - {p.description}"
            for p in profiles
        ]
        return ToolResult.success(
            "Image profiles:\n" + "\n".join(lines),
            data={"profiles": [p.model_dump() for p in profiles]},
        )


class ListImageCapabilitiesTool(_ImageTool):
    name = "list_image_capabilities"
    description = "List the image workflow presets (poster, logo, thumbnail, ...)."
    parameters = {
        "type": "object",
        "properties": {
            "kind": {
                "type": "string",
                "enum": ["create", "edit"],
                "description": "Only list capabilities of this kind.",
            }
        },
        "additionalProperties": False,
    }
    permission_level = PermissionLevel.SAFE

    async def run(self, arguments: dict[str, Any], context: ToolContext) -> ToolResult:
        from ..images.capabilities import list_capabilities

        _studio(context)
        caps = list_capabilities()
        kind = arguments.get("kind")
        if kind:
            caps = [c for c in caps if c.kind == kind]
        lines = [f"- {c.name} [{c.kind}]: {c.description}" for c in caps]
        return ToolResult.success(
            "Image capabilities:\n" + "\n".join(lines),
            data={"capabilities": [c.model_dump() for c in caps]},
        )


class InspectImageTool(_ImageTool):
    name = "inspect_image"
    description = (
        "Inspect an image's metadata: format, size, mode, alpha, dominant colours and EXIF."
    )
    parameters = {
        "type": "object",
        "properties": {
            "path": {"type": "string", "description": "Workspace-relative image path."},
            "colors": {"type": "integer", "description": "Dominant colours to report (default 5)."},
        },
        "required": ["path"],
        "additionalProperties": False,
    }
    permission_level = PermissionLevel.SAFE

    async def run(self, arguments: dict[str, Any], context: ToolContext) -> ToolResult:
        from ..images.engine import inspect_image

        _studio(context)
        target = _resolve(context, arguments["path"], must_exist=True)
        info = inspect_image(target, colors=int(arguments.get("colors", 5)))
        data = info.model_dump(mode="json")
        lines = [
            f"{info.path}: {info.format}",
            f"  size: {info.width}x{info.height} ({info.orientation})",
            f"  mode: {info.mode}{' (alpha)' if info.has_alpha else ''}",
            f"  bytes: {info.size_bytes}",
        ]
        if info.dominant_colors:
            lines.append(
                "  colours: " + ", ".join(f"{c.hex} ({c.population:.0%})" for c in info.dominant_colors)
            )
        return ToolResult.success("\n".join(lines), data=data)


# --------------------------------------------------------------------------
# editing operations
# --------------------------------------------------------------------------
class ResizeImageTool(_ImageTool):
    name = "resize_image"
    description = "Resize an image to an exact or aspect-preserving size."
    parameters = {
        "type": "object",
        "properties": {
            "input": {"type": "string", "description": "Workspace-relative source image."},
            "output": {"type": "string", "description": "Workspace-relative output path."},
            "width": {"type": "integer", "description": "Target width in pixels."},
            "height": {"type": "integer", "description": "Target height in pixels."},
            "fit": {
                "type": "string",
                "enum": ["contain", "cover", "stretch"],
                "description": "How to fit when both sizes are given (default contain).",
            },
            "background": {"type": "string", "description": "Pad colour for 'contain' (default white)."},
            "format": {"type": "string", "description": "Output format override (png/jpeg/webp/...)."},
            "quality": {"type": "integer", "description": "Encoder quality 1-100 (default 90)."},
        },
        "required": ["input"],
        "additionalProperties": False,
    }
    permission_level = PermissionLevel.MODERATE

    async def run(self, arguments: dict[str, Any], context: ToolContext) -> ToolResult:
        from ..images.engine import format_from_path

        studio = _studio(context)
        source = _resolve(context, arguments["input"], must_exist=True)
        fmt = _parse_format(arguments.get("format"))
        if fmt is None:
            try:
                fmt = format_from_path(arguments["output"] or source.name)
            except Exception:  # noqa: BLE001 - keep the source format
                fmt = None
        output = _output(context, arguments.get("output"), default_name=f"{source.stem}-resized{source.suffix}")
        await studio.editor.resize(
            source,
            output,
            width=arguments.get("width"),
            height=arguments.get("height"),
            fit=arguments.get("fit", "contain"),
            background=arguments.get("background", "#FFFFFF"),
            fmt=fmt,
            quality=int(arguments.get("quality", 90)),
        )
        info = _inspect(studio, output)
        return ToolResult.success(
            f"Resized -> {_relative(context, output)} ({info.width}x{info.height}).",
            data={"output": str(output), "width": info.width, "height": info.height},
        )


class CropImageTool(_ImageTool):
    name = "crop_image"
    description = "Crop a rectangular region out of an image."
    parameters = {
        "type": "object",
        "properties": {
            "input": {"type": "string"},
            "output": {"type": "string"},
            "x": {"type": "integer", "description": "Left offset in pixels."},
            "y": {"type": "integer", "description": "Top offset in pixels."},
            "width": {"type": "integer", "description": "Crop width in pixels."},
            "height": {"type": "integer", "description": "Crop height in pixels."},
            "quality": {"type": "integer"},
        },
        "required": ["input", "x", "y", "width", "height"],
        "additionalProperties": False,
    }
    permission_level = PermissionLevel.MODERATE

    async def run(self, arguments: dict[str, Any], context: ToolContext) -> ToolResult:
        studio = _studio(context)
        source = _resolve(context, arguments["input"], must_exist=True)
        output = _output(context, arguments.get("output"), default_name=f"{source.stem}-crop{source.suffix}")
        await studio.editor.crop(
            source,
            output,
            x=int(arguments["x"]),
            y=int(arguments["y"]),
            width=int(arguments["width"]),
            height=int(arguments["height"]),
            quality=int(arguments.get("quality", 90)),
        )
        return ToolResult.success(f"Cropped -> {_relative(context, output)}.", data={"output": str(output)})


class RotateImageTool(_ImageTool):
    name = "rotate_image"
    description = "Rotate an image by an arbitrary angle."
    parameters = {
        "type": "object",
        "properties": {
            "input": {"type": "string"},
            "output": {"type": "string"},
            "degrees": {"type": "number", "description": "Rotation in degrees (counter-clockwise)."},
            "expand": {"type": "boolean", "description": "Grow the canvas to fit (default true)."},
            "background": {"type": "string", "description": "Fill colour for exposed areas."},
            "quality": {"type": "integer"},
        },
        "required": ["input", "degrees"],
        "additionalProperties": False,
    }
    permission_level = PermissionLevel.MODERATE

    async def run(self, arguments: dict[str, Any], context: ToolContext) -> ToolResult:
        studio = _studio(context)
        source = _resolve(context, arguments["input"], must_exist=True)
        output = _output(context, arguments.get("output"), default_name=f"{source.stem}-rotated{source.suffix}")
        await studio.editor.rotate(
            source,
            output,
            degrees=float(arguments["degrees"]),
            expand=bool(arguments.get("expand", True)),
            background=arguments.get("background", "#FFFFFF"),
            quality=int(arguments.get("quality", 90)),
        )
        return ToolResult.success(f"Rotated -> {_relative(context, output)}.", data={"output": str(output)})


class FlipImageTool(_ImageTool):
    name = "flip_image"
    description = "Mirror an image horizontally or vertically."
    parameters = {
        "type": "object",
        "properties": {
            "input": {"type": "string"},
            "output": {"type": "string"},
            "direction": {"type": "string", "enum": ["horizontal", "vertical"]},
            "quality": {"type": "integer"},
        },
        "required": ["input"],
        "additionalProperties": False,
    }
    permission_level = PermissionLevel.MODERATE

    async def run(self, arguments: dict[str, Any], context: ToolContext) -> ToolResult:
        studio = _studio(context)
        source = _resolve(context, arguments["input"], must_exist=True)
        direction = arguments.get("direction", "horizontal")
        output = _output(context, arguments.get("output"), default_name=f"{source.stem}-flipped{source.suffix}")
        await studio.editor.flip(
            source, output, direction=direction, quality=int(arguments.get("quality", 90))
        )
        return ToolResult.success(
            f"Flipped {direction} -> {_relative(context, output)}.", data={"output": str(output)}
        )


class ConvertImageTool(_ImageTool):
    name = "convert_image"
    description = "Convert an image to another format, or export it with a named profile."
    parameters = {
        "type": "object",
        "properties": {
            "input": {"type": "string"},
            "output": {"type": "string"},
            "profile": {"type": "string", "description": "Image export profile, e.g. youtube_thumbnail."},
            "format": {"type": "string", "description": "Target format (png/jpeg/webp/...)."},
            "quality": {"type": "integer"},
            "width": {"type": "integer", "description": "Optional target width."},
            "height": {"type": "integer", "description": "Optional target height."},
            "fit": {"type": "string", "enum": ["contain", "cover", "stretch"]},
            "background": {"type": "string"},
        },
        "required": ["input"],
        "additionalProperties": False,
    }
    permission_level = PermissionLevel.MODERATE

    async def run(self, arguments: dict[str, Any], context: ToolContext) -> ToolResult:
        from ..images.profiles import get_profile

        studio = _studio(context)
        source = _resolve(context, arguments["input"], must_exist=True)

        fmt = _parse_format(arguments.get("format"))
        quality = int(arguments.get("quality", 90))
        target_w = arguments.get("width")
        target_h = arguments.get("height")
        fit = arguments.get("fit", "contain")
        background = arguments.get("background", "#FFFFFF")
        label = arguments.get("profile") or (fmt.value if fmt else "converted")

        profile_name = arguments.get("profile")
        if profile_name:
            try:
                profile = get_profile(profile_name)
            except KeyError as exc:
                raise ToolValidationError(str(exc)) from exc
            fmt = profile.format
            quality = int(arguments.get("quality", profile.quality))
            target_w = arguments.get("width") or profile.target_width
            target_h = arguments.get("height") or profile.target_height
            fit = arguments.get("fit", profile.fit)
            background = arguments.get("background", profile.background)

        if fmt is None:
            from ..images.engine import format_from_path

            try:
                fmt = format_from_path(arguments["output"]) if arguments.get("output") else None
            except Exception:  # noqa: BLE001 - fall back to PNG below
                fmt = None
        if fmt is None:
            fmt = _parse_format("png")

        extension = fmt.value if fmt else "png"
        output = _output(
            context,
            arguments.get("output"),
            default_name=f"{source.stem}-{_slug(label, fallback='converted')}.{extension}",
        )
        await studio.editor.convert(
            source,
            output,
            fmt=fmt,
            quality=quality,
            target_width=target_w,
            target_height=target_h,
            fit=fit,
            background=background,
        )
        info = _inspect(studio, output)
        return ToolResult.success(
            f"Converted -> {_relative(context, output)} ({info.format} {info.width}x{info.height}).",
            data={"output": str(output), "format": info.format, "profile": profile_name},
        )


class EnhanceImageTool(_ImageTool):
    name = "enhance_image"
    description = "Enhance a photo: brightness, contrast, colour, sharpness, blur, gamma and more."
    parameters = {
        "type": "object",
        "properties": {
            "input": {"type": "string"},
            "output": {"type": "string"},
            "brightness": {"type": "number", "description": "Factor; 1.0 = unchanged."},
            "contrast": {"type": "number"},
            "color": {"type": "number", "description": "Saturation factor."},
            "sharpness": {"type": "number"},
            "blur": {"type": "number", "description": "Gaussian blur radius."},
            "gamma": {"type": "number", "description": "Gamma correction (>0)."},
            "grayscale": {"type": "boolean"},
            "invert": {"type": "boolean"},
            "auto_contrast": {"type": "boolean"},
            "equalize": {"type": "boolean"},
            "quality": {"type": "integer"},
        },
        "required": ["input"],
        "additionalProperties": False,
    }
    permission_level = PermissionLevel.MODERATE

    async def run(self, arguments: dict[str, Any], context: ToolContext) -> ToolResult:
        studio = _studio(context)
        source = _resolve(context, arguments["input"], must_exist=True)
        output = _output(context, arguments.get("output"), default_name=f"{source.stem}-enhanced{source.suffix}")
        adjustments = {
            key: arguments[key]
            for key in (
                "brightness",
                "contrast",
                "color",
                "sharpness",
                "blur",
                "gamma",
                "grayscale",
                "invert",
                "auto_contrast",
                "equalize",
            )
            if key in arguments
        }
        if not adjustments:
            raise ToolValidationError(
                "Provide at least one enhancement (brightness, contrast, color, sharpness, ...)."
            )
        await studio.editor.enhance(
            source,
            output,
            adjustments=adjustments,
            quality=int(arguments.get("quality", 90)),
        )
        applied = ", ".join(sorted(adjustments))
        return ToolResult.success(
            f"Enhanced ({applied}) -> {_relative(context, output)}.", data={"output": str(output)}
        )


class RemoveBackgroundTool(_ImageTool):
    name = "remove_background"
    description = "Remove an image's background, producing a transparent cut-out (PNG)."
    parameters = {
        "type": "object",
        "properties": {
            "input": {"type": "string"},
            "output": {"type": "string"},
            "method": {
                "type": "string",
                "enum": ["auto", "chroma", "grabcut"],
                "description": "auto picks grabCut when OpenCV is available (default auto).",
            },
            "tolerance": {"type": "integer", "description": "Chroma-key tolerance 0-255 (default 30)."},
            "feather": {"type": "integer", "description": "Edge feather radius (default 1)."},
            "iterations": {"type": "integer", "description": "grabCut iterations (default 5)."},
            "background": {"type": "string", "description": "Optional solid colour to place behind the cut-out."},
            "quality": {"type": "integer"},
        },
        "required": ["input"],
        "additionalProperties": False,
    }
    permission_level = PermissionLevel.MODERATE
    run_timeout = 600.0

    async def run(self, arguments: dict[str, Any], context: ToolContext) -> ToolResult:
        studio = _studio(context)
        source = _resolve(context, arguments["input"], must_exist=True)
        output = _output(context, arguments.get("output"), default_name=f"{source.stem}-nobg.png")
        await studio.editor.remove_background(
            source,
            output,
            method=arguments.get("method", "auto"),
            tolerance=int(arguments.get("tolerance", 30)),
            feather=int(arguments.get("feather", 1)),
            iterations=int(arguments.get("iterations", 5)),
            background=arguments.get("background"),
            quality=int(arguments.get("quality", 90)),
        )
        return ToolResult.success(
            f"Removed background -> {_relative(context, output)}.",
            data={"output": str(output), "method": arguments.get("method", "auto")},
        )


class CreateThumbnailTool(_ImageTool):
    name = "create_thumbnail"
    description = "Create a fixed-size thumbnail from an image (cover/contain fit)."
    parameters = {
        "type": "object",
        "properties": {
            "input": {"type": "string"},
            "output": {"type": "string"},
            "width": {"type": "integer", "description": "Thumbnail width (default 320)."},
            "height": {"type": "integer", "description": "Thumbnail height (default 320)."},
            "fit": {"type": "string", "enum": ["cover", "contain", "stretch"], "description": "Default cover."},
            "format": {"type": "string", "description": "Output format (default jpeg)."},
            "quality": {"type": "integer"},
            "background": {"type": "string"},
        },
        "required": ["input"],
        "additionalProperties": False,
    }
    permission_level = PermissionLevel.MODERATE

    async def run(self, arguments: dict[str, Any], context: ToolContext) -> ToolResult:
        studio = _studio(context)
        source = _resolve(context, arguments["input"], must_exist=True)
        fmt = _parse_format(arguments.get("format"))
        ext = fmt.value if fmt else "jpg"
        output = _output(context, arguments.get("output"), default_name=f"{source.stem}-thumb.{ext}")
        await studio.editor.create_thumbnail(
            source,
            output,
            width=int(arguments.get("width", 320)),
            height=int(arguments.get("height", 320)),
            fit=arguments.get("fit", "cover"),
            fmt=fmt,
            quality=int(arguments.get("quality", 85)),
            background=arguments.get("background", "#FFFFFF"),
        )
        info = _inspect(studio, output)
        return ToolResult.success(
            f"Thumbnail -> {_relative(context, output)} ({info.width}x{info.height}).",
            data={"output": str(output), "width": info.width, "height": info.height},
        )


# --------------------------------------------------------------------------
# generation
# --------------------------------------------------------------------------
class GenerateImageTool(_ImageTool):
    name = "generate_image"
    description = "Generate a new image from a text prompt (local provider or configured service)."
    parameters = {
        "type": "object",
        "properties": {
            "prompt": {"type": "string", "description": "What the image should depict."},
            "output": {"type": "string", "description": "Workspace-relative image output path."},
            "provider": {"type": "string", "description": "Provider name (default: current)."},
            "width": {"type": "integer", "description": "Image width (default 1024)."},
            "height": {"type": "integer", "description": "Image height (default 1024)."},
            "steps": {"type": "integer", "description": "Diffusion steps for connected models (default 20)."},
            "seed": {"type": "integer", "description": "Random seed for reproducibility."},
            "negative_prompt": {"type": "string", "description": "What to avoid."},
            "style": {"type": "string", "description": "Style modifier appended to the prompt."},
            "capability": {"type": "string", "description": "Image capability preset, e.g. poster."},
        },
        "required": ["prompt"],
        "additionalProperties": False,
    }
    permission_level = PermissionLevel.MODERATE
    run_timeout = 600.0

    async def run(self, arguments: dict[str, Any], context: ToolContext) -> ToolResult:
        from ..images.generation import build_prompt, generate_image

        studio = _studio(context)
        request = build_prompt(
            arguments["prompt"],
            style=arguments.get("style", ""),
            negative_prompt=arguments.get("negative_prompt", ""),
            capability=_capability(arguments.get("capability")),
        )
        if arguments.get("width"):
            request.width = int(arguments["width"])
        if arguments.get("height"):
            request.height = int(arguments["height"])
        request.steps = int(arguments.get("steps", request.steps))
        request.seed = arguments.get("seed")
        request.provider = arguments.get("provider")

        output = _output(
            context,
            arguments.get("output"),
            default_name=f"gen-{_slug(arguments['prompt'], fallback='image')}-{uuid.uuid4().hex[:6]}.png",
        )
        result = await generate_image(studio.providers, output, request=request)
        return ToolResult.success(
            f"Generated image with '{result.provider}' -> {_relative(context, output)} "
            f"({result.width}x{result.height}).",
            data=result.model_dump(),
        )


class BatchGenerateImagesTool(_ImageTool):
    name = "batch_generate_images"
    description = "Generate one image per prompt in a single batch."
    parameters = {
        "type": "object",
        "properties": {
            "prompts": {
                "type": "array",
                "items": {"type": "string"},
                "description": "The prompts to generate, one image each.",
            },
            "output_dir": {"type": "string", "description": "Workspace-relative output directory."},
            "provider": {"type": "string"},
            "width": {"type": "integer"},
            "height": {"type": "integer"},
            "steps": {"type": "integer"},
            "seed": {"type": "integer", "description": "Base seed; each image uses seed+index."},
            "name_prefix": {"type": "string", "description": "Output filename prefix (default image)."},
            "format": {"type": "string", "description": "Output format (default png)."},
            "style": {"type": "string"},
        },
        "required": ["prompts"],
        "additionalProperties": False,
    }
    permission_level = PermissionLevel.MODERATE
    run_timeout = 900.0

    async def run(self, arguments: dict[str, Any], context: ToolContext) -> ToolResult:
        from ..images.generation import batch_generate

        studio = _studio(context)
        prompts = [str(p) for p in arguments["prompts"] if str(p).strip()]
        if not prompts:
            raise ToolValidationError("Provide at least one non-empty prompt.")
        out_dir = (
            _resolve(context, arguments["output_dir"])
            if arguments.get("output_dir")
            else Path(context.workspace_root) / "outputs" / "images"
        )
        result = await batch_generate(
            studio.providers,
            out_dir,
            prompts,
            width=int(arguments.get("width", 1024)),
            height=int(arguments.get("height", 1024)),
            steps=int(arguments.get("steps", 20)),
            seed=arguments.get("seed"),
            provider=arguments.get("provider"),
            name_prefix=arguments.get("name_prefix", "image"),
            fmt=arguments.get("format", "png"),
            style=arguments.get("style", ""),
        )
        if not result.produced:
            first = result.failures[0]["error"] if result.failures else "unknown error"
            raise ToolExecutionError(f"Batch generation produced no images. First error: {first}")
        summary = f"Generated {result.count} image(s) into {_relative(context, out_dir)}"
        if result.failures:
            summary += f" ({len(result.failures)} failed)"
        return ToolResult.success(
            summary + ".",
            data={
                "produced": [g.model_dump() for g in result.produced],
                "failures": result.failures,
            },
        )


class GenerateImageVariationsTool(_ImageTool):
    name = "generate_image_variations"
    description = "Generate several seeded variations of one prompt."
    parameters = {
        "type": "object",
        "properties": {
            "prompt": {"type": "string"},
            "count": {"type": "integer", "description": "Number of variations (default 4)."},
            "output_dir": {"type": "string"},
            "base_seed": {"type": "integer", "description": "First seed; later ones increment it."},
            "provider": {"type": "string"},
            "width": {"type": "integer"},
            "height": {"type": "integer"},
            "steps": {"type": "integer"},
            "name_prefix": {"type": "string"},
            "format": {"type": "string"},
        },
        "required": ["prompt"],
        "additionalProperties": False,
    }
    permission_level = PermissionLevel.MODERATE
    run_timeout = 900.0

    async def run(self, arguments: dict[str, Any], context: ToolContext) -> ToolResult:
        from ..images.generation import generate_variations

        studio = _studio(context)
        out_dir = (
            _resolve(context, arguments["output_dir"])
            if arguments.get("output_dir")
            else Path(context.workspace_root) / "outputs" / "images"
        )
        result = await generate_variations(
            studio.providers,
            out_dir,
            arguments["prompt"],
            count=int(arguments.get("count", 4)),
            base_seed=arguments.get("base_seed"),
            width=int(arguments.get("width", 1024)),
            height=int(arguments.get("height", 1024)),
            steps=int(arguments.get("steps", 20)),
            provider=arguments.get("provider"),
            name_prefix=arguments.get("name_prefix", "variation"),
            fmt=arguments.get("format", "png"),
        )
        if not result.produced:
            first = result.failures[0]["error"] if result.failures else "unknown error"
            raise ToolExecutionError(f"Variation generation produced no images. First error: {first}")
        return ToolResult.success(
            f"Generated {result.count} variation(s) into {_relative(context, out_dir)}.",
            data={
                "produced": [g.model_dump() for g in result.produced],
                "failures": result.failures,
            },
        )


class InpaintImageTool(_ImageTool):
    name = "inpaint_image"
    description = "Fill a masked region (or box) of an image with content-aware inpainting."
    parameters = {
        "type": "object",
        "properties": {
            "input": {"type": "string"},
            "output": {"type": "string"},
            "mask": {"type": "string", "description": "Workspace-relative mask image (white = fill)."},
            "x": {"type": "integer", "description": "Box left (used when no mask)."},
            "y": {"type": "integer", "description": "Box top (used when no mask)."},
            "width": {"type": "integer", "description": "Box width (used when no mask)."},
            "height": {"type": "integer", "description": "Box height (used when no mask)."},
            "radius": {"type": "integer", "description": "Inpaint radius in pixels (default 3)."},
            "method": {"type": "string", "enum": ["telea", "ns"], "description": "Inpaint algorithm (default telea)."},
            "quality": {"type": "integer"},
        },
        "required": ["input"],
        "additionalProperties": False,
    }
    permission_level = PermissionLevel.MODERATE
    run_timeout = 600.0

    async def run(self, arguments: dict[str, Any], context: ToolContext) -> ToolResult:
        from ..images.generation import inpaint

        studio = _studio(context)
        source = _resolve(context, arguments["input"], must_exist=True)
        mask = _resolve(context, arguments["mask"], must_exist=True) if arguments.get("mask") else None
        box = None
        if mask is None:
            if all(arguments.get(key) is not None for key in ("x", "y", "width", "height")):
                box = (
                    int(arguments["x"]),
                    int(arguments["y"]),
                    int(arguments["width"]),
                    int(arguments["height"]),
                )
            else:
                raise ToolValidationError("Provide either 'mask' or an x/y/width/height box.")
        output = _output(context, arguments.get("output"), default_name=f"{source.stem}-inpaint{source.suffix}")
        await _to_thread(
            inpaint,
            studio.engine,
            source,
            mask,
            output,
            radius=int(arguments.get("radius", 3)),
            method=arguments.get("method", "telea"),
            box=box,
            quality=int(arguments.get("quality", 90)),
        )
        return ToolResult.success(f"Inpainted -> {_relative(context, output)}.", data={"output": str(output)})


class OutpaintImageTool(_ImageTool):
    name = "outpaint_image"
    description = "Extend an image's canvas outward (outpainting) by edge fill or reflection."
    parameters = {
        "type": "object",
        "properties": {
            "input": {"type": "string"},
            "output": {"type": "string"},
            "extend": {"type": "integer", "description": "Pixels to add on each side (default 128)."},
            "mode": {"type": "string", "enum": ["extend", "reflect"], "description": "Fill strategy (default extend)."},
            "radius": {"type": "integer", "description": "Inpaint radius (default 5)."},
            "quality": {"type": "integer"},
        },
        "required": ["input"],
        "additionalProperties": False,
    }
    permission_level = PermissionLevel.MODERATE
    run_timeout = 600.0

    async def run(self, arguments: dict[str, Any], context: ToolContext) -> ToolResult:
        from ..images.generation import outpaint

        studio = _studio(context)
        source = _resolve(context, arguments["input"], must_exist=True)
        output = _output(context, arguments.get("output"), default_name=f"{source.stem}-outpaint{source.suffix}")
        await _to_thread(
            outpaint,
            studio.engine,
            source,
            output,
            extend=int(arguments.get("extend", 128)),
            mode=arguments.get("mode", "extend"),
            radius=int(arguments.get("radius", 5)),
            quality=int(arguments.get("quality", 90)),
        )
        info = _inspect(studio, output)
        return ToolResult.success(
            f"Outpainted -> {_relative(context, output)} ({info.width}x{info.height}).",
            data={"output": str(output), "width": info.width, "height": info.height},
        )


class BatchConvertImagesTool(_ImageTool):
    name = "batch_convert_images"
    description = "Convert many images to the same profile/format in one batch."
    parameters = {
        "type": "object",
        "properties": {
            "inputs": {
                "type": "array",
                "items": {"type": "string"},
                "description": "Workspace-relative input image paths.",
            },
            "profile": {"type": "string", "description": "Image export profile name."},
            "format": {"type": "string", "description": "Target format when no profile is given."},
            "quality": {"type": "integer"},
            "output_dir": {"type": "string", "description": "Workspace-relative output directory."},
        },
        "required": ["inputs"],
        "additionalProperties": False,
    }
    permission_level = PermissionLevel.MODERATE
    run_timeout = 900.0

    async def run(self, arguments: dict[str, Any], context: ToolContext) -> ToolResult:
        from ..images.engine import format_from_path
        from ..images.profiles import get_profile

        studio = _studio(context)
        profile = None
        profile_name = arguments.get("profile")
        if profile_name:
            try:
                profile = get_profile(profile_name)
            except KeyError as exc:
                raise ToolValidationError(str(exc)) from exc
        fmt = _parse_format(arguments.get("format")) or (profile.format if profile else None)
        if fmt is None:
            fmt = _parse_format("png")
        quality = int(arguments.get("quality", profile.quality if profile else 90))

        if arguments.get("output_dir"):
            out_dir = _resolve(context, arguments["output_dir"])
        else:
            out_dir = Path(context.workspace_root) / "outputs" / "images"
        out_dir.mkdir(parents=True, exist_ok=True)

        produced: list[dict[str, str]] = []
        failures: list[dict[str, str]] = []
        for raw in arguments["inputs"]:
            try:
                source = _resolve(context, raw, must_exist=True)
                # keep the source extension when the target format matches it
                target = out_dir / f"{source.stem}-{_slug(profile_name or fmt.value)}.{fmt.value}"
                await studio.editor.convert(
                    source,
                    target,
                    fmt=fmt,
                    quality=quality,
                    target_width=profile.target_width if profile else None,
                    target_height=profile.target_height if profile else None,
                    fit=profile.fit if profile else "contain",
                    background=profile.background if profile else "#FFFFFF",
                )
                produced.append({"input": raw, "output": _relative(context, target)})
            except Exception as exc:  # noqa: BLE001 - a batch records per-item failures
                failures.append({"input": raw, "error": str(exc)})
        if not produced:
            raise ToolExecutionError(
                "Batch conversion produced no files. "
                + (f"First error: {failures[0]['error']}" if failures else "")
            )
        summary = f"Converted {len(produced)} image(s) to {profile_name or fmt.value}"
        if failures:
            summary += f" ({len(failures)} failed)"
        return ToolResult.success(
            summary + ".", data={"produced": produced, "failures": failures}
        )


# --------------------------------------------------------------------------
# module-level helpers
# --------------------------------------------------------------------------
def _parse_format(value: str | None):
    """Parse a format string into an :class:`ImageFormat` (or None)."""
    if not value:
        return None
    from ..images.schemas import ImageFormat

    try:
        return ImageFormat(str(value).strip().lower())
    except ValueError as exc:
        allowed = ", ".join(f.value for f in ImageFormat)
        raise ToolValidationError(f"Unknown image format '{value}'. Allowed: {allowed}") from exc


def _capability(name: str | None):
    if not name:
        return None
    from ..images.capabilities import get_capability

    try:
        return get_capability(name)
    except KeyError as exc:
        raise ToolValidationError(str(exc)) from exc


def _inspect(studio: "ImageStudio", path: Path):
    return studio.engine.inspect(path)


async def _to_thread(func, *args, **kwargs):
    """Run a synchronous helper off the event loop (mirrors the editor)."""
    import asyncio

    return await asyncio.to_thread(func, *args, **kwargs)


IMAGE_TOOLS = (
    ImageStatusTool,
    ListImageProfilesTool,
    ListImageCapabilitiesTool,
    InspectImageTool,
    ResizeImageTool,
    CropImageTool,
    RotateImageTool,
    FlipImageTool,
    ConvertImageTool,
    EnhanceImageTool,
    RemoveBackgroundTool,
    CreateThumbnailTool,
    GenerateImageTool,
    BatchGenerateImagesTool,
    GenerateImageVariationsTool,
    InpaintImageTool,
    OutpaintImageTool,
    BatchConvertImagesTool,
)
