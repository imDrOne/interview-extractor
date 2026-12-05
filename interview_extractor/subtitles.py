from __future__ import annotations

import re
from dataclasses import dataclass
from typing import List, Optional
from urllib.parse import parse_qs, urlparse

SRT_TS_RE = re.compile(r"(\d{2}):(\d{2}):(\d{2}),(\d{3})")
VTT_TS_RE = re.compile(r"(\d{2}):(\d{2}):(\d{2})\.(\d{3})")
TAG_RE = re.compile(r"<[^>]+>")
HMS_RE = re.compile(r"^(?:(\d+)h)?(?:(\d+)m)?(?:(\d+)s?)?$")
YT_ID_RE = re.compile(r"^[A-Za-z0-9_-]{11}$")


@dataclass(frozen=True)
class SrtCue:
    start_ms: int
    end_ms: int
    lines: List[str]


@dataclass(frozen=True)
class TranscriptSegment:
    start_sec: float
    end_sec: float
    text: str


@dataclass(frozen=True)
class TranscriptChunk:
    index: int
    start_sec: float
    end_sec: float
    text: str


def _to_ms(h: str, m: str, s: str, ms: str) -> int:
    return ((int(h) * 3600 + int(m) * 60 + int(s)) * 1000) + int(ms)


def format_srt_ms(ms: int) -> str:
    ms = max(0, ms)
    s, rem_ms = divmod(ms, 1000)
    m, s = divmod(s, 60)
    h, m = divmod(m, 60)
    return f"{h:02d}:{m:02d}:{s:02d},{rem_ms:03d}"


def format_vtt_ms(ms: int) -> str:
    ms = max(0, ms)
    s, rem_ms = divmod(ms, 1000)
    m, s = divmod(s, 60)
    h, m = divmod(m, 60)
    return f"{h:02d}:{m:02d}:{s:02d}.{rem_ms:03d}"


def format_mmss(seconds: float) -> str:
    total = max(0, int(seconds))
    h, rem = divmod(total, 3600)
    m, s = divmod(rem, 60)
    if h > 0:
        return f"{h:02d}:{m:02d}:{s:02d}"
    return f"{m:02d}:{s:02d}"


def extract_video_id(url: str) -> str:
    parsed = urlparse(url.strip())
    host = parsed.netloc.lower()
    if host.startswith("www."):
        host = host[4:]
    if host in ("youtube.com", "m.youtube.com"):
        qs = parse_qs(parsed.query)
        if "v" in qs and qs["v"]:
            candidate = qs["v"][0]
            if YT_ID_RE.match(candidate):
                return candidate
        parts = [p for p in parsed.path.split("/") if p]
        if len(parts) >= 2 and parts[0] in ("live", "shorts", "embed"):
            if YT_ID_RE.match(parts[1]):
                return parts[1]
    elif host == "youtu.be":
        parts = [p for p in parsed.path.split("/") if p]
        if parts and YT_ID_RE.match(parts[0]):
            return parts[0]
    raise ValueError(f"Could not extract YouTube video ID from URL: {url}")


def parse_timestamp_value(raw: str) -> int:
    val = raw.strip().lower()
    if not val:
        return 0
    if val.isdigit():
        return int(val)
    if ":" in val:
        parts = [int(p) for p in val.split(":")]
        if len(parts) == 2:
            return parts[0] * 60 + parts[1]
        if len(parts) == 3:
            return parts[0] * 3600 + parts[1] * 60 + parts[2]
    m = HMS_RE.match(val)
    if m and any(m.groups()):
        h = int(m.group(1) or 0)
        mins = int(m.group(2) or 0)
        secs = int(m.group(3) or 0)
        return h * 3600 + mins * 60 + secs
    raise ValueError(f"Unsupported timestamp format: {raw}")


def parse_youtube_timestamp(url: str) -> int:
    parsed = urlparse(url.strip())
    qs = parse_qs(parsed.query)
    for key in ("t", "start"):
        if key in qs and qs[key]:
            return parse_timestamp_value(qs[key][0])
    return 0


def parse_srt(text: str) -> List[SrtCue]:
    blocks = re.split(r"\r?\n\r?\n", text.strip())
    cues: List[SrtCue] = []
    for block in blocks:
        lines = block.splitlines()
        if len(lines) < 2:
            continue
        ts_idx = 1 if "-->" in lines[1] else (0 if "-->" in lines[0] else -1)
        if ts_idx < 0:
            continue
        matches = list(SRT_TS_RE.finditer(lines[ts_idx]))
        if len(matches) != 2:
            continue
        start_ms = _to_ms(*matches[0].groups())
        end_ms = _to_ms(*matches[1].groups())
        body = [line.strip() for line in lines[ts_idx + 1:] if line.strip()]
        if body:
            cues.append(SrtCue(start_ms=start_ms, end_ms=end_ms, lines=body))
    return cues


def shift_srt(text: str, offset_ms: int) -> str:
    blocks = re.split(r"\r?\n\r?\n", text.strip())
    out_blocks: List[str] = []
    idx = 1
    for block in blocks:
        lines = block.splitlines()
        if len(lines) < 2:
            continue
        ts_idx = 1 if "-->" in lines[1] else (0 if "-->" in lines[0] else -1)
        if ts_idx < 0:
            continue
        ts_line = lines[ts_idx]
        matches = list(SRT_TS_RE.finditer(ts_line))
        if len(matches) != 2:
            continue
        start_ms = _to_ms(*matches[0].groups()) - offset_ms
        end_ms = _to_ms(*matches[1].groups()) - offset_ms
        if end_ms <= 0:
            continue
        new_start = format_srt_ms(max(0, start_ms))
        new_end = format_srt_ms(end_ms)
        suffix = ts_line[matches[1].end():]
        body = lines[ts_idx + 1:]
        if not body:
            continue
        out_blocks.append("\n".join([str(idx), f"{new_start} --> {new_end}{suffix}", *body]))
        idx += 1
    return ("\n\n".join(out_blocks) + "\n") if out_blocks else ""


