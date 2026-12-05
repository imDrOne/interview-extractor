from __future__ import annotations

import unittest

from interview_extractor.subtitles import (
    chunk_transcript,
    extract_video_id,
    format_mmss,
    normalize_srt_to_segments,
    parse_youtube_timestamp,
    render_transcript_text,
    shift_srt,
    shift_vtt,
)


class TestSubtitles(unittest.TestCase):
    def test_extract_video_id(self) -> None:
        self.assertEqual(
            extract_video_id("https://www.youtube.com/watch?v=Z8Ox3QArEYM&t=1337"),
            "Z8Ox3QArEYM",
        )
        self.assertEqual(
            extract_video_id("https://www.youtube.com/live/Z8Ox3QArEYM?si=Pc8bbg&t=1337"),
            "Z8Ox3QArEYM",
        )
        self.assertEqual(
            extract_video_id("https://youtu.be/Z8Ox3QArEYM?t=22m17s"),
            "Z8Ox3QArEYM",
        )
        with self.assertRaises(ValueError):
            extract_video_id("https://example.com/not-youtube")

    def test_parse_youtube_timestamp(self) -> None:
        self.assertEqual(
            parse_youtube_timestamp("https://www.youtube.com/live/Z8Ox3QArEYM?si=abc&t=1337"),
            1337,
        )
        self.assertEqual(
            parse_youtube_timestamp("https://youtu.be/Z8Ox3QArEYM?t=22m17s"),
            1337,
        )
        self.assertEqual(
            parse_youtube_timestamp("https://youtu.be/Z8Ox3QArEYM?t=1h2m3s"),
            3723,
        )
        self.assertEqual(
            parse_youtube_timestamp("https://www.youtube.com/watch?v=Z8Ox3QArEYM"),
            0,
        )

    def test_shift_srt_precise(self) -> None:
        raw = (
            "1\n"
            "00:22:11,039 --> 00:22:16,640\n"
            "до среза\n\n"
            "2\n"
            "00:22:13,679 --> 00:22:19,039\n"
            "пересекает срез\n\n"
            "3\n"
            "00:22:19,039 --> 00:22:24,840\n"
            "после среза\n"
        )
        shifted = shift_srt(raw, 1337_000)
        self.assertNotIn("до среза", shifted)
        self.assertIn("1\n00:00:00,000 --> 00:00:02,039\nпересекает срез", shifted)
        self.assertIn("2\n00:00:02,039 --> 00:00:07,840\nпосле среза", shifted)

    def test_shift_vtt_shifts_inline_word_timestamps(self) -> None:
        raw = (
            "WEBVTT\n"
            "Kind: captions\n"
            "Language: ru\n\n"
            "00:22:16.640 --> 00:22:19.039 align:start position:0%\n"
            "А-э,<00:22:17.200><c> и</c>\n"
        )
        shifted = shift_vtt(raw, 1337_000)
        self.assertIn("00:00:00.000 --> 00:00:02.039 align:start position:0%", shifted)
        self.assertIn("А-э,<00:00:00.200><c> и</c>", shifted)

    def test_normalize_srt_deduplicates_and_groups(self) -> None:
        srt = (
            "1\n"
            "00:00:01,000 --> 00:00:04,000\n"
            "Привет, давай начнём\n\n"
            "2\n"
            "00:00:02,500 --> 00:00:06,000\n"
            "Привет, давай начнём\n"
            "первый вопрос про Java.\n\n"
            "3\n"
            "00:00:06,500 --> 00:00:09,000\n"
            ">> Хорошо, слушаю.\n"
        )
        segments = normalize_srt_to_segments(srt)
        text = render_transcript_text(segments)
        self.assertEqual(text.count("Привет, давай начнём"), 1)
        self.assertIn("первый вопрос про Java.", text)
        self.assertIn("[00:06] >> Хорошо, слушаю.", text)

    def test_chunk_transcript_with_overlap(self) -> None:
        srt_blocks = []
        for idx in range(1, 25):
            start_s = (idx - 1) * 60
            end_s = start_s + 50
            srt_blocks.append(
                f"{idx}\n"
                f"00:{start_s // 60:02d}:{start_s % 60:02d},000 --> "
                f"00:{end_s // 60:02d}:{end_s % 60:02d},000\n"
                f">> Реплика номер {idx}\n"
            )
        segments = normalize_srt_to_segments("\n".join(srt_blocks))
        chunks = chunk_transcript(segments, chunk_seconds=600, overlap_seconds=60)
        self.assertGreaterEqual(len(chunks), 3)
        # Check overlap between chunk 0 and chunk 1
        self.assertGreater(chunks[0].end_sec, chunks[1].start_sec)
        self.assertEqual(format_mmss(1337), "22:17")


if __name__ == "__main__":
    unittest.main()
