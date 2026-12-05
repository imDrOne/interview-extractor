from __future__ import annotations

import json
import re
import shutil
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from interview_extractor.schema import ALLOWED_TOPICS, youtube_url_at
from interview_extractor.subtitles import format_mmss

AUTO_CASES_START = "<!-- AUTO-CASES:START -->"
AUTO_CASES_END = "<!-- AUTO-CASES:END -->"
AUTO_INDEX_START = "<!-- AUTO-INDEX:START -->"
AUTO_INDEX_END = "<!-- AUTO-INDEX:END -->"

CASE_BLOCK_RE = re.compile(
    r"<!-- CASE:([^:\s]+:[^:\s]+):START -->\n?(.*?)\n?<!-- CASE:\1:END -->",
    re.DOTALL,
)
FRONTMATTER_RE = re.compile(r"^---\n(.*?)\n---\n?", re.DOTALL)


def _sanitize_filename(name: str) -> str:
    cleaned = re.sub(r'[\\/:*?"<>|]+', " ", name)
    cleaned = re.sub(r"\s+", " ", cleaned).strip()
    return cleaned[:100].rstrip(" .")


def _yaml_scalar(value: Any) -> str:
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, (int, float)):
        return str(value)
    if isinstance(value, list):
        return json.dumps(value, ensure_ascii=False)
    return json.dumps(str(value), ensure_ascii=False)


def _render_frontmatter(fields: Dict[str, Any]) -> str:
    lines = ["---"]
    for key, val in fields.items():
        lines.append(f"{key}: {_yaml_scalar(val)}")
    lines.append("---")
    return "\n".join(lines)


def _parse_frontmatter(text: str) -> Tuple[Dict[str, Any], str]:
    match = FRONTMATTER_RE.match(text)
    if not match:
        return {}, text
    raw_fm = match.group(1)
    body = text[match.end():]
    result: Dict[str, Any] = {}
    for line in raw_fm.splitlines():
        line = line.strip()
        if not line or ":" not in line:
            continue
        key, raw_val = line.split(":", 1)
        key = key.strip()
        raw_val = raw_val.strip()
        try:
            result[key] = json.loads(raw_val)
        except json.JSONDecodeError:
            if raw_val.lower() in ("true", "false"):
                result[key] = raw_val.lower() == "true"
            elif raw_val.isdigit():
                result[key] = int(raw_val)
            else:
                result[key] = raw_val.strip("\"'")
    return result, body


def _topic_tag(topic: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "-", topic.lower()).strip("-")
    return f"topic/{slug}"


def _format_callout(kind: str, title: str, items: List[str]) -> str:
    if not items:
        return ""
    lines = [f"> [!{kind}] {title}"]
    for item in items:
        lines.append(f"> - {item}")
    return "\n".join(lines)


def _find_frame_source(frames_root: Path, qid: str, filename: str) -> Optional[Path]:
    candidates = [
        frames_root / qid / filename,
        frames_root / qid.lower() / filename,
        frames_root / filename,
    ]
    for cand in candidates:
        if cand.exists():
            return cand
    found = list(frames_root.rglob(filename))
    return found[0] if found else None


def _copy_key_frames(
    analysis: Dict[str, Any],
    vault_dir: Path,
    frames_root: Optional[Path],
) -> Dict[str, List[str]]:
    copied: Dict[str, List[str]] = {}
    video_id = analysis["video_id"]
    attach_dir = vault_dir / "Attachments" / video_id

    for q in analysis["questions"]:
        qid = q["id"]
        rel_paths: List[str] = []
        for frame_name in q.get("key_frames", []):
            dst = attach_dir / frame_name
            if frames_root is not None:
                src = _find_frame_source(frames_root, qid, frame_name)
                if src is not None:
                    attach_dir.mkdir(parents=True, exist_ok=True)
                    if src.resolve() != dst.resolve():
                        shutil.copy2(str(src), str(dst))
            if dst.exists() or frames_root is None:
                rel_paths.append(f"Attachments/{video_id}/{frame_name}")
        copied[qid] = rel_paths
    return copied


def _interview_note_stem(analysis: Dict[str, Any]) -> str:
    date_str = analysis["date"]
    company = _sanitize_filename(analysis["company"])
    title = _sanitize_filename(analysis["title"])
    video_id = analysis["video_id"]
    if company.lower() in title.lower():
        return f"{date_str} - {title} [{video_id}]"
    return f"{date_str} - {company} - {title} [{video_id}]"


