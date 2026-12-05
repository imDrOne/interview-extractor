from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any, Dict, List, Optional, Sequence

ALLOWED_DIFFICULTIES = ("junior", "middle", "senior", "unknown")
KEBAB_RE = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*$")
TOPIC_FORBIDDEN_RE = re.compile(r'[\\/:*?"<>|]')


@dataclass(frozen=True)
class ValidationResult:
    errors: List[str]
    warnings: List[str]


def is_valid_topic(topic: Any) -> bool:
    if not isinstance(topic, str):
        return False
    cleaned = topic.strip()
    if not cleaned or len(cleaned) > 48:
        return False
    if ".." in cleaned or TOPIC_FORBIDDEN_RE.search(cleaned):
        return False
    return True


def youtube_url_at(source_url: str, start_offset_sec: int, rel_sec: float) -> str:
    abs_sec = max(0, int(round(start_offset_sec + rel_sec)))
    sep = "&" if "?" in source_url else "?"
    return f"{source_url}{sep}t={abs_sec}s"


def validate_analysis(
    data: Dict[str, Any],
    preferred_topics: Optional[Sequence[str]] = None,
) -> ValidationResult:
    errors: List[str] = []
    warnings: List[str] = []

    if not isinstance(data, dict):
        return ValidationResult(errors=["Root JSON must be an object"], warnings=[])

    for field in ("video_id", "title", "company", "date", "source_url", "summary"):
        val = data.get(field)
        if not isinstance(val, str) or not val.strip():
            errors.append(f"Missing or empty top-level string field: '{field}'")

    stack = data.get("stack")
    if stack is not None:
        if not isinstance(stack, list) or not all(
            isinstance(x, str) and x.strip() for x in stack
        ):
            errors.append("Top-level 'stack' must be a list of non-empty strings")

    offset = data.get("start_offset_sec", 0)
    if not isinstance(offset, (int, float)) or offset < 0:
        errors.append("Top-level 'start_offset_sec' must be a non-negative number")

    questions = data.get("questions")
    if not isinstance(questions, list) or not questions:
        errors.append("Top-level 'questions' must be a non-empty list")
        return ValidationResult(errors=errors, warnings=warnings)

    preferred_lower = {t.strip().lower() for t in preferred_topics} if preferred_topics else None
    seen_ids = set()

    for i, q in enumerate(questions):
        prefix = f"questions[{i}]"
        if not isinstance(q, dict):
            errors.append(f"{prefix}: must be an object")
            continue

        qid = q.get("id")
        if not isinstance(qid, str) or not qid.strip():
            errors.append(f"{prefix}: missing 'id'")
        elif qid in seen_ids:
            errors.append(f"{prefix}: duplicate id '{qid}'")
        else:
            seen_ids.add(qid)

        cid = q.get("canonical_id")
        if not isinstance(cid, str) or not KEBAB_RE.match(cid):
            errors.append(f"{prefix}: 'canonical_id' must be kebab-case ASCII, got {cid!r}")

        ctitle = q.get("canonical_title")
        if not isinstance(ctitle, str) or not ctitle.strip():
            errors.append(f"{prefix}: missing 'canonical_title'")

        topic = q.get("topic")
        if not is_valid_topic(topic):
            errors.append(
                f"{prefix}: invalid topic {topic!r}; must be 1..48 chars without path separators or '..'"
            )
        elif preferred_lower is not None and topic.strip().lower() not in preferred_lower:
            warnings.append(
                f"{prefix} ({qid}): topic {topic!r} is outside configured preferred topics"
            )

        diff = q.get("difficulty", "unknown")
        if diff not in ALLOWED_DIFFICULTIES:
            errors.append(f"{prefix}: invalid difficulty {diff!r}")

        start_sec = q.get("start_sec")
        end_sec = q.get("end_sec")
        if not isinstance(start_sec, (int, float)) or start_sec < 0:
            errors.append(f"{prefix}: 'start_sec' must be >= 0")
        if not isinstance(end_sec, (int, float)) or (
            isinstance(start_sec, (int, float)) and end_sec < start_sec
        ):
            errors.append(f"{prefix}: 'end_sec' must be >= 'start_sec'")

        for text_field in ("question", "ai_reference_answer"):
            val = q.get(text_field)
            if not isinstance(val, str) or not val.strip():
                errors.append(f"{prefix}: missing '{text_field}'")

        for list_field in ("candidate_summary", "interviewer_insights", "practical_takeaways", "key_frames"):
            val = q.get(list_field, [])
            if not isinstance(val, list) or not all(isinstance(x, str) for x in val):
                errors.append(f"{prefix}: '{list_field}' must be a list of strings")

        need_video = bool(q.get("need_video", False))
        video_reviewed = bool(q.get("video_reviewed", False))
        if need_video and not video_reviewed:
            warnings.append(f"{prefix} ({qid}): need_video=true but video_reviewed=false")

    return ValidationResult(errors=errors, warnings=warnings)
