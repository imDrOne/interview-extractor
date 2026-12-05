from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from interview_extractor.obsidian import (
    list_existing_questions,
    render_to_obsidian,
)


def make_analysis(
    video_id: str,
    company: str,
    date_str: str,
    candidate_note: str,
    takeaway: str,
    frame_name: str = "",
) -> dict:
    return {
        "video_id": video_id,
        "title": f"Java Middle Interview {company}",
        "company": company,
        "grade": "Middle",
        "date": date_str,
        "model_used": "Gemini 4 Hydrogen",
        "source_url": f"https://www.youtube.com/watch?v={video_id}",
        "local_video_path": f"/tmp/interviews/{video_id}/video.mp4",
        "start_offset_sec": 100,
        "summary": f"Разбор собеседования в {company}.",
        "questions": [
            {
                "id": "Q1",
                "canonical_id": "concurrency-transfer-deadlock",
                "canonical_title": "Deadlock при переводе баланса",
                "topic": "Concurrency",
                "difficulty": "middle",
                "start_sec": 60,
                "end_sec": 180,
                "question": "Как избежать deadlock при переводе денег между счетами?",
                "need_video": bool(frame_name),
                "video_reason": "Код метода transfer" if frame_name else "",
                "video_reviewed": True,
                "code_context": "```java\nsynchronized (a) { synchronized (b) {} }\n```",
                "candidate_summary": [candidate_note],
                "interviewer_insights": ["Обсудили коллизии hashCode и throughput"],
                "practical_takeaways": [takeaway],
                "ai_reference_answer": "Использовать lock ordering по уникальному ID или tryLock.",
                "key_frames": [frame_name] if frame_name else [],
            }
        ],
    }


class TestObsidian(unittest.TestCase):
    def test_render_creates_interview_question_topic_and_copies_frame(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            vault = tmp_path / "vault"
            frames_root = tmp_path / "frames"
            (frames_root / "Q1").mkdir(parents=True)
            (frames_root / "Q1" / "q1_01m05s.jpg").write_bytes(b"fake-jpg")

            analysis = make_analysis(
                video_id="VID11111111",
                company="Wildberries",
                date_str="2026-12-05",
                candidate_note="Предложил упорядочить блокировки по id",
                takeaway="Воспроизвести deadlock на 2 потоках",
                frame_name="q1_01m05s.jpg",
            )
            result = render_to_obsidian(analysis, vault, frames_root=frames_root)

            interview_file = Path(result["interview_file"])
            self.assertTrue(interview_file.exists())
            interview_text = interview_file.read_text(encoding="utf-8")
            self.assertIn("file:///tmp/interviews/VID11111111/video.mp4", interview_text)
            self.assertIn("https://www.youtube.com/watch?v=VID11111111&t=160s", interview_text)
            self.assertIn("[[Questions/Concurrency/concurrency-transfer-deadlock|Deadlock при переводе баланса]]", interview_text)

            q_file = vault / "Questions" / "Concurrency" / "concurrency-transfer-deadlock.md"
            self.assertTrue(q_file.exists())
            q_text = q_file.read_text(encoding="utf-8")
            self.assertIn("occurrences: 1", q_text)
            self.assertIn("![[Attachments/VID11111111/q1_01m05s.jpg]]", q_text)
            self.assertIn("Воспроизвести deadlock на 2 потоках", q_text)

            self.assertTrue((vault / "Attachments" / "VID11111111" / "q1_01m05s.jpg").exists())
            self.assertTrue((vault / "Topics" / "Concurrency.md").exists())
            self.assertTrue((vault / "Topics" / "Index.md").exists())

            catalog = list_existing_questions(vault)
            self.assertEqual(len(catalog), 1)
            self.assertEqual(catalog[0]["canonical_id"], "concurrency-transfer-deadlock")
            self.assertEqual(catalog[0]["occurrences"], 1)

    def test_merge_second_video_preserves_manual_notes_and_is_idempotent(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            vault = Path(tmp) / "vault"
            a1 = make_analysis(
                video_id="VID11111111",
                company="Wildberries",
                date_str="2026-12-05",
                candidate_note="Кейс Wildberries",
                takeaway="Идея из Wildberries",
            )
            render_to_obsidian(a1, vault)

            q_file = vault / "Questions" / "Concurrency" / "concurrency-transfer-deadlock.md"
            # Simulate user adding personal notes outside markers
            q_file.write_text(
                q_file.read_text(encoding="utf-8") + "\nМоя ручная проверка в Java 21!\n",
                encoding="utf-8",
            )

            topic_file = vault / "Topics" / "Concurrency.md"
            topic_file.write_text(
                topic_file.read_text(encoding="utf-8") + "\nРучная заметка по теме.\n",
                encoding="utf-8",
            )

            a2 = make_analysis(
                video_id="VID22222222",
                company="Ozon",
                date_str="2026-12-06",
                candidate_note="Кейс Ozon с tryLock",
                takeaway="Идея из Ozon",
            )
            render_to_obsidian(a2, vault)
            # Re-render a2 to verify idempotency
            render_to_obsidian(a2, vault)

            q_text = q_file.read_text(encoding="utf-8")
            self.assertIn("occurrences: 2", q_text)
            self.assertIn("Wildberries", q_text)
            self.assertIn("Ozon", q_text)
            self.assertEqual(q_text.count("Кейс Ozon с tryLock"), 1)
            self.assertIn("Кейс Wildberries", q_text)
            self.assertIn("Моя ручная проверка в Java 21!", q_text)

            topic_text = topic_file.read_text(encoding="utf-8")
            self.assertIn("Ручная заметка по теме.", topic_text)
            self.assertIn("2×", topic_text)


if __name__ == "__main__":
    unittest.main()
