from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from interview_extractor.renderer import (
    list_existing_questions,
    list_existing_topics,
    render_notes,
)


def make_go_analysis(
    video_id: str,
    company: str,
    date_str: str,
    candidate_note: str,
    frame_name: str = "",
) -> dict:
    return {
        "video_id": video_id,
        "title": f"Go Middle Interview {company}",
        "company": company,
        "grade": "Middle",
        "date": date_str,
        "model_used": "Gemini 4 Hydrogen (High)",
        "stack": ["go", "postgresql"],
        "source_url": f"https://www.youtube.com/watch?v={video_id}",
        "local_video_path": f"/tmp/interviews/{video_id}/video.mp4",
        "start_offset_sec": 60,
        "summary": f"Разбор Go-собеседования в {company}.",
        "questions": [
            {
                "id": "Q1",
                "canonical_id": "go-goroutine-leak",
                "canonical_title": "Утечка горутин при чтении из канала",
                "topic": "Go Core",
                "difficulty": "middle",
                "start_sec": 30,
                "end_sec": 120,
                "question": "Как предотвратить утечку горутины при таймауте?",
                "need_video": bool(frame_name),
                "video_reason": "Код функции worker" if frame_name else "",
                "video_reviewed": True,
                "code_context": "```go\nselect { case ch <- v: case <-ctx.Done(): }\n```",
                "candidate_summary": [candidate_note],
                "interviewer_insights": ["Проверили знание буферизованных каналов"],
                "practical_takeaways": ["Добавить go.uber.org/goleak в тесты"],
                "ai_reference_answer": "Использовать select с ctx.Done() или буфер размером 1.",
                "key_frames": [frame_name] if frame_name else [],
            }
        ],
    }


class TestRenderer(unittest.TestCase):
    def test_plain_format_renders_standard_markdown_without_obsidian_syntax(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            out_dir = tmp_path / "notes"
            frames_root = tmp_path / "frames"
            (frames_root / "Q1").mkdir(parents=True)
            (frames_root / "Q1" / "q1_00m35s.jpg").write_bytes(b"fake-jpg")

            a1 = make_go_analysis(
                video_id="GOVID111111",
                company="Yandex",
                date_str="2026-12-05",
                candidate_note="Предложил буферизованный канал",
                frame_name="q1_00m35s.jpg",
            )
            res = render_notes(a1, out_dir, output_format="plain", frames_root=frames_root)

            interview_text = Path(res["interview_file"]).read_text(encoding="utf-8")
            self.assertNotIn("[[", interview_text)
            self.assertIn("../Questions/Go%20Core/go-goroutine-leak.md", interview_text)
            self.assertIn('"go"', interview_text)
            self.assertNotIn('"java"', interview_text)

            q_file = out_dir / "Questions" / "Go Core" / "go-goroutine-leak.md"
            q_text = q_file.read_text(encoding="utf-8")
            self.assertNotIn("[[", q_text)
            self.assertNotIn("![[", q_text)
            self.assertNotIn("[!info]", q_text)
            self.assertNotIn("[!success]", q_text)
            self.assertIn("![q1_00m35s.jpg](../../Attachments/GOVID111111/q1_00m35s.jpg)", q_text)
            self.assertIn("## Эталонный ответ и шпаргалка", q_text)
            self.assertIn("#### Разбор и ход мыслей кандидата", q_text)
            self.assertIn("occurrences: 1", q_text)

            topic_text = (out_dir / "Topics" / "Go Core.md").read_text(encoding="utf-8")
            self.assertNotIn("[[", topic_text)
            self.assertIn("../Questions/Go%20Core/go-goroutine-leak.md", topic_text)

            index_text = (out_dir / "Topics" / "Index.md").read_text(encoding="utf-8")
            self.assertIn("# База знаний технических собеседований", index_text)
            self.assertIn("./Go%20Core.md", index_text)
            self.assertEqual(list_existing_topics(out_dir), ["Go Core"])
            self.assertEqual(len(list_existing_questions(out_dir)), 1)

    def test_plain_format_merges_second_video_and_preserves_manual_notes(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            out_dir = Path(tmp) / "notes"
            a1 = make_go_analysis("GOVID111111", "Yandex", "2026-12-05", "Кейс Yandex")
            render_notes(a1, out_dir, output_format="plain")

            q_file = out_dir / "Questions" / "Go Core" / "go-goroutine-leak.md"
            q_file.write_text(
                q_file.read_text(encoding="utf-8") + "\nМоя ручная проверка с goleak.\n",
                encoding="utf-8",
            )

            a2 = make_go_analysis("GOVID222222", "Avito", "2026-12-06", "Кейс Avito")
            render_notes(a2, out_dir, output_format="plain")
            render_notes(a2, out_dir, output_format="plain")

            q_text = q_file.read_text(encoding="utf-8")
            self.assertIn("occurrences: 2", q_text)
            self.assertIn("Кейс Yandex", q_text)
            self.assertEqual(q_text.count("Кейс Avito"), 1)
            self.assertIn("Моя ручная проверка с goleak.", q_text)


if __name__ == "__main__":
    unittest.main()
