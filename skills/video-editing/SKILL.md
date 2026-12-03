---
name: video-editing
description: Edit and create video with FFmpeg — inspect, trim, merge, crop, resize, re-aspect, caption, add music/transitions, compress, export and assemble rendered videos from a script.
version: 2.0.0
author: Nexus
tags: [video, ffmpeg, media, editing, export, captions, tts, render, shorts]
requires_tools:
  [
    list_files,
    read_file,
    media_status,
    list_export_profiles,
    list_video_capabilities,
    inspect_media,
    render_status,
    list_tts_voices,
    trim_video,
    merge_videos,
    crop_video,
    resize_video,
    convert_aspect,
    extract_audio,
    replace_audio,
    add_background_music,
    compress_video,
    generate_thumbnail,
    export_video,
    add_transition,
    clean_audio,
    generate_subtitles,
    burn_captions,
    generate_image_asset,
    text_to_speech,
    create_storyboard,
    assemble_video,
    batch_export,
  ]
# Dependency detection reports these as missing until the binaries are on PATH.
commands: [ffmpeg, ffprobe]
permissions:
  tools:
    [
      list_files,
      read_file,
      media_status,
      list_export_profiles,
      list_video_capabilities,
      inspect_media,
      render_status,
      list_tts_voices,
      trim_video,
      merge_videos,
      crop_video,
      resize_video,
      convert_aspect,
      extract_audio,
      replace_audio,
      add_background_music,
      compress_video,
      generate_thumbnail,
      export_video,
      add_transition,
      clean_audio,
      generate_subtitles,
      burn_captions,
      generate_image_asset,
      text_to_speech,
      create_storyboard,
      assemble_video,
      batch_export,
    ]
  filesystem: workspace
  network: false
examples:
  - "Trim the first 10 seconds of outputs/videos/clip.mp4 and export it for YouTube Shorts"
  - "Concatenate intro.mp4 and main.mp4 into one video with a cross-fade"
  - "Add burned-in captions to outputs/videos/interview.mp4 from this script"
  - "Create a faceless YouTube Short about the water cycle with a voiceover"
  - "Export every clip in outputs/videos to 1080p in one batch"
---

# Video Editing and Creation

Use this skill for any task that edits, converts, creates or exports video.
All work runs through the Phase 6 media studio (FFmpeg/ffprobe); media tools are
governed by the normal permission pipeline, so read-only inspection is safe and
anything that writes, re-encodes or renders requires approval when risky.

## Steps

1. `media_status` to confirm FFmpeg is available and see the TTS/asset providers.
2. `list_files` the input clips (usually under `outputs/videos/`) to confirm the
   exact names, then `inspect_media` on the ones you will use to learn their
   duration, resolution, codecs and whether they carry audio.
3. Choose the operation and, when a standard target is wanted, pick an export
   profile with `list_export_profiles` (e.g. `youtube_shorts`, `youtube_1080p`)
   or a use-case preset with `list_video_capabilities` (e.g. `youtube_shorts`,
   `faceless`, `explainer`, `captions`, `audio_cleanup`).
4. Perform the edit with the specific tool — `trim_video`, `crop_video`,
   `resize_video`, `convert_aspect`, `merge_videos`, `add_transition`,
   `extract_audio`, `replace_audio`, `add_background_music`, `clean_audio`,
   `compress_video`, `export_video` or `generate_thumbnail`.
5. For captions: `generate_subtitles` to write an SRT from the script, then
   `burn_captions` (mode `burn` to hard-code, `soft` to mux as a track).
6. For captions/voice over supplied footage, keep timing aligned by passing the
   video's duration (from `inspect_media`) as the subtitle span.
7. For a video built from a script: `create_storyboard` first to see the scene
   breakdown, then `text_to_speech` for the voiceover and `generate_image_asset`
   for visuals, and finally `assemble_video` to render the finished MP4.
8. Watch long renders with `render_status`; export several files at once with
   `batch_export`.
9. Verify the output with `inspect_media` on the produced file and report its
   path, duration and resolution.

## Rules

- Never overwrite a source clip; always write a new output file under
  `outputs/videos/` (or the path the user gives).
- Prefer `export_video` with a named profile over hand-tuned flags so the output
  matches YouTube/Instagram/TikTok expectations.
- Do not use shell strings — the media tools call FFmpeg with argument lists.
- If FFmpeg/ffprobe are unavailable (`media_status` reports unavailable),
  explain that media work cannot run yet and what is required.
- State the codec/quality choices you made and keep lossless where possible
  (e.g. `trim_video` with `stream_copy: true` avoids a re-encode).
