from __future__ import annotations

import unittest

from interview_extractor.schema import (
    validate_analysis,
    youtube_url_at,
)


def make_valid_analysis() -> dict:
    return {
        "video_id": "Z8Ox3QArEYM",
        "title": "Java-собес на Middle Java-разработчика в Wildberries",
        "company": "Wildberries",
        "grade": "Middle",
        "date": "2026-12-05",
        "model_used": "Gemini 4 Hydrogen",
        "source_url": "https://www.youtube.com/watch?v=Z8Ox3QArEYM",
        "local_video_path": "/tmp/interviews/Z8Ox3QArEYM/video.mp4",
        "start_offset_sec": 1337,
        "summary": "Техническое собеседование на Middle Java.",
        "questions": [
            {
                "id": "Q1",
                "canonical_id": "concurrency-transfer-deadlock",
                "canonical_title": "Deadlock при переводе баланса",
                "topic": "Concurrency",
                "difficulty": "middle",
                "start_sec": 81,
                "end_sec": 540,
                "question": "Может ли возникнуть deadlock в методе transfer?",
                "need_video": True,
                "video_reason": "На экране Java-код метода transfer",
                "video_reviewed": True,
                "code_context": "```java\nvoid transfer() {}\n```",
                "candidate_summary": ["Указал на порядок захвата мониторов"],
                "interviewer_insights": ["Важен анализ throughput"],
                "practical_takeaways": ["Воспроизвести deadlock на 2 потоках"],
                "ai_reference_answer": "Упорядочить блокировки по уникальному ID.",
                "key_frames": ["q1_01m25s.jpg"],
            }
        ],
    }


class TestSchema(unittest.TestCase):
    def test_valid_analysis_passes(self) -> None:
        res = validate_analysis(make_valid_analysis())
        self.assertEqual(res.errors, [])
        self.assertEqual(res.warnings, [])

    def test_invalid_topic_and_canonical_id_and_range(self) -> None:
        data = make_valid_analysis()
        q = data["questions"][0]
        q["topic"] = "UnknownTopic"
        q["canonical_id"] = "Not Kebab Case!"
        q["end_sec"] = 10
        res = validate_analysis(data)
        self.assertGreaterEqual(len(res.errors), 3)

    def test_unreviewed_video_emits_warning(self) -> None:
        data = make_valid_analysis()
        data["questions"][0]["video_reviewed"] = False
        res = validate_analysis(data)
        self.assertEqual(res.errors, [])
        self.assertEqual(len(res.warnings), 1)

    def test_youtube_url_at_adds_offset(self) -> None:
        url = youtube_url_at("https://www.youtube.com/watch?v=Z8Ox3QArEYM", 1337, 81)
        self.assertEqual(url, "https://www.youtube.com/watch?v=Z8Ox3QArEYM&t=1418s")


if __name__ == "__main__":
    unittest.main()
