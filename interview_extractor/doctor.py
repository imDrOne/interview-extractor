from __future__ import annotations

import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional

from interview_extractor.config import Settings


def _first_line(text: str) -> str:
    for line in text.splitlines():
        line = line.strip()
        if line:
            return line
    return ""


def _probe_binary(name: str, version_arg: str) -> Dict[str, Any]:
    path = shutil.which(name)
    if not path:
        return {"name": name, "ok": False, "path": None, "version": None}
    try:
        proc = subprocess.run(
            [path, version_arg],
            capture_output=True,
            text=True,
            check=False,
            timeout=20,
        )
        ver = _first_line(proc.stdout) or _first_line(proc.stderr)
        return {
            "name": name,
            "ok": proc.returncode == 0,
            "path": path,
            "version": ver,
        }
    except (OSError, subprocess.SubprocessError) as exc:
        return {"name": name, "ok": False, "path": path, "version": str(exc)}


def run_doctor(settings: Settings) -> Dict[str, Any]:
    checks: List[Dict[str, Any]] = []
    hints: List[str] = []

    py_ok = sys.version_info >= (3, 9)
    checks.append(
        {
            "name": "python3",
            "ok": py_ok,
            "path": sys.executable,
            "version": f"{sys.version_info.major}.{sys.version_info.minor}.{sys.version_info.micro}",
        }
    )
    if not py_ok:
        hints.append("Install Python 3.9 or newer.")

    ytdlp = _probe_binary("yt-dlp", "--version")
    checks.append(ytdlp)
    if not ytdlp["ok"]:
        hints.append(
            "Install the official yt-dlp release binary (see README): "
            "https://github.com/yt-dlp/yt-dlp#installation"
        )

    ffmpeg = _probe_binary("ffmpeg", "-version")
    checks.append(ffmpeg)
    if not ffmpeg["ok"]:
        hints.append("Install ffmpeg (e.g. `brew install ffmpeg` on macOS or `sudo apt install ffmpeg`).")

    ffprobe = _probe_binary("ffprobe", "-version")
    checks.append(ffprobe)
    if not ffprobe["ok"]:
        hints.append("Install ffprobe (bundled with ffmpeg).")

    node = _probe_binary("node", "--version")
    deno = _probe_binary("deno", "--version")
    js_ok = node["ok"] or deno["ok"]
    js_runtime: Optional[Dict[str, Any]] = node if node["ok"] else (deno if deno["ok"] else None)
    checks.append(
        {
            "name": "js_runtime",
            "ok": js_ok,
            "path": js_runtime["path"] if js_runtime else None,
            "version": (
                f"{js_runtime['name']} {js_runtime['version']}" if js_runtime else None
            ),
        }
    )
    if not js_ok:
        hints.append(
            "Install Node.js or Deno so yt-dlp can solve YouTube JS challenges (--js-runtimes node)."
        )

    checks.append(
        {
            "name": "output_dir",
            "ok": settings.output_dir.exists(),
            "path": str(settings.output_dir),
            "format": settings.output_format,
            "configured": settings.config_path.exists(),
        }
    )
    if not settings.output_dir.exists():
        hints.append(
            f"Notes output directory does not exist yet ({settings.output_dir}). "
            "Set yours via: interview-extractor config --output-dir /path/to/notes --format plain"
        )

    checks.append(
        {
            "name": "work_dir",
            "ok": True,
            "path": str(settings.work_dir),
            "exists": settings.work_dir.exists(),
        }
    )

    required_ok = all(
        c["ok"] for c in checks if c["name"] in ("python3", "yt-dlp", "ffmpeg", "ffprobe", "js_runtime")
    )
    return {
        "ok": required_ok,
        "checks": checks,
        "settings": settings.to_dict(),
        "hints": hints,
    }
