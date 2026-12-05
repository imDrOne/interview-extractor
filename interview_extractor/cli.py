from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import List, Optional

from interview_extractor.config import (
    DEFAULT_CONFIG_PATH,
    resolve_settings,
    save_config,
)
from interview_extractor.doctor import run_doctor
from interview_extractor.downloader import download_video, import_local
from interview_extractor.frames import extract_frames
from interview_extractor.obsidian import list_existing_questions, render_to_obsidian
from interview_extractor.schema import validate_analysis
from interview_extractor.subtitles import (
    chunk_transcript,
    normalize_srt_to_segments,
    parse_timestamp_value,
    render_transcript_text,
)


def _cmd_download(args: argparse.Namespace) -> int:
    settings = resolve_settings(
        cli_work_dir=args.work_dir,
        cli_browser=args.cookies_from_browser,
        cli_cookies=args.cookies,
    )
    offset = parse_timestamp_value(args.start_from) if args.start_from else None
    meta = download_video(
        url=args.url,
        work_root=settings.work_dir,
        start_offset_sec=offset,
        cookies_from_browser=settings.cookies_from_browser,
        cookies_file=settings.cookies_file,
    )
    print(json.dumps(meta, ensure_ascii=False, indent=2))
    return 0


def _cmd_import_local(args: argparse.Namespace) -> int:
    settings = resolve_settings(cli_work_dir=args.work_dir)
    offset = parse_timestamp_value(args.start_from) if args.start_from else None
    meta = import_local(
        video_path=Path(args.video).expanduser(),
        srt_path=Path(args.srt).expanduser(),
        url=args.url,
        title=args.title,
        work_root=settings.work_dir,
        start_offset_sec=offset,
        shift_subtitles=args.shift_srt,
        move_files=args.move,
        channel=args.channel or "",
    )
    print(json.dumps(meta, ensure_ascii=False, indent=2))
    return 0


