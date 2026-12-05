---
name: interview-extractor
description: Extract structured technical interview questions, candidate/interviewer insights, on-screen code/SQL/diagrams, and concise reference notes from YouTube or local interview recordings into plain Markdown or Obsidian. Use when the user shares an interview video URL or local recording for study notes.
---

# Interview Extractor Workflow

Двухфазный пайплайн извлечения вопросов, кейсов, кода с экрана и шпаргалок из технических собеседований любых стеков (Java, Go, Python, Frontend, DevOps, SQL, System Design и др.) в чистый Markdown (`plain`, по умолчанию) или в формат **Obsidian** (`obsidian`).

## Рекомендуемая модель запуска

- **Antigravity:** встроенный агент `interview-extractor` (`agents/interview-extractor.md` с `model: flash` → **Gemini 4 Hydrogen High**, запуск `agy --agent interview-extractor` или выбор в `/agents`, либо делегирование из сессии на Neon).
- **Codex CLI:** опциональный профиль `interview` (`codex -p interview` → `gpt-6.2-sol`, `model_reasoning_effort = "medium"`).
- Фактически использованную модель записывайте в поле `model_used` в `analysis.json`.

## Пошаговый регламент

### Шаг 0. Определение CLI, проверка зависимостей и настроек вывода

1. Определите путь к CLI:
   - если `interview-extractor` доступен в `PATH`, используйте `CLI="interview-extractor"`;
   - иначе используйте встроенный бинарник плагина (в двух уровнях выше текущего `SKILL.md`): `CLI="<plugin_root>/bin/interview-extractor"`.
2. Проверьте внешние зависимости и текущие настройки:
   ```zsh
   "$CLI" doctor
   ```
   - Если `ok: false`, покажите пользователю недостающие зависимости и подсказки из поля `hints` и остановитесь (не устанавливайте системные пакеты в обход пользователя).
   - Проверьте `settings.output_dir`, `settings.output_format` и `settings.config_exists`. Если конфиг ещё не настроен (`config_exists: false`) и не заданы `INTERVIEW_EXTRACTOR_OUTPUT_DIR` / `INTERVIEW_EXTRACTOR_VAULT`, уточните у пользователя:
     1. куда складывать заметки (по умолчанию `~/interview-notes`);
     2. какой формат использовать: `plain` (чистый переносимый Markdown, по умолчанию) или `obsidian` (wikilinks, `![[...]]`, callouts).
     И сохраните:
     ```zsh
     "$CLI" config --output-dir "<OUTPUT_DIR>" --format "<plain|obsidian>"
     ```

### Шаг 1. Загрузка и подготовка транскрипта (детерминированный CLI)

Рабочие видео по умолчанию сохраняются в `settings.work_dir` (`~/Documents/interviews/<video_id>/`).

- Для новой ссылки YouTube (с опциональным `?t=...` в URL или `--from`, приоритет субтитров задаётся `settings.sub_langs`):
  ```zsh
  "$CLI" download "<URL>"
  ```
  *(При необходимости используйте `--cookies-from-browser <browser>`, `--cookies <cookies.txt>` или `--sub-langs <langs>`.)*
- Для уже скачанного локального `.mp4` + `.srt`:
  ```zsh
  "$CLI" import-local --video "<mp4>" --srt "<srt>" --url "<URL>" --title "<TITLE>" --from <SEC>
  ```
- Подготовка компактного транскрипта, чанков и каталога существующих карточек/тем:
  ```zsh
  "$CLI" prepare-transcript "<work_dir>/<video_id>"
  "$CLI" list-questions
  ```

### Шаг 2. Pass 1 — текстовый разбор и матчинг карточек

