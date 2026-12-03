---
name: image-editing
description: Edit still images with the local Pillow/OpenCV engine — inspect metadata, resize, crop, rotate, flip, convert, enhance, cut out backgrounds, make thumbnails, inpaint/outpaint and batch-convert.
version: 1.0.0
author: Nexus
tags: [image, photo, editing, pillow, opencv, background-removal, thumbnail, inpaint, export]
requires_tools:
  [
    list_files,
    read_file,
    image_status,
    list_image_profiles,
    list_image_capabilities,
    inspect_image,
    resize_image,
    crop_image,
    rotate_image,
    flip_image,
    convert_image,
    enhance_image,
    remove_background,
    create_thumbnail,
    inpaint_image,
    outpaint_image,
    batch_convert_images,
  ]
# The image engine is pure-Python (Pillow); OpenCV/Numpy are optional extras.
python_dependencies: [Pillow]
permissions:
  tools:
    [
      list_files,
      read_file,
      image_status,
      list_image_profiles,
      list_image_capabilities,
      inspect_image,
      resize_image,
      crop_image,
      rotate_image,
      flip_image,
      convert_image,
      enhance_image,
      remove_background,
      create_thumbnail,
      inpaint_image,
      outpaint_image,
      batch_convert_images,
    ]
  filesystem: workspace
  network: false
examples:
  - "Inspect outputs/images/photo.jpg and tell me its size and dominant colours"
  - "Resize screenshot.png to 1280x720 without distorting it"
  - "Cut the background out of outputs/images/headshot.png and keep it transparent"
  - "Turn this photo into a YouTube thumbnail"
  - "Convert every image in outputs/images to WebP in one batch"
---

# Image Editing

Use this skill for any task that inspects or edits an existing still image.
All work runs through the Phase 7 image studio (Pillow, with an optional
OpenCV/Numpy bridge for background removal, inpainting and outpainting). Image
tools are governed by the normal permission pipeline: read-only inspection is
SAFE, and anything that writes or edits an image is MODERATE.

## Steps

1. `image_status` to confirm the engine is available and see what OpenCV/Numpy
   support enables.
2. `list_files` the inputs (usually under `outputs/images/`) to confirm exact
   names, then `inspect_image` on the ones you will use to learn their format,
   size, mode, alpha channel and dominant colours.
3. Choose the operation:
   - `resize_image` (exact box with `fit` = contain/cover/stretch, or a single
     axis to preserve the aspect ratio),
   - `crop_image`, `rotate_image`, `flip_image`,
   - `enhance_image` (brightness, contrast, colour, sharpness, blur, gamma,
     grayscale, invert, auto-contrast, equalize),
   - `remove_background` (method `auto`/`chroma`/`grabcut`; output PNG keeps the
     alpha channel),
   - `create_thumbnail`, `inpaint_image`, `outpaint_image`.
4. When a standard target is wanted, pick an export profile with
   `list_image_profiles` (e.g. `youtube_thumbnail`, `instagram_square`,
   `favicon`) or a use-case preset with `list_image_capabilities` (e.g.
   `thumbnail`, `background-removal`, `photo-enhancement`) and pass it to
   `convert_image` as `profile`.
5. Convert several images at once with `batch_convert_images`.
6. Verify the output with `inspect_image` and report its path, format and size.

## Rules

- Never overwrite a source image; always write a new output under
  `outputs/images/` (or the path the user gives).
- Prefer a named export profile over hand-tuned sizes so the output matches the
  target platform's expectations.
- `remove_background` outputs transparency, so write it to PNG; JPEG/BMP outputs
  are flattened onto white automatically.
- `inpaint_image`/`outpaint_image` require OpenCV; if it is unavailable,
  `image_status` reports it and those tools will explain what to install.
- Keep paths workspace-relative; a path that escapes the workspace is rejected.
