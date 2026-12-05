# interview-extractor

Двухфазный экстрактор технических Java-собеседований из YouTube в базу знаний **Obsidian** — готовый плагин для **Antigravity** и **Codex CLI** + автономный Python CLI без внешних pip-зависимостей.

Пайплайн скачивает запись и русские субтитры (с точным сдвигом таймкодов, если видео начинается не с `00:00`), сжимает транскрипт и просит AI-агента:
1. **Pass 1 (субтитры):** выделить вопросы, отсеять оффтоп и рекламу, собрать ход рассуждений кандидата, инсайты интервьюера, практические идеи для песочницы и краткую шпаргалку; сопоставить повторяющиеся вопросы с уже существующими карточками в vault.
2. **Pass 2 (кадры экрана):** для вопросов с кодом/SQL/схемами точечно извлечь кадры из MP4 через `ffmpeg`, прочитать код с экрана и встроить его вместе со скриншотами в заметки.

```mermaid
flowchart LR
    URL["YouTube URL (?t=...)"] --> DL["download\n(yt-dlp + ffmpeg -> MP4 + сдвиг SRT)"]
    DL --> PREP["prepare-transcript\n(дедуп + чанки с таймкодами)"]
    PREP --> P1["Agent Pass 1\nВопросы + инсайты + need_video"]
    VAULT["list-questions\n(каталог карточек в vault)"] --> P1
    P1 --> CHECK{"need_video?"}
    CHECK -- "Да" --> FR["extract-frames\n(MP4 fast-seek + scene-change)"]
    FR --> P2["Agent Pass 2 (vision)\nКод/SQL с экрана + 1–2 кадра"]
    P2 --> REND["validate + render-obsidian"]
    CHECK -- "Нет" --> REND
    REND --> OBS["Obsidian Vault\nInterviews/ + Questions/ + Topics/ + Attachments/"]
```

### Структура генерируемого Obsidian Vault

```text
<your-vault>/
├── Interviews/
│   └── 2026-12-05 - Java-собес на Middle Java-разработчика в Wildberries [Z8Ox3QArEYM].md
├── Questions/
│   ├── Concurrency/
│   │   └── deadlock-lock-ordering-transfers.md   # Каноническая карточка: копит кейсы из разных видео!
│   ├── PostgreSQL/
│   │   └── postgresql-non-sargable-date-index.md
│   └── Spring/
│       └── spring-transactional-self-invocation.md
├── Topics/
│   ├── Index.md                                  # Главный MOC-индекс
│   └── Concurrency.md                            # Сортировка вопросов по частоте (occurrences)
└── Attachments/
    └── Z8Ox3QArEYM/
        └── h_q1_08m42s.jpg
```

Повторяющиеся вопросы из новых собеседований дописываются в существующую карточку (`Questions/<Topic>/<canonical_id>.md`) с инкрементом `occurrences`, не затрагивая ваши ручные заметки вне маркеров `<!-- AUTO-CASES:START/END -->`.

---

## Внешние зависимости (устанавливаются пользователем)

Сам Python-пакет `interview-extractor` использует **только стандартную библиотеку Python** (`pip`-зависимостей нет), но для скачивания видео, нарезки кадров и обхода JS-проверок YouTube на вашей машине должны быть установлены следующие инструменты:

