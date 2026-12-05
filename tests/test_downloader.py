from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from interview_extractor.downloader import (
    build_ytdlp_subs_cmd,
    build_ytdlp_video_cmd,
    import_local,
)


class TestDownloader(unittest.TestCase):
    def test_build_ytdlp_video_cmd_mp4_1080p_no_hls(self) -> None:
        cmd = build_ytdlp_video_cmd(
            url="https://www.youtube.com/watch?v=Z8Ox3QArEYM",
            out_dir=Path("/tmp/work/Z8Ox3QArEYM"),
            start_offset_sec=1337,
            cookies_from_browser="chrome",
            cookies_file=None,
        )
        joined = " ".join(cmd)
        self.assertIn("--js-runtimes node", joined)
        self.assertIn("--cookies-from-browser chrome", joined)
        self.assertIn("--download-sections *1337-inf", joined)
        self.assertIn("--force-keyframes-at-cuts", joined)
        self.assertIn("height<=1080", joined)
        self.assertNotIn("web_safari", joined)
        self.assertNotIn("m3u8", joined)

    def test_build_ytdlp_video_cmd_cookies_file_and_no_offset(self) -> None:
        cmd = build_ytdlp_video_cmd(
            url="https://www.youtube.com/watch?v=Z8Ox3QArEYM",
            out_dir=Path("/tmp/work/Z8Ox3QArEYM"),
            start_offset_sec=0,
            cookies_from_browser=None,
            cookies_file=Path("/tmp/cookies.txt"),
        )
        joined = " ".join(cmd)
        self.assertIn("--cookies /tmp/cookies.txt", joined)
        self.assertNotIn("--cookies-from-browser", joined)
        self.assertNotIn("--download-sections", joined)

    def test_build_ytdlp_subs_cmd(self) -> None:
        cmd = build_ytdlp_subs_cmd(
            url="https://www.youtube.com/watch?v=Z8Ox3QArEYM",
            out_dir=Path("/tmp/work/Z8Ox3QArEYM"),
            cookies_from_browser="chrome",
            cookies_file=None,
        )
        joined = " ".join(cmd)
        self.assertIn("--skip-download", joined)
        self.assertIn("--write-subs", joined)
        self.assertIn("--write-auto-subs", joined)
        self.assertIn("ru-orig,ru,en-orig,en", joined)

    def test_select_best_srt_respects_priority(self) -> None:
        from interview_extractor.downloader import _select_best_srt

        with tempfile.TemporaryDirectory() as tmp:
            out_dir = Path(tmp)
            (out_dir / "raw_subs.ru.srt").write_text("ru", encoding="utf-8")
            (out_dir / "raw_subs.en-orig.srt").write_text("en", encoding="utf-8")
            picked = _select_best_srt(out_dir, "en-orig,ru")
            self.assertEqual(picked.name, "raw_subs.en-orig.srt")

    def test_import_local_creates_meta_and_copies_files(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            src_video = tmp_path / "src.mp4"
            src_srt = tmp_path / "src.srt"
            src_video.write_bytes(b"fake-mp4")
            src_srt.write_text(
                "1\n00:00:01,000 --> 00:00:03,000\nПривет\n",
                encoding="utf-8",
            )
            work_root = tmp_path / "interviews"
            with patch(
                "interview_extractor.downloader.probe_duration_sec",
                return_value=1234.5,
            ):
                meta = import_local(
                    video_path=src_video,
                    srt_path=src_srt,
                    url="https://www.youtube.com/live/Z8Ox3QArEYM?t=1337",
                    title="Wildberries Java Middle",
                    work_root=work_root,
                    start_offset_sec=None,
                    shift_subtitles=False,
                    move_files=False,
                )

            target_dir = work_root / "Z8Ox3QArEYM"
            self.assertTrue((target_dir / "video.mp4").exists())
            self.assertTrue((target_dir / "subs.srt").exists())
            self.assertTrue((target_dir / "meta.json").exists())
            saved = json.loads((target_dir / "meta.json").read_text(encoding="utf-8"))
            self.assertEqual(saved["video_id"], "Z8Ox3QArEYM")
            self.assertEqual(saved["start_offset_sec"], 1337)
            self.assertEqual(saved["duration_sec"], 1234.5)
            self.assertEqual(meta["title"], "Wildberries Java Middle")


if __name__ == "__main__":
    unittest.main()
