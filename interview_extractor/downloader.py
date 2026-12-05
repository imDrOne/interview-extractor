from __future__ import annotations

import json
import shutil
import subprocess
from datetime import date
from pathlib import Path
from typing import Any, Dict, List, Optional

from interview_extractor.config import DEFAULT_SUB_LANGS, DEFAULT_WORK_DIR
from interview_extractor.subtitles import (
    extract_video_id,
    parse_youtube_timestamp,
    shift_srt,
)

DEFAULT_WORK_ROOT = DEFAULT_WORK_DIR

MP4_1080P_FORMAT = (
    "bv*[height<=1080][vcodec^=avc1][ext=mp4]+ba[acodec^=mp4a][ext=m4a]/"
    "bv*[height<=1080][ext=mp4]+ba[ext=m4a]/"
    "b[height<=1080][ext=mp4]/"
    "bv*[height<=1080]+ba/"
    "b[height<=1080]"
)


def _auth_args(
    cookies_from_browser: Optional[str],
    cookies_file: Optional[Path],
) -> List[str]:
    if cookies_file is not None:
        return ["--cookies", str(cookies_file)]
    if cookies_from_browser:
        return ["--cookies-from-browser", cookies_from_browser]
    return []


def build_ytdlp_video_cmd(
    url: str,
    out_dir: Path,
    start_offset_sec: int = 0,
    cookies_from_browser: Optional[str] = "chrome",
    cookies_file: Optional[Path] = None,
) -> List[str]:
    cmd: List[str] = [
        "yt-dlp",
        "--js-runtimes",
        "node",
        *_auth_args(cookies_from_browser, cookies_file),
        "-f",
        MP4_1080P_FORMAT,
        "--merge-output-format",
        "mp4",
        "--remux-video",
        "mp4",
        "--postprocessor-args",
        "Merger+ffmpeg_o:-movflags +faststart",
    ]
    if start_offset_sec > 0:
        cmd.extend(
            [
                "--download-sections",
                f"*{start_offset_sec}-inf",
                "--force-keyframes-at-cuts",
            ]
        )
    cmd.extend(["-P", str(out_dir), "-o", "video.%(ext)s", url])
    return cmd


def build_ytdlp_subs_cmd(
    url: str,
    out_dir: Path,
    cookies_from_browser: Optional[str] = "chrome",
    cookies_file: Optional[Path] = None,
    sub_langs: str = DEFAULT_SUB_LANGS,
) -> List[str]:
    return [
        "yt-dlp",
        "--js-runtimes",
        "node",
        *_auth_args(cookies_from_browser, cookies_file),
        "--skip-download",
        "--write-subs",
        "--write-auto-subs",
        "--sub-langs",
        sub_langs,
        "--sub-format",
        "srt",
        "-P",
        str(out_dir),
        "-o",
        "raw_subs.%(ext)s",
        url,
    ]


def probe_duration_sec(video_path: Path) -> float:
    proc = subprocess.run(
        [
            "ffprobe",
            "-v",
            "error",
            "-show_entries",
            "format=duration",
            "-of",
            "default=noprint_wrappers=1:nokey=1",
            str(video_path),
        ],
        check=True,
        capture_output=True,
        text=True,
    )
    raw = proc.stdout.strip()
    return round(float(raw), 3) if raw else 0.0


def fetch_video_metadata(
    url: str,
    cookies_from_browser: Optional[str] = "chrome",
    cookies_file: Optional[Path] = None,
) -> Dict[str, Any]:
    cmd = [
        "yt-dlp",
        "--js-runtimes",
        "node",
        *_auth_args(cookies_from_browser, cookies_file),
        "--skip-download",
        "--print",
        "%(.{id,title,channel,upload_date})#j",
        url,
    ]
    proc = subprocess.run(cmd, check=True, capture_output=True, text=True)
    for line in reversed(proc.stdout.splitlines()):
        line = line.strip()
        if line.startswith("{") and line.endswith("}"):
            return json.loads(line)
    return {}


def _select_best_srt(
    out_dir: Path,
    sub_langs: str = DEFAULT_SUB_LANGS,
) -> Optional[Path]:
    for lang in [item.strip() for item in sub_langs.split(",") if item.strip()]:
        candidate = out_dir / f"raw_subs.{lang}.srt"
        if candidate.exists():
            return candidate
    srts = sorted(out_dir.glob("raw_subs*.srt"))
    return srts[0] if srts else None


