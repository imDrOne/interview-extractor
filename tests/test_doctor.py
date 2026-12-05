from __future__ import annotations

import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from interview_extractor.config import Settings
from interview_extractor.doctor import run_doctor


class TestDoctor(unittest.TestCase):
    def test_doctor_ok_when_all_dependencies_present(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            out_dir = tmp_path / "notes"
            out_dir.mkdir()
            work_dir = tmp_path / "work"
            work_dir.mkdir()
            settings = Settings(
                output_dir=out_dir,
                output_format="plain",
                work_dir=work_dir,
                cookies_from_browser="chrome",
                cookies_file=None,
                sub_langs="ru-orig,ru,en-orig,en",
                topics=None,
                config_path=tmp_path / "config.json",
            )

            def fake_which(name: str):
                if name in ("yt-dlp", "ffmpeg", "ffprobe", "node"):
                    return f"/usr/local/bin/{name}"
                return None

            def fake_run(cmd, **kwargs):
                exe = Path(cmd[0]).name
                out = {
                    "yt-dlp": "2026.11.23\n",
                    "ffmpeg": "ffmpeg version 7.1 Copyright\n",
                    "ffprobe": "ffprobe version 7.1 Copyright\n",
                    "node": "v22.0.0\n",
                }[exe]
                return subprocess.CompletedProcess(cmd, 0, stdout=out, stderr="")

            with patch("interview_extractor.doctor.shutil.which", side_effect=fake_which), patch(
                "interview_extractor.doctor.subprocess.run", side_effect=fake_run
            ):
                report = run_doctor(settings)

            self.assertTrue(report["ok"])
            self.assertEqual(report["hints"], [])
            names = {c["name"]: c for c in report["checks"]}
            self.assertTrue(names["yt-dlp"]["ok"])
            self.assertTrue(names["js_runtime"]["ok"])
            self.assertEqual(names["output_dir"]["format"], "plain")

    def test_doctor_fails_with_hints_when_ytdlp_and_js_missing(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            settings = Settings(
                output_dir=tmp_path / "missing-notes",
                output_format="plain",
                work_dir=tmp_path / "missing-work",
                cookies_from_browser="chrome",
                cookies_file=None,
                sub_langs="ru-orig,ru,en-orig,en",
                topics=None,
                config_path=tmp_path / "config.json",
            )

            def fake_which(name: str):
                if name in ("ffmpeg", "ffprobe"):
                    return f"/usr/local/bin/{name}"
                return None

            def fake_run(cmd, **kwargs):
                return subprocess.CompletedProcess(cmd, 0, stdout="version 7.1\n", stderr="")

            with patch("interview_extractor.doctor.shutil.which", side_effect=fake_which), patch(
                "interview_extractor.doctor.subprocess.run", side_effect=fake_run
            ):
                report = run_doctor(settings)

            self.assertFalse(report["ok"])
            self.assertGreaterEqual(len(report["hints"]), 2)


if __name__ == "__main__":
    unittest.main()
