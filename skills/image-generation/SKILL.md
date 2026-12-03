---
name: image-generation
description: Create new images from text prompts with the Phase 7 image studio — single generation, prompt building, batches, seeded variations, inpainting/outpainting and generation through a configured ComfyUI/compatible service.
version: 1.0.0
author: Nexus
tags: [image, generation, text-to-image, prompt, batch, variations, comfyui, poster, logo]
requires_tools:
  [
    list_files,
    image_status,
    list_image_capabilities,
    list_image_profiles,
    generate_image,
    batch_generate_images,
    generate_image_variations,
    inpaint_image,
    outpaint_image,
    convert_image,
    remove_background,
    enhance_image,
    create_thumbnail,
  ]
# The always-available local provider is pure Pillow; a ComfyUI endpoint is
# optional and used only when NEXUS_IMAGE_GENERATION_URL is configured.
python_dependencies: [Pillow]
permissions:
  tools:
    [
      list_files,
      image_status,
      list_image_capabilities,
      list_image_profiles,
      generate_image,
      batch_generate_images,
      generate_image_variations,
      inpaint_image,
      outpaint_image,
      convert_image,
      remove_background,
      enhance_image,
      create_thumbnail,
    ]
  filesystem: workspace
  network: false
examples:
  - "Generate a bold poster image for a weekend sale"
  - "Make me four variations of a minimalist mountain logo"
  - "Create a 1280x720 thumbnail image for a video about the water cycle"
  - "Generate one image per idea in this list of five product concepts"
  - "Extend this image outward so I have room for a headline"
---

# Image Generation

Use this skill for any task that creates a new image from a text prompt. All
work runs through the Phase 7 image studio. The default `local-canvas` provider
runs entirely offline (Pillow) and is always available; a connected service
(ComfyUI or any compatible text-to-image endpoint) is used only when
`NEXUS_IMAGE_GENERATION_URL` is configured. If a provider is unavailable, the
tools say so rather than inventing an image.

## Steps

1. `image_status` to confirm the engine and see which generation providers are
   registered and available (and which is the default).
2. `list_image_capabilities` (kind `create`) to pick a use-case preset such as
   `poster`, `logo`, `social-graphic`, `product-image`, `wallpaper` or
   `illustration`; each carries a sensible size and a prompt style.
3. Compose the prompt from the user's subject plus the style/preset — the
   `generate_image` tool builds the final prompt for you (append a `style` and,
   when useful, a `capability`).
4. Generate with `generate_image` (name the `output` path; sizes default to
   `1024x1024`, overridable with `width`/`height`). Use `seed` for
   reproducibility.
5. For several ideas at once use `batch_generate_images` (one image per prompt);
   for several takes on one idea use `generate_image_variations` (seeded).
6. Refine locally if needed: `inpaint_image` to fill a region, `outpaint_image`
   to grow the canvas, `remove_background` / `enhance_image` / `create_thumbnail`
   to finish it.
7. `inspect_image` the produced file and report its path, provider and size.

## Rules

- Write generated images under `outputs/images/` and never overwrite a source.
- Only claim an image was generated when the tool reported success and a file
  exists at the returned path; the `local-canvas` provider composes a real image
  locally, while a connected model is used only when configured.
- For transparent cut-outs, follow generation with `remove_background` (write
  PNG) or generate on a plain background using the `logo` preset.
- Report which provider produced each image so the user knows whether a local or
  connected model was used.
- Keep paths workspace-relative; a path that escapes the workspace is rejected.