def download_video(
    url: str,
    work_root: Path = DEFAULT_WORK_ROOT,
    start_offset_sec: Optional[int] = None,
    cookies_from_browser: Optional[str] = "chrome",
    cookies_file: Optional[Path] = None,
    sub_langs: str = DEFAULT_SUB_LANGS,
) -> Dict[str, Any]:
    video_id = extract_video_id(url)
    offset = parse_youtube_timestamp(url) if start_offset_sec is None else start_offset_sec
    out_dir = work_root / video_id
    out_dir.mkdir(parents=True, exist_ok=True)

    canonical_url = f"https://www.youtube.com/watch?v={video_id}"
    yt_meta = fetch_video_metadata(
        canonical_url,
        cookies_from_browser=cookies_from_browser,
        cookies_file=cookies_file,
    )

    video_cmd = build_ytdlp_video_cmd(
        url=canonical_url,
        out_dir=out_dir,
        start_offset_sec=offset,
        cookies_from_browser=cookies_from_browser,
        cookies_file=cookies_file,
    )
    subprocess.run(video_cmd, check=True)

    subs_cmd = build_ytdlp_subs_cmd(
        url=canonical_url,
        out_dir=out_dir,
        cookies_from_browser=cookies_from_browser,
        cookies_file=cookies_file,
        sub_langs=sub_langs,
    )
    subprocess.run(subs_cmd, check=True)

    best_srt = _select_best_srt(out_dir, sub_langs=sub_langs)
    if best_srt is None:
        raise FileNotFoundError(
            f"No subtitles matching '{sub_langs}' were downloaded into {out_dir}"
        )

    raw_text = best_srt.read_text(encoding="utf-8")
    final_srt_text = shift_srt(raw_text, offset * 1000) if offset > 0 else raw_text
    srt_path = out_dir / "subs.srt"
    srt_path.write_text(final_srt_text, encoding="utf-8")
    for temp_srt in out_dir.glob("raw_subs*.srt"):
        temp_srt.unlink(missing_ok=True)

    video_path = out_dir / "video.mp4"
    duration_sec = probe_duration_sec(video_path)

    meta: Dict[str, Any] = {
        "video_id": video_id,
        "title": yt_meta.get("title") or video_id,
        "channel": yt_meta.get("channel") or "",
        "upload_date": yt_meta.get("upload_date") or "",
        "imported_date": date.today().isoformat(),
        "source_url": canonical_url,
        "start_offset_sec": offset,
        "duration_sec": duration_sec,
        "video_path": str(video_path),
        "srt_path": str(srt_path),
    }
    (out_dir / "meta.json").write_text(
        json.dumps(meta, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    return meta


def import_local(
    video_path: Path,
    srt_path: Path,
    url: str,
    title: str,
    work_root: Path = DEFAULT_WORK_ROOT,
    start_offset_sec: Optional[int] = None,
    shift_subtitles: bool = False,
    move_files: bool = False,
    channel: str = "",
) -> Dict[str, Any]:
    video_id = extract_video_id(url)
    offset = parse_youtube_timestamp(url) if start_offset_sec is None else start_offset_sec
    out_dir = work_root / video_id
    out_dir.mkdir(parents=True, exist_ok=True)

    dst_video = out_dir / "video.mp4"
    dst_srt = out_dir / "subs.srt"

    if video_path.resolve() != dst_video.resolve():
        if move_files:
            shutil.move(str(video_path), str(dst_video))
        else:
            shutil.copy2(str(video_path), str(dst_video))

    raw_srt = srt_path.read_text(encoding="utf-8")
    if shift_subtitles and offset > 0:
        dst_srt.write_text(shift_srt(raw_srt, offset * 1000), encoding="utf-8")
    elif srt_path.resolve() != dst_srt.resolve():
        dst_srt.write_text(raw_srt, encoding="utf-8")

    if move_files and srt_path.resolve() != dst_srt.resolve() and srt_path.exists():
        srt_path.unlink()

    duration_sec = probe_duration_sec(dst_video)
    meta: Dict[str, Any] = {
        "video_id": video_id,
        "title": title,
        "channel": channel,
        "upload_date": "",
        "imported_date": date.today().isoformat(),
        "source_url": f"https://www.youtube.com/watch?v={video_id}",
        "start_offset_sec": offset,
        "duration_sec": duration_sec,
        "video_path": str(dst_video),
        "srt_path": str(dst_srt),
    }
    (out_dir / "meta.json").write_text(
        json.dumps(meta, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    return meta