def _cmd_prepare_transcript(args: argparse.Namespace) -> int:
    work_dir = Path(args.work_dir).expanduser()
    srt_path = work_dir / "subs.srt"
    if not srt_path.exists():
        print(f"Subtitle file not found: {srt_path}", file=sys.stderr)
        return 1
    segments = normalize_srt_to_segments(srt_path.read_text(encoding="utf-8"))
    transcript_path = work_dir / "transcript.txt"
    transcript_path.write_text(render_transcript_text(segments), encoding="utf-8")

    chunks = chunk_transcript(
        segments,
        chunk_seconds=args.chunk_minutes * 60,
        overlap_seconds=args.overlap_sec,
    )
    chunks_dir = work_dir / "chunks"
    chunks_dir.mkdir(parents=True, exist_ok=True)
    for old in chunks_dir.glob("chunk_*.txt"):
        old.unlink(missing_ok=True)

    chunk_index = []
    for ch in chunks:
        cpath = chunks_dir / f"chunk_{ch.index:02d}.txt"
        cpath.write_text(ch.text, encoding="utf-8")
        chunk_index.append(
            {
                "index": ch.index,
                "start_sec": round(ch.start_sec, 2),
                "end_sec": round(ch.end_sec, 2),
                "path": str(cpath),
            }
        )

    summary = {
        "work_dir": str(work_dir),
        "segments_count": len(segments),
        "transcript_path": str(transcript_path),
        "chunks_count": len(chunk_index),
        "chunks": chunk_index,
    }
    (work_dir / "chunks_manifest.json").write_text(
        json.dumps(summary, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    return 0


def _cmd_list_questions(args: argparse.Namespace) -> int:
    settings = resolve_settings(cli_vault=args.vault)
    catalog = list_existing_questions(settings.vault)
    print(json.dumps(catalog, ensure_ascii=False, indent=2))
    return 0


def _cmd_extract_frames(args: argparse.Namespace) -> int:
    work_dir = Path(args.work_dir).expanduser()
    meta_path = work_dir / "meta.json"
    meta = json.loads(meta_path.read_text(encoding="utf-8")) if meta_path.exists() else {}
    video_path = Path(meta.get("video_path") or (work_dir / "video.mp4"))
    offset = int(meta.get("start_offset_sec", 0))
    out_dir = work_dir / "frames" / args.question_id

    manifest = extract_frames(
        video_path=video_path,
        start_sec=args.start,
        end_sec=args.end,
        out_dir=out_dir,
        question_id=args.question_id,
        start_offset_sec=offset,
        max_frames=args.max_frames,
        scene_threshold=args.scene_threshold,
        periodic_interval=args.periodic_interval,
    )
    print(json.dumps(manifest, ensure_ascii=False, indent=2))
    return 0


def _cmd_validate(args: argparse.Namespace) -> int:
    path = Path(args.analysis_json).expanduser()
    data = json.loads(path.read_text(encoding="utf-8"))
    result = validate_analysis(data)
    output = {"valid": len(result.errors) == 0, "errors": result.errors, "warnings": result.warnings}
    print(json.dumps(output, ensure_ascii=False, indent=2))
    return 0 if output["valid"] else 1


def _cmd_render_obsidian(args: argparse.Namespace) -> int:
    settings = resolve_settings(cli_vault=args.vault)
    path = Path(args.analysis_json).expanduser()
    data = json.loads(path.read_text(encoding="utf-8"))
    val = validate_analysis(data)
    if val.errors:
        print(json.dumps({"valid": False, "errors": val.errors}, ensure_ascii=False, indent=2), file=sys.stderr)
        return 1
    frames_root = Path(args.frames_dir).expanduser() if args.frames_dir else (path.parent / "frames")
    if not frames_root.exists():
        frames_root = None
    rendered = render_to_obsidian(
        analysis=data,
        vault_dir=settings.vault,
        frames_root=frames_root,
    )
    print(json.dumps(rendered, ensure_ascii=False, indent=2))
    return 0


def _cmd_config(args: argparse.Namespace) -> int:
    cfg_path = Path(args.config_path).expanduser() if args.config_path else DEFAULT_CONFIG_PATH
    if any(v is not None for v in (args.vault, args.work_dir, args.browser, args.cookies)):
        save_config(
            config_path=cfg_path,
            vault=Path(args.vault) if args.vault else None,
            work_dir=Path(args.work_dir) if args.work_dir else None,
            cookies_from_browser=args.browser,
            cookies_file=Path(args.cookies) if args.cookies else None,
        )
    resolved = resolve_settings(config_path=cfg_path)
    print(json.dumps(resolved.to_dict(), ensure_ascii=False, indent=2))
    return 0


def _cmd_doctor(args: argparse.Namespace) -> int:
    settings = resolve_settings(cli_vault=args.vault, cli_work_dir=args.work_dir)
    report = run_doctor(settings)
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0 if report["ok"] else 1


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="interview-extractor",
        description="Deterministic toolkit for extracting Java interview notes into Obsidian",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    p_dl = sub.add_parser("download", help="Download YouTube MP4 (<=1080p) and shifted Russian SRT")
    p_dl.add_argument("url")
    p_dl.add_argument("--from", dest="start_from", default=None, help="Start timestamp (e.g. 1337 or 22:17)")
    p_dl.add_argument("--work-dir", default=None)
    p_dl.add_argument("--cookies-from-browser", default=None)
    p_dl.add_argument("--cookies", default=None)
    p_dl.set_defaults(func=_cmd_download)

    p_imp = sub.add_parser("import-local", help="Import an already downloaded MP4 + SRT into work_dir")
    p_imp.add_argument("--video", required=True)
    p_imp.add_argument("--srt", required=True)
    p_imp.add_argument("--url", required=True)
    p_imp.add_argument("--title", required=True)
    p_imp.add_argument("--channel", default="")
    p_imp.add_argument("--from", dest="start_from", default=None)
    p_imp.add_argument("--work-dir", default=None)
    p_imp.add_argument("--shift-srt", action="store_true", help="Shift SRT timestamps by --from offset")
    p_imp.add_argument("--move", action="store_true", help="Move files instead of copying")
    p_imp.set_defaults(func=_cmd_import_local)

    p_prep = sub.add_parser("prepare-transcript", help="Deduplicate SRT into compact transcript and chunks")
    p_prep.add_argument("work_dir")
    p_prep.add_argument("--chunk-minutes", type=int, default=12)
    p_prep.add_argument("--overlap-sec", type=int, default=60)
    p_prep.set_defaults(func=_cmd_prepare_transcript)

    p_list = sub.add_parser("list-questions", help="List existing canonical question cards in Obsidian vault")
    p_list.add_argument("--vault", default=None)
    p_list.set_defaults(func=_cmd_list_questions)

    p_fr = sub.add_parser("extract-frames", help="Extract unique scene-change frames from MP4 for a question")
    p_fr.add_argument("work_dir")
    p_fr.add_argument("--question-id", required=True)
    p_fr.add_argument("--start", type=float, required=True)
    p_fr.add_argument("--end", type=float, required=True)
    p_fr.add_argument("--max-frames", type=int, default=12)
    p_fr.add_argument("--scene-threshold", type=float, default=0.025)
    p_fr.add_argument("--periodic-interval", type=float, default=25.0)
    p_fr.set_defaults(func=_cmd_extract_frames)

    p_val = sub.add_parser("validate", help="Validate analysis.json against schema")
    p_val.add_argument("analysis_json")
    p_val.set_defaults(func=_cmd_validate)

    p_ren = sub.add_parser("render-obsidian", help="Render/merge analysis.json into Obsidian vault")
    p_ren.add_argument("analysis_json")
    p_ren.add_argument("--vault", default=None)
    p_ren.add_argument("--frames-dir", default=None)
    p_ren.set_defaults(func=_cmd_render_obsidian)

    p_cfg = sub.add_parser("config", help="View or save default vault, work_dir, and cookie settings")
    p_cfg.add_argument("--vault", default=None)
    p_cfg.add_argument("--work-dir", default=None)
    p_cfg.add_argument("--browser", default=None)
    p_cfg.add_argument("--cookies", default=None)
    p_cfg.add_argument("--config-path", default=None)
    p_cfg.add_argument("--show", action="store_true", help="Print resolved settings")
    p_cfg.set_defaults(func=_cmd_config)

    p_doc = sub.add_parser("doctor", help="Check required external tools (yt-dlp, ffmpeg, ffprobe, node/deno)")
    p_doc.add_argument("--vault", default=None)
    p_doc.add_argument("--work-dir", default=None)
    p_doc.set_defaults(func=_cmd_doctor)

    return parser


def main(argv: Optional[List[str]] = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    raise SystemExit(main())