1. Прочитайте `meta.json`, вывод `list-questions` (`topics` и `questions`) и последовательно все чанки `chunks/chunk_01.txt`, `chunk_02.txt`, …
2. Отбросьте рекламу, продажи, оргвопросы, болтовню из чата и оффтоп.
3. Склейте вопросы, разорванные на границах чанков (чанки перекрываются на 60 секунд).
4. **Гранулярность (1 тема = 1 карточка):** не склеивайте разные самостоятельные темы в один вопрос, даже если интервьюер задал их подряд (например, *жизненный цикл бина* отдельно от *стереотипов Spring*, или *SARGability SQL* отдельно от *`CREATE INDEX CONCURRENTLY`*).
5. Сформируйте черновик `<work_dir>/<video_id>/analysis.json`:
   - `video_id`, `title`, `company`, `grade`, `date` (YYYY-MM-DD), `model_used`, `stack` (список тегов стека видео в lowercase, например `["go", "postgresql", "kafka"]` или `["react", "typescript"]`), `source_url`, `local_video_path`, `start_offset_sec`, `summary`, `questions[]`.
   - Для каждого вопроса заполните:
     - `id`: `"Q1"`, `"Q2"`, …
     - `canonical_id`: `kebab-case` (если вопрос по смыслу совпадает с существующей карточкой из `list-questions`, **обязательно переиспользуйте её `canonical_id` и `canonical_title`** — так кейсы из разных видео будут копиться в одной карточке!).
     - `canonical_title`: краткое каноническое название темы вопроса.
     - `topic`: понятное название темы (1–48 символов, без `/`, `\`, `..`), переиспользующее сложившиеся темы из `list-questions` (или из `settings.topics`, если пользователь их зафиксировал), например: `Go Core`, `Java Core`, `Concurrency`, `Spring`, `PostgreSQL`, `Kafka`, `Frontend`, `React`, `Kubernetes`, `System Design`, `Algorithms`.
     - `difficulty`: `junior` | `middle` | `senior` | `unknown`.
     - `start_sec`, `end_sec`: точный диапазон вопроса в секундах **относительно локального видео** (как в `transcript.txt`).
     - `question`: чёткая формулировка вопроса.
     - `need_video`: `true`, если по тексту слышно про код на экране, редактор, SQL-запрос, таблицу, диаграмму, лайвкодинг или условие неполно без картинки; иначе `false`.
     - `video_reason`: краткая причина (если `need_video: true`).
     - `video_reviewed`: `false` для `need_video: true` до завершения Pass 2; `true` для `need_video: false`.
     - `code_context`: `""` (заполняется в Pass 2 или если короткий код продиктован полностью).
     - `candidate_summary`: **ключевой блок** — 3–6 конкретных тезисов по ходу диалога (как рассуждал кандидат, какие приводил живые кейсы из практики, где ошибся и как исправлялся после подсказок).
     - `interviewer_insights`: **ключевой блок** — 2–5 конкретных тезисов (уточняющие и каверзные вопросы, подсказки, что именно интервьюер поправил/подчеркнул, его реальные ожидания и критерии оценки).
     - `practical_takeaways`: 1–3 конкретных кейса/гипотезы из этого разбора, которые стоит воспроизвести локально в песочнице и добавить в свой опыт.
     - `ai_reference_answer`: **лаконичная шпаргалка** (3–5 ключевых тезисов/ориентиров для самостоятельного погружения; не раздувать простынями в ущерб реальным инсайтам из собеса).
     - `key_frames`: `[]` (заполняется в Pass 2).

### Шаг 3. Pass 2 — визуальный добор для `need_video: true`

Для каждого вопроса с `need_video: true`:
1. Извлеките уникальные кадры по смене сцен напрямую из локального MP4:
   ```zsh
   "$CLI" extract-frames "<work_dir>/<video_id>" \
     --question-id <ID> --start <start_sec> --end <end_sec> --max-frames 12
   ```
2. Прочитайте `frames/<ID>/frames_manifest.json` и откройте ключевые кадры через чтение изображений: обязательно просмотрите не только начало/середину, но и **поздний кадр ближе к концу обсуждения**, чтобы поймать финальные правки кода/SQL/схем на экране.
3. Обновите объект вопроса в `analysis.json`:
   - восстановите исходный код / SQL / схему и ключевые правки кандидата в `code_context` (в fenced code block с языком);
   - дополните `candidate_summary`, `interviewer_insights`, `practical_takeaways` и `ai_reference_answer` с учётом увиденного кода;
   - укажите 1–2 наиболее информативных имени файла в `key_frames` (например `["q1_01m25s.jpg"]`);
   - выставьте `video_reviewed: true`.

### Шаг 4. Валидация и рендер заметок

```zsh
"$CLI" validate "<work_dir>/<video_id>/analysis.json"
"$CLI" render "<work_dir>/<video_id>/analysis.json"
```

Проверьте, что `validate` вернул `"valid": true` и без предупреждений о непроверенных видео-вопросах. Затем дайте пользователю короткую сводку со ссылками на итоговую заметку интервью, созданные/обновлённые карточки вопросов и главные практические находки.