def _render_case_block(
    analysis: Dict[str, Any],
    q: Dict[str, Any],
    interview_stem: str,
    frame_rel_paths: List[str],
) -> str:
    video_id = analysis["video_id"]
    qid = q["id"]
    case_key = f"{video_id}:{qid}"
    offset = int(analysis.get("start_offset_sec", 0))
    yt_link = youtube_url_at(analysis["source_url"], offset, q["start_sec"])
    abs_mmss = format_mmss(offset + q["start_sec"])
    rel_mmss = format_mmss(q["start_sec"])

    parts: List[str] = [
        f"### {analysis['company']} ({analysis['date']}, {analysis.get('grade', '')}) — [{abs_mmss} на YouTube]({yt_link})",
        f"Источник: [[Interviews/{interview_stem}|{analysis['title']}]] (в локальном видео: `{rel_mmss}`)",
        "",
        f"**Вопрос в интервью:** {q['question']}",
    ]

    code_ctx = (q.get("code_context") or "").strip()
    if code_ctx:
        parts.extend(["", "#### Код / условие с экрана", "", code_ctx])

    if frame_rel_paths:
        parts.append("")
        for rel_p in frame_rel_paths:
            parts.append(f"![[{rel_p}]]")

    for kind, heading, field in (
        ("info", "Разбор и ход мыслей кандидата", "candidate_summary"),
        ("tip", "Инсайты и ожидания интервьюера", "interviewer_insights"),
        ("example", "В копилку опыта и локальные проверки", "practical_takeaways"),
    ):
        block = _format_callout(kind, heading, q.get(field, []))
        if block:
            parts.extend(["", block])

    body = "\n".join(parts).strip()
    return f"<!-- CASE:{case_key}:START -->\n{body}\n<!-- CASE:{case_key}:END -->"


def _upsert_question_card(
    vault_dir: Path,
    analysis: Dict[str, Any],
    q: Dict[str, Any],
    interview_stem: str,
    frame_rel_paths: List[str],
) -> Path:
    topic = q["topic"]
    cid = q["canonical_id"]
    ctitle = q["canonical_title"]
    q_dir = vault_dir / "Questions" / topic
    q_dir.mkdir(parents=True, exist_ok=True)
    q_path = q_dir / f"{cid}.md"

    video_id = analysis["video_id"]
    qid = q["id"]
    case_key = f"{video_id}:{qid}"
    new_case_block = _render_case_block(analysis, q, interview_stem, frame_rel_paths)

    existing_cases: Dict[str, str] = {}
    existing_companies: List[str] = []
    manual_tail = "## Мои заметки и локальные проверки\n\n- \n"
    existing_ref_answer = q["ai_reference_answer"].strip()

    if q_path.exists():
        raw = q_path.read_text(encoding="utf-8")
        old_fm, old_body = _parse_frontmatter(raw)
        if isinstance(old_fm.get("companies"), list):
            existing_companies = [str(c) for c in old_fm["companies"]]
        for m in CASE_BLOCK_RE.finditer(old_body):
            k = m.group(1)
            existing_cases[k] = m.group(0)
        if AUTO_CASES_END in old_body:
            after_marker = old_body.split(AUTO_CASES_END, 1)[1].strip()
            if after_marker:
                manual_tail = after_marker + "\n"

    existing_cases[case_key] = new_case_block

    companies = list(existing_companies)
    if analysis["company"] not in companies:
        companies.append(analysis["company"])
    videos: List[str] = []
    for k in existing_cases:
        vid = k.split(":", 1)[0]
        if vid not in videos:
            videos.append(vid)

    fm = _render_frontmatter(
        {
            "type": "question",
            "canonical_id": cid,
            "title": ctitle,
            "topic": topic,
            "difficulty": q.get("difficulty", "unknown"),
            "occurrences": len(existing_cases),
            "companies": companies,
            "videos": videos,
            "tags": ["interview-question", "java", _topic_tag(topic)],
        }
    )

    cases_joined = "\n\n".join(existing_cases.values())
    doc = "\n".join(
        [
            fm,
            "",
            f"# {ctitle}",
            "",
            "> [!success] Эталонный ответ и шпаргалка",
            *[f"> {line}" if line else ">" for line in existing_ref_answer.splitlines()],
            "",
            "## Кейсы и инсайты из собеседований",
            "",
            AUTO_CASES_START,
            cases_joined,
            AUTO_CASES_END,
            "",
            manual_tail.rstrip(),
            "",
        ]
    )
    q_path.write_text(doc, encoding="utf-8")
    return q_path


