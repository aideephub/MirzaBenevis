# Copyright (C) 2026 MirzaBenevis Contributors
# License: GPL-3.0-or-later

from pathlib import Path

import pytest

from mirzabenevis.core.subtitles import (
    format_srt_timestamp,
    managed_temp_dir,
    parse_srt,
    segments_to_srt,
    segments_to_txt,
    validate_media_file,
    write_text_utf8,
)
from mirzabenevis.core.types import TranscriptSegment


def test_srt_timestamp_format_and_roundtrip_preservation():
    segments = [
        TranscriptSegment(1, 0.0, 2.345, "سلام دنیا"),
        TranscriptSegment(2, 65.5, 125.999, "1404 سال جدید است"),
        TranscriptSegment(3, 3661.007, 3665.5, "بخش سوم با نیم‌فاصله"),
    ]
    srt = segments_to_srt(segments)
    assert "00:00:00,000 --> 00:00:02,345" in srt
    assert "00:01:05,500 --> 00:02:05,999" in srt
    assert "01:01:01,007 --> 01:01:05,500" in srt

    parsed = parse_srt(srt)
    assert len(parsed) == 3
    for orig, back in zip(segments, parsed):
        assert abs(orig.start - back.start) < 0.002
        assert abs(orig.end - back.end) < 0.002
        assert orig.text == back.text


def test_txt_preserves_digit_leading_persian_lines():
    segments = [
        TranscriptSegment(1, 0.0, 1.0, "1404 سال خوبی است"),
        TranscriptSegment(2, 1.0, 2.0, "۲۵ درصد رشد داشتیم"),
    ]
    txt = segments_to_txt(segments)
    lines = txt.strip().splitlines()
    assert lines == ["1404 سال خوبی است", "۲۵ درصد رشد داشتیم"]


def test_utf8_bom_write_and_persian_filename(tmp_path: Path):
    out_file = tmp_path / "فایل آزمایشی فارسی.raw.srt"
    content = segments_to_srt([TranscriptSegment(1, 0.0, 1.5, "متن فارسی")])
    write_text_utf8(out_file, content, with_bom=True)

    raw_bytes = out_file.read_bytes()
    assert raw_bytes.startswith(b"\xef\xbb\xbf")
    parsed = parse_srt(out_file.read_text(encoding="utf-8-sig"))
    assert len(parsed) == 1
    assert parsed[0].text == "متن فارسی"


def test_validate_media_file(tmp_path: Path):
    missing_ok, _ = validate_media_file(tmp_path / "nope.mp3")
    assert missing_ok is False

    bad_ext = tmp_path / "notes.txt"
    bad_ext.write_text("hello", encoding="utf-8")
    assert validate_media_file(bad_ext)[0] is False

    empty_mp3 = tmp_path / "empty.mp3"
    empty_mp3.write_bytes(b"")
    assert validate_media_file(empty_mp3)[0] is False

    valid_mp3 = tmp_path / "صدای فارسی.mp3"
    valid_mp3.write_bytes(b"ID3" + b"\x00" * 128)
    assert validate_media_file(valid_mp3)[0] is True


def test_managed_temp_dir_cleans_up_on_exception():
    created_path = None
    with pytest.raises(RuntimeError):
        with managed_temp_dir("test_mb_") as tmp:
            created_path = tmp
            (tmp / "temp.wav").write_bytes(b"123")
            raise RuntimeError("simulated crash")
    assert created_path is not None
    assert not created_path.exists()
