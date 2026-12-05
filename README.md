# interview-extractor

Двухфазный экстрактор технических собеседований (любой стек: Java, Go, Python, Frontend, DevOps, SQL, System Design и др.) из YouTube или локальных записей в структурированную базу знаний Markdown — готовый плагин для **Antigravity** и **Codex CLI** + автономный Python CLI без внешних pip-зависимостей.

По умолчанию генерирует **чистый переносимый Markdown (`plain`)**, который одинаково хорошо открывается на GitHub, в VS Code, JetBrains или любом редакторе, а при необходимости переключается в режим **Obsidian (`obsidian`)** с `[[wikilinks]]`, callouts и тегами.

```mermaid
flowchart LR
    URL["YouTube URL (?t=...)"] --> DL["download\n(yt-dlp + ffmpeg -> MP4 + сдвиг SRT)"]
    DL --> PREP["prepare-transcript\n(дедуп + чанки с таймкодами)"]
    PREP --> P1["Agent Pass 1\nВопросы + стек + инсайты + need_video"]
    CAT["list-questions\n(каталог тем и карточек)"] --> P1
    P1 --> CHECK{"need_video?"}
    CHECK -- "Да" --> FR["extract-frames\n(MP4 fast-seek + scene-change)"]
    FR --> P2["Agent Pass 2 (vision)\nКод/SQL/схемы с экрана + 1–2 кадра"]
    P2 --> REND["validate + render\n(--format plain | obsidian)"]
    CHECK -- "Нет" --> REND
    REND --> OUT["База заметок\nInterviews/ + Questions/ + Topics/ + Attachments/"]
```

### Форматы вывода: `plain` (по умолчанию) vs `obsidian`

- **`plain`** *(по умолчанию)* — стандартный GitHub Flavored Markdown:
  - обычные относительные ссылки `[Title](../Questions/Topic/slug.md)` и `[Title](../../Interviews/file.md)`;
  - стандартные изображения `![frame.jpg](../../Attachments/<video_id>/frame.jpg)`;
  - обычные заголовки `##`, `####` и списки (без специфичных для Obsidian callouts `> [!info]` и тегов `topic/...`).
- **`obsidian`** — адаптированный вывод для Obsidian vault:
  - `[[wikilinks]]` и `![[Attachments/...]]`;
  - callout-блоки `> [!info]`, `> [!tip]`, `> [!example]`, `> [!success]`;
  - теги `topic/...` и `moc` в YAML Properties.

Повторяющиеся вопросы из разных собеседований автоматически дописываются в одну каноническую карточку (`Questions/<Topic>/<canonical_id>.md`) с увеличением счётчика `occurrences`, сохраняя ваши ручные заметки вне маркеров `<!-- AUTO-CASES:START/END -->`.

---

## Внешние зависимости (устанавливаются пользователем)

Сам Python-пакет `interview-extractor` использует **только стандартную библиотеку Python** (`pip`-зависимостей нет), но для скачивания видео, нарезки кадров и обхода JS-проверок YouTube на вашей машине должны быть установлены:

| Зависимость | Зачем нужна | Рекомендуемая установка |
|---|---|---|
| **Python 3.9+** | Выполнение CLI (`interview_extractor`) | macOS: предустановлен / `brew install python`; Linux: системный пакет |
| **`yt-dlp`** | Скачивание MP4 (до 1080p) и субтитров с YouTube | Официальный релизный бинарник (см. ниже) |
| **`ffmpeg` и `ffprobe`** | Склейка потоков, `--download-sections`, нарезка кадров | macOS: `brew install ffmpeg`; Ubuntu/Debian: `sudo apt install ffmpeg`; Windows: `winget install Gyan.FFmpeg` |
| **Node.js** *(или Deno)* | JS-рантайм для решения YouTube JS-челленджей (`--js-runtimes node`) | macOS: `brew install node` или `nvm`; Linux/Windows: [nodejs.org](https://nodejs.org/) или [deno.com](https://deno.com/) |
| **Аккаунт YouTube в браузере** | Прохождение проверки *«Sign in to confirm you're not a bot»* (`--cookies-from-browser`) | Войти в YouTube в Chrome/Safari/Firefox (либо передать `--cookies cookies.txt`) |

### Установка официального бинарника `yt-dlp` (рекомендация авторов)

Авторы `yt-dlp` рекомендуют ставить официальный релизный бинарник (а не сборки сторонних менеджеров пакетов), чтобы обновления через `yt-dlp -U` приходили сразу после изменений на YouTube.

**macOS:**
1. Скачайте `yt-dlp_macos` со страницы [релизов yt-dlp](https://github.com/yt-dlp/yt-dlp/releases/latest).
2. Переместите в каталог из `PATH` (например `~/.local/bin`), выдайте права на выполнение и снимите карантин macOS Gatekeeper:
   ```zsh
   mkdir -p ~/.local/bin
   mv ~/Downloads/yt-dlp_macos ~/.local/bin/yt-dlp
   chmod a+rx ~/.local/bin/yt-dlp
   xattr -d com.apple.quarantine ~/.local/bin/yt-dlp
   yt-dlp --version
   ```

**Linux:**
```bash
mkdir -p ~/.local/bin
curl -L https://github.com/yt-dlp/yt-dlp/releases/latest/download/yt-dlp -o ~/.local/bin/yt-dlp
chmod a+rx ~/.local/bin/yt-dlp
```

**Windows:** скачайте `yt-dlp.exe` из релизов и добавьте путь к нему в `PATH`.

> **Обновление `yt-dlp`:** периодически запускайте `yt-dlp -U`.
>
> **Примечание о cookies на macOS:** при первом обращении к `--cookies-from-browser chrome` macOS может запросить пароль связки ключей (`Chrome Safe Storage`) — это штатный доступ для чтения cookies. Если вы не хотите давать доступ к браузеру, экспортируйте cookies в файл и укажите его через `interview-extractor config --cookies /path/to/cookies.txt`.

### Проверка окружения

После установки плагина или CLI выполните:
```zsh
interview-extractor doctor
```
Команда проверит `python3`, `yt-dlp`, `ffmpeg`, `ffprobe`, JS-рантайм (`node`/`deno`), `output_dir` и `output_format`.

---

## Установка и фиксация модели

Репозиторий упакован как нативный мульти-провайдерный плагин: встроенный враппер `bin/interview-extractor` работает прямо из установленного плагина без обязательной отдельной установки Python-пакета.

### Вариант 1. Antigravity

```bash
agy plugin install https://github.com/imDrOne/interview-extractor
agy plugin list
```

Плагин поставляет не только скилл (`skills/interview-extractor/SKILL.md`), но и **нативного агента** (`agents/interview-extractor.md`) с зафиксированным тиром модели (`model: flash` → Gemini 4 Hydrogen High):
```bash
# Запуск напрямую в CLI или выбор через /agents в интерактивной сессии
agy --agent interview-extractor "Разбери собеседование: https://www.youtube.com/watch?v=..."
```
Либо просто вызовите скилл `/interview-extractor <URL>` в обычном чате.

### Вариант 2. Codex CLI

```bash
codex plugin marketplace add imDrOne/interview-extractor
codex plugin add interview-extractor@interview-extractor
```

Для Codex модель задаётся через именованный профиль (`config/interview.config.toml`: `gpt-6.2-sol`, `reasoning = medium`):
```bash
mkdir -p ~/.codex
curl -fsSL https://raw.githubusercontent.com/imDrOne/interview-extractor/main/config/interview.config.toml -o ~/.codex/interview.config.toml
codex -p interview
```

### Вариант 3. Глобальный CLI в `PATH` (опционально)

- Через `pipx`:
  ```bash
  pipx install git+https://github.com/imDrOne/interview-extractor
  ```
- Либо из клона репозитория (`install-cli` ставит только CLI + профиль Codex без дублирования ручного скилла поверх плагина):
  ```bash
  git clone https://github.com/imDrOne/interview-extractor.git
  cd interview-extractor
  make test
  make install-cli
  ```

---

## Настройка (формат, папка заметок, языки и темы)

Настройки хранятся в `~/.config/interview-extractor/config.json`:

```bash
# По умолчанию: output_dir=~/interview-notes, output_format=plain, sub_langs=ru-orig,ru,en-orig,en
interview-extractor config --output-dir ~/my-interview-notes --format plain

# Для тех, кто просматривает заметки в Obsidian:
interview-extractor config --output-dir /path/to/obsidian-vault --format obsidian

# Приоритет субтитров (например, сначала английские):
interview-extractor config --sub-langs en-orig,en,ru-orig,ru

# Опционально: зафиксировать список папок тем (иначе LLM определяет темы свободно по видео):
interview-extractor config --topics "Go Core,Concurrency,PostgreSQL,Kafka,System Design"

# Посмотреть итоговую конфигурацию:
interview-extractor config --show
```

Приоритет разрешения настроек:
`CLI-флаг` → переменные окружения (`INTERVIEW_EXTRACTOR_OUTPUT_DIR` / `INTERVIEW_EXTRACTOR_VAULT`, `INTERVIEW_EXTRACTOR_FORMAT`, `INTERVIEW_EXTRACTOR_WORK_DIR`, `INTERVIEW_EXTRACTOR_BROWSER`, `INTERVIEW_EXTRACTOR_COOKIES`, `INTERVIEW_EXTRACTOR_SUB_LANGS`) → `~/.config/interview-extractor/config.json` → значения по умолчанию.

---

## Справочник CLI-подкоманд

| Команда | Назначение |
|---|---|
| `interview-extractor doctor` | Проверка `python3`, `yt-dlp`, `ffmpeg`, `ffprobe`, `node`/`deno` и настроек |
| `interview-extractor config [...]` | Просмотр и сохранение `output_dir`, `format`, `work_dir`, `sub_langs`, `topics` |
| `interview-extractor download <url> [--from SEC]` | Скачивание MP4 (до 1080p) и сдвинутых SRT-субтитров |
| `interview-extractor import-local --video ... --srt ... --url ... --title ...` | Импорт уже скачанного видео и субтитров |
| `interview-extractor prepare-transcript <work_dir>` | Очистка автосубтитров в `transcript.txt` и нарезка чанков |
| `interview-extractor list-questions` | Вывод каталога существующих тем и карточек вопросов |
| `interview-extractor extract-frames <work_dir> --question-id Q1 --start S --end E` | Извлечение уникальных кадров экрана из MP4 по смене сцен |
| `interview-extractor validate <analysis.json>` | Проверка JSON-разбора на соответствие схеме |
| `interview-extractor render <analysis.json> [--format plain\|obsidian]` | Генерация заметок, мерж карточек и обновление индексов (`render-obsidian` — алиас для `--format obsidian`) |

---

## Разработка и тесты

```bash
make test      # 28 unit- и интеграционных тестов (unittest)
make validate  # Строгая проверка плагина Antigravity (agy plugin validate --strict .)
```

Лицензия: [MIT](LICENSE).