def _write_interview_note(
    vault_dir: Path,
    analysis: Dict[str, Any],
    interview_stem: str,
) -> Path:
    interviews_dir = vault_dir / "Interviews"
    interviews_dir.mkdir(parents=True, exist_ok=True)
    # Remove any older file for the same video_id to guarantee idempotency if title/date changed
    video_id = analysis["video_id"]
    for existing in interviews_dir.glob(f"*[{video_id}].md"):
        if existing.stem != interview_stem:
            existing.unlink(missing_ok=True)

    note_path = interviews_dir / f"{interview_stem}.md"
    offset = int(analysis.get("start_offset_sec", 0))
    topics = sorted({q["topic"] for q in analysis["questions"]})
    local_video = analysis.get("local_video_path", "")
    local_video_uri = f"file://{local_video}" if local_video else ""

    fm = _render_frontmatter(
        {
            "type": "interview",
            "video_id": video_id,
            "title": analysis["title"],
            "company": analysis["company"],
            "grade": analysis.get("grade", ""),
            "date": analysis["date"],
            "model_used": analysis.get("model_used", ""),
            "source_url": analysis["source_url"],
            "local_video": local_video_uri,
            "start_offset_sec": offset,
            "topics": topics,
            "questions_count": len(analysis["questions"]),
            "tags": ["interview", "java"],
        }
    )

    lines: List[str] = [
        fm,
        "",
        f"# {analysis['title']}",
        "",
        f"- **Компания:** {analysis['company']} ({analysis.get('grade', '')})",
        f"- **YouTube:** {analysis['source_url']}",
    ]
    if local_video_uri:
        lines.append(f"- **Локальное видео:** [Открыть MP4]({local_video_uri})")
    if analysis.get("model_used"):
        lines.append(f"- **Модель разбора:** `{analysis['model_used']}`")

    lines.extend(["", "## Резюме", "", analysis["summary"].strip(), "", "## Вопросы", ""])
    lines.append("| # | Тема | Карточка вопроса | Код | Таймкод |")
    lines.append("|---|------|------------------|-----|---------|")

    for q in analysis["questions"]:
        yt_link = youtube_url_at(analysis["source_url"], offset, q["start_sec"])
        abs_mmss = format_mmss(offset + q["start_sec"])
        card_link = f"[[Questions/{q['topic']}/{q['canonical_id']}|{q['canonical_title']}]]"
        has_code = "да" if q.get("need_video") else "—"
        lines.append(f"| {q['id']} | {q['topic']} | {card_link} | {has_code} | [{abs_mmss}]({yt_link}) |")

    lines.extend(["", "## Хронологический конспект", ""])
    for q in analysis["questions"]:
        yt_link = youtube_url_at(analysis["source_url"], offset, q["start_sec"])
        abs_mmss = format_mmss(offset + q["start_sec"])
        card_link = f"[[Questions/{q['topic']}/{q['canonical_id']}|{q['canonical_title']}]]"
        lines.append(f"### {q['id']}. {q['canonical_title']} ([{abs_mmss}]({yt_link}))")
        lines.append(f"Карточка с кейсами и эталонным ответом: {card_link}")
        lines.append("")
        lines.append(f"**Вопрос:** {q['question']}")
        if q.get("interviewer_insights"):
            lines.append("")
            lines.append("**Ключевой инсайт:** " + "; ".join(q["interviewer_insights"]))
        lines.append("")

    note_path.write_text("\n".join(lines).rstrip() + "\n", encoding="utf-8")
    return note_path


def list_existing_questions(vault_dir: Path) -> List[Dict[str, Any]]:
    questions_root = vault_dir / "Questions"
    if not questions_root.exists():
        return []
    catalog: List[Dict[str, Any]] = []
    for md_file in sorted(questions_root.rglob("*.md")):
        fm, _ = _parse_frontmatter(md_file.read_text(encoding="utf-8"))
        cid = fm.get("canonical_id") or md_file.stem
        catalog.append(
            {
                "canonical_id": str(cid),
                "title": str(fm.get("title") or cid),
                "topic": str(fm.get("topic") or md_file.parent.name),
                "occurrences": int(fm.get("occurrences") or 1),
                "companies": fm.get("companies") if isinstance(fm.get("companies"), list) else [],
                "rel_path": f"Questions/{md_file.parent.name}/{md_file.name}",
            }
        )
    catalog.sort(key=lambda item: (-item["occurrences"], item["topic"], item["canonical_id"]))
    return catalog


