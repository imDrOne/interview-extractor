from __future__ import annotations

import json
import re
import shutil
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple
from urllib.parse import quote

from interview_extractor.schema import youtube_url_at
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


def _encode_rel_path(*parts: str) -> str:
    return "/".join(quote(part, safe="") for part in parts)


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


def _slug_tag(value: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "-", value.lower()).strip("-")
    return slug or "general"


def _format_section_list(
    output_format: str,
    kind: str,
    title: str,
    items: List[str],
) -> str:
    if not items:
        return ""
    if output_format == "obsidian":
        lines = [f"> [!{kind}] {title}"]
        for item in items:
            lines.append(f"> - {item}")
        return "\n".join(lines)
    lines = [f"#### {title}", ""]
    for item in items:
        lines.append(f"- {item}")
    return "\n".join(lines)


def _format_ref_answer(output_format: str, answer_text: str) -> List[str]:
    if output_format == "obsidian":
        return [
            "> [!success] Эталонный ответ и шпаргалка",
            *[f"> {line}" if line else ">" for line in answer_text.splitlines()],
        ]
    return [
        "## Эталонный ответ и шпаргалка",
        "",
        answer_text,
    ]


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
    output_dir: Path,
    frames_root: Optional[Path],
) -> Dict[str, List[Tuple[str, str]]]:
    copied: Dict[str, List[Tuple[str, str]]] = {}
    video_id = analysis["video_id"]
    attach_dir = output_dir / "Attachments" / video_id

    for q in analysis["questions"]:
        qid = q["id"]
        items: List[Tuple[str, str]] = []
        for frame_name in q.get("key_frames", []):
            dst = attach_dir / frame_name
            if frames_root is not None:
                src = _find_frame_source(frames_root, qid, frame_name)
                if src is not None:
                    attach_dir.mkdir(parents=True, exist_ok=True)
                    if src.resolve() != dst.resolve():
                        shutil.copy2(str(src), str(dst))
            if dst.exists() or frames_root is None:
                items.append((frame_name, f"Attachments/{video_id}/{frame_name}"))
        copied[qid] = items
    return copied


def _interview_note_stem(analysis: Dict[str, Any]) -> str:
    date_str = analysis["date"]
    company = _sanitize_filename(analysis["company"])
    title = _sanitize_filename(analysis["title"])
    video_id = analysis["video_id"]
    if company.lower() in title.lower():
        return f"{date_str} - {title} [{video_id}]"
    return f"{date_str} - {company} - {title} [{video_id}]"


def _stack_tags(analysis: Dict[str, Any]) -> List[str]:
    raw_stack = analysis.get("stack")
    if not isinstance(raw_stack, list):
        return []
    out: List[str] = []
    for item in raw_stack:
        cleaned = _slug_tag(str(item))
        if cleaned and cleaned not in out:
            out.append(cleaned)
    return out


def _render_case_block(
    analysis: Dict[str, Any],
    q: Dict[str, Any],
    interview_stem: str,
    frame_items: List[Tuple[str, str]],
    output_format: str,
) -> str:
    video_id = analysis["video_id"]
    qid = q["id"]
    case_key = f"{video_id}:{qid}"
    offset = int(analysis.get("start_offset_sec", 0))
    yt_link = youtube_url_at(analysis["source_url"], offset, q["start_sec"])
    abs_mmss = format_mmss(offset + q["start_sec"])
    rel_mmss = format_mmss(q["start_sec"])

    if output_format == "obsidian":
        source_link = f"[[Interviews/{interview_stem}|{analysis['title']}]]"
    else:
        rel_interview = _encode_rel_path("Interviews", f"{interview_stem}.md")
        source_link = f"[{analysis['title']}](../../{rel_interview})"

    parts: List[str] = [
        f"### {analysis['company']} ({analysis['date']}, {analysis.get('grade', '')}) — [{abs_mmss} на YouTube]({yt_link})",
        f"Источник: {source_link} (в локальном видео: `{rel_mmss}`)",
        "",
        f"**Вопрос в интервью:** {q['question']}",
    ]

    code_ctx = (q.get("code_context") or "").strip()
    if code_ctx:
        parts.extend(["", "#### Код / условие с экрана", "", code_ctx])

    if frame_items:
        parts.append("")
        for frame_name, rel_p in frame_items:
            if output_format == "obsidian":
                parts.append(f"![[{rel_p}]]")
            else:
                rel_img = _encode_rel_path("Attachments", video_id, frame_name)
                parts.append(f"![{frame_name}](../../{rel_img})")

    for kind, heading, field in (
        ("info", "Разбор и ход мыслей кандидата", "candidate_summary"),
        ("tip", "Инсайты и ожидания интервьюера", "interviewer_insights"),
        ("example", "В копилку опыта и локальные проверки", "practical_takeaways"),
    ):
        block = _format_section_list(output_format, kind, heading, q.get(field, []))
        if block:
            parts.extend(["", block])

    body = "\n".join(parts).strip()
    return f"<!-- CASE:{case_key}:START -->\n{body}\n<!-- CASE:{case_key}:END -->"


