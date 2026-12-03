"""Phase 6: subtitle generation, SRT/VTT serialisation and parsing."""

from __future__ import annotations

from core.media import (
    SubtitleCue,
    cues_from_text,
    cues_to_srt,
    cues_to_vtt,
    parse_srt,
    split_text,
    write_srt,
)


def test_split_text_short_and_long() -> None:
    assert split_text("Hello world.") == ["Hello world."]
    long = "word " * 40
    chunks = split_text(long.strip(), max_chars=50)
    assert len(chunks) > 1
    assert all(len(c) <= 50 for c in chunks)


def test_split_text_empty() -> None:
    assert split_text("   ") == []


def test_cues_from_text_default_timing() -> None:
    cues = cues_from_text("First sentence. Second sentence.")
    assert len(cues) == 2
    assert cues[0].start == 0.0
    assert cues[0].end > cues[0].start
    assert cues[1].start == cues[0].end


def test_cues_from_text_fills_total_duration() -> None:
    cues = cues_from_text("Alpha beta gamma delta.", start=1.0, total_duration=10.0)
    assert cues[0].start == 1.0
    assert abs(cues[-1].end - 11.0) < 0.01


def test_cues_roundtrip_srt_and_vtt() -> None:
    cues = [SubtitleCue(start=0.0, end=1.5, text="Hi"), SubtitleCue(start=1.5, end=3.0, text="There")]

    srt = cues_to_srt(cues)
    assert "00:00:00,000 --> 00:00:01,500" in srt
    parsed = parse_srt(srt)
    assert [c.text for c in parsed] == ["Hi", "There"]
    assert parsed[1].start == 1.5

    vtt = cues_to_vtt(cues)
    assert vtt.startswith("WEBVTT")
    assert "00:00:00.000 --> 00:00:01.500" in vtt


def test_write_srt(tmp_path) -> None:
    path = write_srt(tmp_path / "captions.srt", [SubtitleCue(start=0.0, end=1.0, text="Hey")])
    assert path.exists()
    assert "Hey" in path.read_text(encoding="utf-8")