def _replace_marked_block(
    path: Path,
    default_header: str,
    new_inner: str,
    start_marker: str = AUTO_INDEX_START,
    end_marker: str = AUTO_INDEX_END,
) -> None:
    block = f"{start_marker}\n{new_inner.strip()}\n{end_marker}"
    if path.exists():
        raw = path.read_text(encoding="utf-8")
        if start_marker in raw and end_marker in raw:
            before = raw.split(start_marker, 1)[0]
            after = raw.split(end_marker, 1)[1]
            updated = before + block + after
            path.write_text(updated, encoding="utf-8")
            return
        path.write_text(raw.rstrip() + "\n\n" + block + "\n", encoding="utf-8")
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(default_header.rstrip() + "\n\n" + block + "\n", encoding="utf-8")


def _rebuild_topic_indexes(vault_dir: Path) -> List[Path]:
    catalog = list_existing_questions(vault_dir)
    topics_dir = vault_dir / "Topics"
    topics_dir.mkdir(parents=True, exist_ok=True)

    by_topic: Dict[str, List[Dict[str, Any]]] = {}
    for item in catalog:
        by_topic.setdefault(item["topic"], []).append(item)

    written: List[Path] = []
    for topic, items in sorted(by_topic.items()):
        items.sort(key=lambda x: (-x["occurrences"], x["title"]))
        lines = [
            "| Вопрос | Встречаемость | Компании |",
            "|--------|---------------|----------|",
        ]
        for item in items:
            link = f"[[Questions/{topic}/{item['canonical_id']}|{item['title']}]]"
            companies = ", ".join(item["companies"])
            lines.append(f"| {link} | {item['occurrences']}× | {companies} |")
        topic_path = topics_dir / f"{topic}.md"
        header = "\n".join(
            [
                _render_frontmatter(
                    {"type": "topic-index", "topic": topic, "tags": ["moc", _topic_tag(topic)]}
                ),
                "",
                f"# Тема: {topic}",
            ]
        )
        _replace_marked_block(topic_path, header, "\n".join(lines))
        written.append(topic_path)

    # Rebuild root Topics/Index.md
    interviews_dir = vault_dir / "Interviews"
    interview_files = sorted(interviews_dir.glob("*.md"), reverse=True) if interviews_dir.exists() else []
    idx_lines = ["## Темы", ""]
    ordered_topics = [t for t in ALLOWED_TOPICS if t in by_topic] + [
        t for t in sorted(by_topic) if t not in ALLOWED_TOPICS
    ]
    for topic in ordered_topics:
        cnt = len(by_topic[topic])
        idx_lines.append(f"- [[Topics/{topic}|{topic}]] — {cnt} карточек вопросов")

    idx_lines.extend(["", "## Разобранные собеседования", ""])
    for iv in interview_files:
        idx_lines.append(f"- [[Interviews/{iv.stem}|{iv.stem}]]")

    index_path = topics_dir / "Index.md"
    index_header = "\n".join(
        [
            _render_frontmatter({"type": "moc", "title": "Java Interviews Index", "tags": ["moc", "interview"]}),
            "",
            "# База знаний Java-собеседований",
        ]
    )
    _replace_marked_block(index_path, index_header, "\n".join(idx_lines))
    written.append(index_path)
    return written


def render_to_obsidian(
    analysis: Dict[str, Any],
    vault_dir: Path,
    frames_root: Optional[Path] = None,
) -> Dict[str, Any]:
    vault_dir.mkdir(parents=True, exist_ok=True)
    copied_frames = _copy_key_frames(analysis, vault_dir, frames_root)
    interview_stem = _interview_note_stem(analysis)

    question_files: List[str] = []
    for q in analysis["questions"]:
        q_path = _upsert_question_card(
            vault_dir=vault_dir,
            analysis=analysis,
            q=q,
            interview_stem=interview_stem,
            frame_rel_paths=copied_frames.get(q["id"], []),
        )
        question_files.append(str(q_path))

    interview_file = _write_interview_note(vault_dir, analysis, interview_stem)
    topic_files = [str(p) for p in _rebuild_topic_indexes(vault_dir)]
    return {
        "interview_file": str(interview_file),
        "question_files": question_files,
        "topic_files": topic_files,
    }
