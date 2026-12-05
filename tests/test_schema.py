from __future__ import annotations

import unittest

from interview_extractor.schema import (
    validate_analysis,
    youtube_url_at,
)


def make_valid_analysis() -> dict:
    return {
        "video_id": "Z8Ox3QArEYM",
        "title": "Middle Go & PostgreSQL Interview",
        "company": "Acme",
        "grade": "Middle",
        "date": "2026-12-05",
        "model_used": "Gemini 4 Hydrogen (High)",
        "stack": ["go", "postgresql"],
        "source_url": "https://www.youtube.com/watch?v=Z8Ox3QArEYM",
        "local_video_path": "/tmp/interviews/Z8Ox3QArEYM/video.mp4",
        "start_offset_sec": 1337,
        "summary": "Техническое собеседование на Middle.",
        "questions": [
            {
                "id": "Q1",
                "canonical_id": "go-goroutine-leak",
                "canonical_title": "Утечки горутин и контекст отмены",
                "topic": "Go Core",
                "difficulty": "middle",
                "start_sec": 81,
                "end_sec": 540,
                "question": "Как диагностировать и предотвратить утечку горутин?",
                "need_video": True,
                "video_reason": "На экране код сервиса с каналом",
                "video_reviewed": True,
                "code_context": "```go\nfunc run(ctx context.Context) {}\n```",
                "candidate_summary": ["Упомянул закрытие канала и context.WithCancel"],
                "interviewer_insights": ["Важен анализ pprof goroutine dump"],
                "practical_takeaways": ["Проверить тест с goleak"],
                "ai_reference_answer": "Всегда передавать context и гарантировать выход из select.",
                "key_frames": ["q1_01m25s.jpg"],
            }
        ],
    }


class TestSchema(unittest.TestCase):
    def test_valid_analysis_passes_for_any_safe_topic_and_stack(self) -> None:
        data = make_valid_analysis()
        data["questions"][0]["topic"] = "React & TypeScript"
        res = validate_analysis(data)
        self.assertEqual(res.errors, [])
        self.assertEqual(res.warnings, [])

    def test_invalid_topic_path_traversal_canonical_id_and_range(self) -> None:
        data = make_valid_analysis()
        q = data["questions"][0]
        q["topic"] = "../bad/topic"
        q["canonical_id"] = "Not Kebab Case!"
        q["end_sec"] = 10
        data["stack"] = "not-a-list"
        res = validate_analysis(data)
        self.assertGreaterEqual(len(res.errors), 4)

    def test_preferred_topics_emits_warning_only(self) -> None:
        data = make_valid_analysis()
        res = validate_analysis(data, preferred_topics=["Concurrency", "PostgreSQL"])
        self.assertEqual(res.errors, [])
        self.assertEqual(len(res.warnings), 1)
        self.assertIn("Go Core", res.warnings[0])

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