def shift_vtt(text: str, offset_ms: int) -> str:
    lines = text.splitlines()
    header_lines: List[str] = []
    i = 0
    while i < len(lines) and "-->" not in lines[i]:
        header_lines.append(lines[i])
        i += 1
    rest = "\n".join(lines[i:])
    blocks = re.split(r"\r?\n\r?\n", rest.strip()) if rest.strip() else []
    out_blocks: List[str] = []
    for block in blocks:
        b_lines = block.splitlines()
        if not b_lines or "-->" not in b_lines[0]:
            continue
        ts_line = b_lines[0]
        matches = list(VTT_TS_RE.finditer(ts_line))
        if len(matches) < 2:
            continue
        start_ms = _to_ms(*matches[0].groups()) - offset_ms
        end_ms = _to_ms(*matches[1].groups()) - offset_ms
        if end_ms <= 0:
            continue
        new_start = format_vtt_ms(max(0, start_ms))
        new_end = format_vtt_ms(end_ms)
        suffix = ts_line[matches[1].end():]
        new_body = [
            VTT_TS_RE.sub(
                lambda m: format_vtt_ms(max(0, _to_ms(*m.groups()) - offset_ms)),
                line,
            )
            for line in b_lines[1:]
        ]
        out_blocks.append("\n".join([f"{new_start} --> {new_end}{suffix}", *new_body]))
    header = "\n".join(header_lines).rstrip()
    if not out_blocks:
        return header + "\n"
    return header + "\n\n" + "\n\n".join(out_blocks) + "\n"


def _clean_line(line: str) -> str:
    cleaned = TAG_RE.sub("", line)
    cleaned = re.sub(r"\s+", " ", cleaned).strip()
    return cleaned


def normalize_srt_to_segments(
    srt_text: str,
    max_segment_chars: int = 280,
    max_segment_seconds: float = 20.0,
) -> List[TranscriptSegment]:
    cues = parse_srt(srt_text)
    seen_recent: List[str] = []
    raw_items: List[TranscriptSegment] = []

    for cue in cues:
        new_parts: List[str] = []
        for raw_line in cue.lines:
            cleaned = _clean_line(raw_line)
            if not cleaned:
                continue
            if cleaned in seen_recent[-4:]:
                continue
            new_parts.append(cleaned)
            seen_recent.append(cleaned)
            if len(seen_recent) > 12:
                seen_recent = seen_recent[-12:]
        if not new_parts:
            continue
        joined = " ".join(new_parts)
        raw_items.append(
            TranscriptSegment(
                start_sec=cue.start_ms / 1000.0,
                end_sec=cue.end_ms / 1000.0,
                text=joined,
            )
        )

    merged: List[TranscriptSegment] = []
    cur_start: Optional[float] = None
    cur_end: float = 0.0
    cur_parts: List[str] = []

    def flush() -> None:
        nonlocal cur_start, cur_end, cur_parts
        if cur_start is not None and cur_parts:
            merged.append(
                TranscriptSegment(
                    start_sec=cur_start,
                    end_sec=cur_end,
                    text=" ".join(cur_parts),
                )
            )
        cur_start = None
        cur_end = 0.0
        cur_parts = []

    for item in raw_items:
        starts_speaker = item.text.startswith(">>")
        if cur_start is None:
            cur_start = item.start_sec
            cur_end = item.end_sec
            cur_parts = [item.text]
            continue

        cur_text_len = sum(len(p) + 1 for p in cur_parts)
        span_sec = item.start_sec - cur_start
        gap_sec = item.start_sec - cur_end

        if (
            starts_speaker
            or gap_sec > 3.5
            or span_sec >= max_segment_seconds
            or cur_text_len + len(item.text) > max_segment_chars
        ):
            flush()
            cur_start = item.start_sec
            cur_end = item.end_sec
            cur_parts = [item.text]
        else:
            cur_parts.append(item.text)
            cur_end = max(cur_end, item.end_sec)

    flush()
    return merged


def render_transcript_text(segments: List[TranscriptSegment]) -> str:
    return "\n".join(f"[{format_mmss(seg.start_sec)}] {seg.text}" for seg in segments) + (
        "\n" if segments else ""
    )


def chunk_transcript(
    segments: List[TranscriptSegment],
    chunk_seconds: int = 720,
    overlap_seconds: int = 60,
) -> List[TranscriptChunk]:
    if not segments:
        return []
    if chunk_seconds <= overlap_seconds:
        raise ValueError("chunk_seconds must be greater than overlap_seconds")

    total_end = max(seg.end_sec for seg in segments)
    step = chunk_seconds - overlap_seconds
    chunks: List[TranscriptChunk] = []
    window_start = 0.0
    idx = 1

    while window_start <= total_end:
        window_end = window_start + chunk_seconds
        in_window = [
            seg for seg in segments if seg.end_sec >= window_start and seg.start_sec <= window_end
        ]
        if in_window:
            chunks.append(
                TranscriptChunk(
                    index=idx,
                    start_sec=in_window[0].start_sec,
                    end_sec=in_window[-1].end_sec,
                    text=render_transcript_text(in_window),
                )
            )
            idx += 1
        if window_end >= total_end:
            break
        window_start += step

    return chunks
