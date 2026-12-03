"""Image generation and editing studio (Phase 7).

A local image engine built on Pillow (with an optional OpenCV/Numpy bridge for
the heavier operations). It provides:

* :class:`ImageEngine` — load/inspect/convert/save still images;
* :func:`inspect_image` — structured metadata (size, mode, dominant colours, EXIF);
* :class:`ImageEditor` — resize/crop/rotate/flip/convert/enhance/background-removal/
  thumbnail operations;
* named export profiles and use-case capability presets;
* generation-provider interfaces (:class:`LocalCanvasProvider`,
  :class:`ComfyUIProvider`) plus prompt, batch, variation, inpainting and
  outpainting workflows;
* the :class:`ImageStudio` bundle the backend shares with every image tool.

Nothing here requires an external service: the local provider and every edit
run offline. Connected generation models are used only when configured.
"""

from __future__ import annotations

from .background import chroma_key, grabcut, remove_background
from .capabilities import (
    ImageCapability,
    capability_names,
    create_capabilities,
    edit_capabilities,
    get_capability,
    list_capabilities,
)
from .engine import (
    ImageEngine,
    format_from_path,
    inspect_image,
    numpy_available,
    opencv_available,
    parse_color,
)
from .errors import (
    ImageError,
    ImageExportError,
    ImageGenerationError,
    ImageInspectionError,
    ImageNotFoundError,
    ImageProcessingError,
    ImageProcessingUnavailableError,
    UnsupportedImageError,
)
from .generation import (
    batch_generate,
    build_prompt,
    default_output_name,
    generate_image,
    generate_variations,
    inpaint,
    outpaint,
)
from .operations import ImageEditor
from .profiles import IMAGE_PROFILES, get_profile, list_profiles, profile_names
from .providers import (
    ComfyUIProvider,
    ImageProvider,
    ImageProviderManager,
    LocalCanvasProvider,
    find_system_font,
)
from .schemas import (
    BatchGenerationResult,
    ColorSwatch,
    GenerationRequest,
    GenerationResult,
    ImageAdjustments,
    ImageExportProfile,
    ImageFormat,
    ImageInfo,
    ThumbnailSpec,
)
from .studio import ImageStudio

__all__ = [
    # engine
    "ImageEngine",
    "inspect_image",
    "format_from_path",
    "parse_color",
    "opencv_available",
    "numpy_available",
    # schemas
    "ImageFormat",
    "ImageInfo",
    "ColorSwatch",
    "ImageAdjustments",
    "ImageExportProfile",
    "ImageCapability",
    "ThumbnailSpec",
    "GenerationRequest",
    "GenerationResult",
    "BatchGenerationResult",
    # editing
    "ImageEditor",
    # background removal
    "remove_background",
    "chroma_key",
    "grabcut",
    # profiles
    "IMAGE_PROFILES",
    "list_profiles",
    "get_profile",
    "profile_names",
    # capabilities
    "list_capabilities",
    "capability_names",
    "get_capability",
    "create_capabilities",
    "edit_capabilities",
    # generation
    "ImageProvider",
    "LocalCanvasProvider",
    "ComfyUIProvider",
    "ImageProviderManager",
    "find_system_font",
    "build_prompt",
    "generate_image",
    "batch_generate",
    "generate_variations",
    "inpaint",
    "outpaint",
    "default_output_name",
    # studio bundle
    "ImageStudio",
    # errors
    "ImageError",
    "ImageNotFoundError",
    "ImageInspectionError",
    "UnsupportedImageError",
    "ImageProcessingError",
    "ImageProcessingUnavailableError",
    "ImageGenerationError",
    "ImageExportError",
]