def _upsert_question_card(
    output_dir: Path,
    analysis: Dict[str, Any],
    q: Dict[str, Any],
    interview_stem: str,
    frame_items: List[Tuple[str, str]],
    output_format: str,
) -> Path:
    topic = q["topic"].strip()
    cid = q["canonical_id"]
    ctitle = q["canonical_title"]
    q_dir = output_dir / "Questions" / topic
    q_dir.mkdir(parents=True, exist_ok=True)
    q_path = q_dir / f"{cid}.md"

    video_id = analysis["video_id"]
    qid = q["id"]
    case_key = f"{video_id}:{qid}"
    new_case_block = _render_case_block(analysis, q, interview_stem, frame_items, output_format)

    existing_cases: Dict[str, str] = {}
    existing_companies: List[str] = []
    existing_tags: List[str] = []
    manual_tail = "## Мои заметки и локальные проверки\n\n- \n"
    ref_answer = q["ai_reference_answer"].strip()

    if q_path.exists():
        raw = q_path.read_text(encoding="utf-8")
        old_fm, old_body = _parse_frontmatter(raw)
        if isinstance(old_fm.get("companies"), list):
            existing_companies = [str(c) for c in old_fm["companies"]]
        if isinstance(old_fm.get("tags"), list):
            existing_tags = [str(t) for t in old_fm["tags"]]
        for m in CASE_BLOCK_RE.finditer(old_body):
            existing_cases[m.group(1)] = m.group(0)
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

    tags = list(existing_tags)
    base_tags = ["interview-question", *_stack_tags(analysis)]
    if output_format == "obsidian":
        base_tags.append(f"topic/{_slug_tag(topic)}")
    for t in base_tags:
        if t not in tags:
            tags.append(t)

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
            "tags": tags,
        }
    )

    cases_joined = "\n\n".join(existing_cases.values())
    doc = "\n".join(
        [
            fm,
            "",
            f"# {ctitle}",
            "",
            *_format_ref_answer(output_format, ref_answer),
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
    output_dir: Path,
    analysis: Dict[str, Any],
    interview_stem: str,
    output_format: str,
) -> Path:
    interviews_dir = output_dir / "Interviews"
    interviews_dir.mkdir(parents=True, exist_ok=True)
    video_id = analysis["video_id"]
    for existing in interviews_dir.glob(f"*[{video_id}].md"):
        if existing.stem != interview_stem:
            existing.unlink(missing_ok=True)

    note_path = interviews_dir / f"{interview_stem}.md"
    offset = int(analysis.get("start_offset_sec", 0))
    topics = sorted({q["topic"].strip() for q in analysis["questions"]})
    local_video = analysis.get("local_video_path", "")
    local_video_uri = f"file://{local_video}" if local_video else ""
    tags = ["interview", *_stack_tags(analysis)]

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
            "tags": tags,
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

    def card_link_for(q_item: Dict[str, Any]) -> str:
        t = q_item["topic"].strip()
        cid = q_item["canonical_id"]
        ctitle = q_item["canonical_title"]
        if output_format == "obsidian":
            return f"[[Questions/{t}/{cid}|{ctitle}]]"
        rel_q = _encode_rel_path("Questions", t, f"{cid}.md")
        return f"[{ctitle}](../{rel_q})"

    for q in analysis["questions"]:
        yt_link = youtube_url_at(analysis["source_url"], offset, q["start_sec"])
        abs_mmss = format_mmss(offset + q["start_sec"])
        has_code = "да" if q.get("need_video") else "—"
        lines.append(
            f"| {q['id']} | {q['topic']} | {card_link_for(q)} | {has_code} | [{abs_mmss}]({yt_link}) |"
        )

    lines.extend(["", "## Хронологический конспект", ""])
    for q in analysis["questions"]:
        yt_link = youtube_url_at(analysis["source_url"], offset, q["start_sec"])
        abs_mmss = format_mmss(offset + q["start_sec"])
        lines.append(f"### {q['id']}. {q['canonical_title']} ([{abs_mmss}]({yt_link}))")
        lines.append(f"Карточка с кейсами и эталонным ответом: {card_link_for(q)}")
        lines.append("")
        lines.append(f"**Вопрос:** {q['question']}")
        if q.get("interviewer_insights"):
            lines.append("")
            lines.append("**Ключевой инсайт:** " + "; ".join(q["interviewer_insights"]))
        lines.append("")

    note_path.write_text("\n".join(lines).rstrip() + "\n", encoding="utf-8")
    return note_path


def list_existing_questions(output_dir: Path) -> List[Dict[str, Any]]:
    questions_root = output_dir / "Questions"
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


def list_existing_topics(output_dir: Path) -> List[str]:
    return sorted({item["topic"] for item in list_existing_questions(output_dir)})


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
            path.write_text(before + block + after, encoding="utf-8")
            return
        path.write_text(raw.rstrip() + "\n\n" + block + "\n", encoding="utf-8")
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(default_header.rstrip() + "\n\n" + block + "\n", encoding="utf-8")


def _rebuild_topic_indexes(output_dir: Path, output_format: str) -> List[Path]:
    catalog = list_existing_questions(output_dir)
    topics_dir = output_dir / "Topics"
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
            if output_format == "obsidian":
                link = f"[[Questions/{topic}/{item['canonical_id']}|{item['title']}]]"
            else:
                rel_q = _encode_rel_path("Questions", topic, f"{item['canonical_id']}.md")
                link = f"[{item['title']}](../{rel_q})"
            companies = ", ".join(item["companies"])
            lines.append(f"| {link} | {item['occurrences']}× | {companies} |")
        topic_path = topics_dir / f"{topic}.md"
        topic_tags = ["index", f"topic/{_slug_tag(topic)}"] if output_format == "obsidian" else ["topic-index"]
        header = "\n".join(
            [
                _render_frontmatter({"type": "topic-index", "topic": topic, "tags": topic_tags}),
                "",
                f"# Тема: {topic}",
            ]
        )
        _replace_marked_block(topic_path, header, "\n".join(lines))
        written.append(topic_path)

    interviews_dir = output_dir / "Interviews"
    interview_files = sorted(interviews_dir.glob("*.md"), reverse=True) if interviews_dir.exists() else []
    idx_lines = ["## Темы", ""]
    for topic in sorted(by_topic):
        cnt = len(by_topic[topic])
        if output_format == "obsidian":
            t_link = f"[[Topics/{topic}|{topic}]]"
        else:
            t_link = f"[{topic}](./{_encode_rel_path(f'{topic}.md')})"
        idx_lines.append(f"- {t_link} — {cnt} карточек вопросов")

    idx_lines.extend(["", "## Разобранные собеседования", ""])
    for iv in interview_files:
        if output_format == "obsidian":
            iv_link = f"[[Interviews/{iv.stem}|{iv.stem}]]"
        else:
            iv_link = f"[{iv.stem}](../{_encode_rel_path('Interviews', iv.name)})"
        idx_lines.append(f"- {iv_link}")

    index_path = topics_dir / "Index.md"
    index_tags = ["moc", "interview"] if output_format == "obsidian" else ["index", "interview"]
    index_header = "\n".join(
        [
            _render_frontmatter({"type": "index", "title": "Technical Interviews Index", "tags": index_tags}),
            "",
            "# База знаний технических собеседований",
        ]
    )
    _replace_marked_block(index_path, index_header, "\n".join(idx_lines))
    written.append(index_path)
    return written


def render_notes(
    analysis: Dict[str, Any],
    output_dir: Path,
    output_format: str = "plain",
    frames_root: Optional[Path] = None,
) -> Dict[str, Any]:
    if output_format not in ("plain", "obsidian"):
        raise ValueError(f"Unsupported output_format: {output_format!r}")
    output_dir.mkdir(parents=True, exist_ok=True)
    copied_frames = _copy_key_frames(analysis, output_dir, frames_root)
    interview_stem = _interview_note_stem(analysis)

    question_files: List[str] = []
    for q in analysis["questions"]:
        q_path = _upsert_question_card(
            output_dir=output_dir,
            analysis=analysis,
            q=q,
            interview_stem=interview_stem,
            frame_items=copied_frames.get(q["id"], []),
            output_format=output_format,
        )
        question_files.append(str(q_path))

    interview_file = _write_interview_note(output_dir, analysis, interview_stem, output_format)
    topic_files = [str(p) for p in _rebuild_topic_indexes(output_dir, output_format)]
    return {
        "output_format": output_format,
        "output_dir": str(output_dir),
        "interview_file": str(interview_file),
        "question_files": question_files,
        "topic_files": topic_files,
    }