| Зависимость | Зачем нужна | Рекомендуемая установка |
|---|---|---|
| **Python 3.9+** | Выполнение CLI (`interview_extractor`) | macOS: предустановлен / `brew install python`; Linux: системный пакет |
| **`yt-dlp`** | Скачивание MP4 (до 1080p) и субтитров с YouTube | Официальный релизный бинарник (см. ниже) |
| **`ffmpeg` и `ffprobe`** | Склейка потоков, `--download-sections`, нарезка кадров | macOS: `brew install ffmpeg`; Ubuntu/Debian: `sudo apt install ffmpeg`; Windows: `winget install Gyan.FFmpeg` |
| **Node.js** *(или Deno)* | JS-рантайм для решения YouTube JS-челленджей (`--js-runtimes node`) | macOS: `brew install node` или `nvm`; Linux/Windows: [nodejs.org](https://nodejs.org/) или [deno.com](https://deno.com/) |
| **Аккаунт YouTube в браузере** | Прохождение проверки *«Sign in to confirm you're not a bot»* (`--cookies-from-browser`) | Войти в YouTube в Chrome/Safari/Firefox (либо передать `--cookies cookies.txt`) |

### Установка официального бинарника `yt-dlp` (рекомендация авторов)

Авторы `yt-dlp` рекомендуют ставить именно официальный релизный бинарник (а не сборки сторонних менеджеров пакетов), чтобы обновления через `yt-dlp -U` приходили сразу после изменений на YouTube.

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
Команда проверит `python3`, `yt-dlp`, `ffmpeg`, `ffprobe`, JS-рантайм (`node`/`deno`) и путь к вашему Obsidian vault.

---

## Установка

Репозиторий упакован как нативный мульти-провайдерный плагин: встроенный враппер `bin/interview-extractor` работает прямо из установленного плагина без обязательной установки Python-пакета в систему.

### Вариант 1. Antigravity

```bash
agy plugin install https://github.com/imDrOne/interview-extractor
agy plugin list
```

### Вариант 2. Codex CLI

```bash
codex plugin marketplace add imDrOne/interview-extractor
codex plugin add interview-extractor@interview-extractor
```

Опционально можно скопировать рекомендуемый профиль модели (`gpt-6.2-sol`, `reasoning = medium`) для запуска `codex -p interview`:
```bash
mkdir -p ~/.codex
curl -fsSL https://raw.githubusercontent.com/imDrOne/interview-extractor/main/config/interview.config.toml -o ~/.codex/interview.config.toml
```

### Вариант 3. Глобальный CLI в `PATH` (опционально)

Если хотите вызывать `interview-extractor` напрямую из любого терминала (не только через агента):

- Через `pipx`:
  ```bash
  pipx install git+https://github.com/imDrOne/interview-extractor
  ```
- Либо из клона репозитория (`install-cli` ставит только CLI + профиль Codex без дублирования ручного скилла поверх плагина, а `install` ставит всё):
  ```bash
  git clone https://github.com/imDrOne/interview-extractor.git
  cd interview-extractor
  make test
  make install-cli
  ```

---

## Первичная настройка Vault

Укажите путь к вашему Obsidian vault (сохраняется в `~/.config/interview-extractor/config.json`):

```bash
interview-extractor config --vault /path/to/your-obsidian-vault
```

Также доступны:
- `--work-dir` — где хранить скачанные `.mp4` и рабочие артефакты (по умолчанию `~/Documents/interviews`, вне Obsidian vault);
- `--browser` — браузер для `--cookies-from-browser` (по умолчанию `chrome`);
- `--cookies` — путь к `cookies.txt` (альтернатива браузеру);
- `--show` — показать итоговую конфигурацию.

Приоритет настроек: `CLI-флаг` → переменные окружения (`INTERVIEW_EXTRACTOR_VAULT`, `INTERVIEW_EXTRACTOR_WORK_DIR`, `INTERVIEW_EXTRACTOR_BROWSER`, `INTERVIEW_EXTRACTOR_COOKIES`) → `~/.config/interview-extractor/config.json` → значения по умолчанию.

---

## Использование

### В агенте

- **Antigravity** (рекомендуется модель **Gemini 4 Hydrogen High**):
  ```text
  /interview-extractor https://www.youtube.com/watch?v=<VIDEO_ID>&t=1337
  ```
- **Codex CLI** (`codex -p interview`):
  ```text
  $interview-extractor https://www.youtube.com/watch?v=<VIDEO_ID>&t=1337
  ```

### CLI-подкоманды

| Команда | Назначение |
|---|---|
| `interview-extractor doctor` | Проверка `python3`, `yt-dlp`, `ffmpeg`, `ffprobe`, `node`/`deno` и путей |
| `interview-extractor config [--vault ...] [--show]` | Просмотр и сохранение настроек по умолчанию |
| `interview-extractor download <url> [--from SEC]` | Скачивание MP4 (до 1080p) и русских субтитров со сдвигом таймкодов |
| `interview-extractor import-local --video ... --srt ... --url ... --title ...` | Импорт уже скачанного видео и субтитров |
| `interview-extractor prepare-transcript <work_dir>` | Очистка автосубтитров в `transcript.txt` и нарезка чанков |
| `interview-extractor list-questions` | Вывод каталога существующих карточек вопросов в vault |
| `interview-extractor extract-frames <work_dir> --question-id Q1 --start S --end E` | Извлечение уникальных кадров экрана из MP4 по смене сцен |
| `interview-extractor validate <analysis.json>` | Проверка JSON-разбора на соответствие схеме |
| `interview-extractor render-obsidian <analysis.json>` | Генерация заметки интервью, мерж карточек и обновление индексов в Obsidian |

---

## Разработка и тесты

```bash
make test      # 24 unit- и интеграционных теста (unittest)
make validate  # Строгая проверка плагина Antigravity (agy plugin validate --strict .)
```

Лицензия: [MIT](LICENSE).
