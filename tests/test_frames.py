from __future__ import annotations

import json
import subprocess
import tempfile
import unittest
from pathlib import Path

from interview_extractor.frames import (
    downsample_indices,
    extract_frames,
    parse_showinfo_pts,
)


class TestFrames(unittest.TestCase):
    def test_downsample_indices_keeps_endpoints(self) -> None:
        self.assertEqual(downsample_indices(5, 10), [0, 1, 2, 3, 4])
        picked = downsample_indices(20, 6)
        self.assertEqual(len(picked), 6)
        self.assertEqual(picked[0], 0)
        self.assertEqual(picked[-1], 19)
        self.assertEqual(picked, sorted(set(picked)))

    def test_parse_showinfo_pts(self) -> None:
        stderr = (
            "[Parsed_showinfo_1 @ 0x1] n:   0 pts:  12000 pts_time:0.500000 pos:123\n"
            "[Parsed_showinfo_1 @ 0x1] n:   1 pts:  48000 pts_time:2.250000 pos:456\n"
        )
        self.assertEqual(parse_showinfo_pts(stderr), [0.5, 2.25])

    def test_extract_frames_integration_on_synthetic_mp4(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            video = tmp_path / "synth.mp4"
            # Generate 4s MP4 with two contrasting colors (red 0-2s, blue 2-4s)
            cmd = [
                "ffmpeg",
                "-y",
                "-v",
                "error",
                "-f",
                "lavfi",
                "-i",
                "color=c=red:s=320x180:d=2:r=15",
                "-f",
                "lavfi",
                "-i",
                "color=c=blue:s=320x180:d=2:r=15",
                "-filter_complex",
                "[0:v][1:v]concat=n=2:v=1:a=0[v]",
                "-map",
                "[v]",
                "-c:v",
                "libx264",
                "-pix_fmt",
                "yuv420p",
                "-movflags",
                "+faststart",
                str(video),
            ]
            subprocess.run(cmd, check=True)

            out_dir = tmp_path / "frames"
            manifest = extract_frames(
                video_path=video,
                start_sec=0.0,
                end_sec=4.0,
                out_dir=out_dir,
                question_id="Q1",
                start_offset_sec=1337,
                max_frames=6,
                scene_threshold=0.05,
                periodic_interval=2.0,
            )

            self.assertGreaterEqual(len(manifest["frames"]), 2)
            self.assertLessEqual(len(manifest["frames"]), 6)
            manifest_file = out_dir / "frames_manifest.json"
            self.assertTrue(manifest_file.exists())
            saved = json.loads(manifest_file.read_text(encoding="utf-8"))
            self.assertEqual(saved["question_id"], "Q1")
            first = saved["frames"][0]
            self.assertTrue(Path(first["path"]).exists())
            self.assertGreaterEqual(first["abs_sec"], 1337)


if __name__ == "__main__":
    unittest.main()
