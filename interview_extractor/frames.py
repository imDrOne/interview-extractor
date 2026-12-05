from __future__ import annotations

import json
import re
import shutil
import subprocess
from pathlib import Path
from typing import Any, Dict, List

from interview_extractor.subtitles import format_mmss

SHOWINFO_PTS_RE = re.compile(r"pts_time:([0-9]+(?:\.[0-9]+)?)")


def downsample_indices(total: int, max_frames: int) -> List[int]:
    if total <= 0 or max_frames <= 0:
        return []
    if total <= max_frames:
        return list(range(total))
    if max_frames == 1:
        return [0]
    indices: List[int] = []
    for i in range(max_frames):
        idx = round(i * (total - 1) / (max_frames - 1))
        if idx not in indices:
            indices.append(idx)
    return indices


def parse_showinfo_pts(stderr: str) -> List[float]:
    return [float(m.group(1)) for m in SHOWINFO_PTS_RE.finditer(stderr)]


def _safe_q_prefix(question_id: str) -> str:
    cleaned = re.sub(r"[^A-Za-z0-9_-]+", "_", question_id.strip().lower())
    return cleaned or "q"


def _fmt_filename_ts(seconds: float) -> str:
    total = max(0, int(round(seconds)))
    h, rem = divmod(total, 3600)
    m, s = divmod(rem, 60)
    if h > 0:
        return f"{h:02d}h{m:02d}m{s:02d}s"
    return f"{m:02d}m{s:02d}s"


def extract_frames(
    video_path: Path,
    start_sec: float,
    end_sec: float,
    out_dir: Path,
    question_id: str,
    start_offset_sec: int = 0,
    max_frames: int = 12,
    scene_threshold: float = 0.025,
    periodic_interval: float = 25.0,
) -> Dict[str, Any]:
    if end_sec < start_sec:
        raise ValueError(f"end_sec ({end_sec}) must be >= start_sec ({start_sec})")

    out_dir.mkdir(parents=True, exist_ok=True)
    tmp_dir = out_dir / "_tmp_extract"
    if tmp_dir.exists():
        shutil.rmtree(tmp_dir)
    tmp_dir.mkdir(parents=True, exist_ok=True)

    duration = max(0.5, end_sec - start_sec)
    vf = (
        f"select='eq(n,0)+gt(scene,{scene_threshold})+"
        f"isnan(prev_selected_t)+gte(t-prev_selected_t,{periodic_interval})',showinfo"
    )
    tmp_pattern = str(tmp_dir / "raw_%05d.jpg")
    cmd = [
        "ffmpeg",
        "-y",
        "-ss",
        f"{start_sec:.3f}",
        "-t",
        f"{duration:.3f}",
        "-i",
        str(video_path),
        "-vf",
        vf,
        "-fps_mode",
        "vfr",
        "-q:v",
        "3",
        tmp_pattern,
    ]
    proc = subprocess.run(cmd, check=True, capture_output=True, text=True)

    raw_files = sorted(tmp_dir.glob("raw_*.jpg"))
    pts_list = parse_showinfo_pts(proc.stderr)

    # Fallback: grab single frame at midpoint if scene filter produced nothing
    if not raw_files:
        mid = start_sec + duration / 2.0
        fallback_file = tmp_dir / "raw_00001.jpg"
        subprocess.run(
            [
                "ffmpeg",
                "-y",
                "-v",
                "error",
                "-ss",
                f"{mid:.3f}",
                "-i",
                str(video_path),
                "-frames:v",
                "1",
                "-q:v",
                "3",
                str(fallback_file),
            ],
            check=True,
        )
        raw_files = [fallback_file]
        pts_list = [duration / 2.0]

    # Align pts_list length with extracted files
    if len(pts_list) < len(raw_files):
        step = duration / max(1, len(raw_files))
        pts_list = [i * step for i in range(len(raw_files))]

    keep = downsample_indices(len(raw_files), max_frames)
    prefix = _safe_q_prefix(question_id)

    # Clear previously generated frames for this question_id in out_dir
    for old_file in out_dir.glob(f"{prefix}_*.jpg"):
        old_file.unlink(missing_ok=True)

    frames: List[Dict[str, Any]] = []
    used_names = set()
    for pos, idx in enumerate(keep, start=1):
        rel_sec = round(start_sec + pts_list[idx], 2)
        abs_sec = int(round(start_offset_sec + rel_sec))
        base_name = f"{prefix}_{_fmt_filename_ts(rel_sec)}"
        filename = f"{base_name}.jpg"
        if filename in used_names:
            filename = f"{base_name}_{pos:02d}.jpg"
        used_names.add(filename)

        dst = out_dir / filename
        shutil.move(str(raw_files[idx]), str(dst))
        frames.append(
            {
                "filename": filename,
                "path": str(dst),
                "rel_sec": rel_sec,
                "abs_sec": abs_sec,
                "mmss": format_mmss(rel_sec),
                "abs_mmss": format_mmss(abs_sec),
            }
        )

    shutil.rmtree(tmp_dir, ignore_errors=True)

    manifest: Dict[str, Any] = {
        "question_id": question_id,
        "video_path": str(video_path),
        "start_sec": start_sec,
        "end_sec": end_sec,
        "start_offset_sec": start_offset_sec,
        "frames": frames,
    }
    (out_dir / "frames_manifest.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    return manifest
