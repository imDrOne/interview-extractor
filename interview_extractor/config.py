from __future__ import annotations

import json
import os
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence

DEFAULT_CONFIG_PATH = Path.home() / ".config" / "interview-extractor" / "config.json"
DEFAULT_OUTPUT_DIR = Path.home() / "interview-notes"
DEFAULT_OUTPUT_FORMAT = "plain"
DEFAULT_WORK_DIR = Path.home() / "Documents" / "interviews"
DEFAULT_BROWSER = "chrome"
DEFAULT_SUB_LANGS = "ru-orig,ru,en-orig,en"

ALLOWED_OUTPUT_FORMATS = ("plain", "obsidian")

ENV_OUTPUT_DIR = "INTERVIEW_EXTRACTOR_OUTPUT_DIR"
ENV_VAULT = "INTERVIEW_EXTRACTOR_VAULT"
ENV_FORMAT = "INTERVIEW_EXTRACTOR_FORMAT"
ENV_WORK_DIR = "INTERVIEW_EXTRACTOR_WORK_DIR"
ENV_BROWSER = "INTERVIEW_EXTRACTOR_BROWSER"
ENV_COOKIES = "INTERVIEW_EXTRACTOR_COOKIES"
ENV_SUB_LANGS = "INTERVIEW_EXTRACTOR_SUB_LANGS"


@dataclass(frozen=True)
class Settings:
    output_dir: Path
    output_format: str
    work_dir: Path
    cookies_from_browser: Optional[str]
    cookies_file: Optional[Path]
    sub_langs: str
    topics: Optional[List[str]]
    config_path: Path

    @property
    def vault(self) -> Path:
        return self.output_dir

    def to_dict(self) -> Dict[str, Any]:
        return {
            "output_dir": str(self.output_dir),
            "output_format": self.output_format,
            "work_dir": str(self.work_dir),
            "cookies_from_browser": self.cookies_from_browser,
            "cookies_file": str(self.cookies_file) if self.cookies_file else None,
            "sub_langs": self.sub_langs,
            "topics": self.topics,
            "config_path": str(self.config_path),
            "config_exists": self.config_path.exists(),
        }


def _load_config_dict(config_path: Path) -> Dict[str, Any]:
    if not config_path.exists():
        return {}
    try:
        raw = json.loads(config_path.read_text(encoding="utf-8"))
        return raw if isinstance(raw, dict) else {}
    except (OSError, json.JSONDecodeError):
        return {}


def _validate_format(fmt: str) -> str:
    cleaned = fmt.strip().lower()
    if cleaned not in ALLOWED_OUTPUT_FORMATS:
        raise ValueError(
            f"Unsupported output_format {fmt!r}; allowed: {', '.join(ALLOWED_OUTPUT_FORMATS)}"
        )
    return cleaned


def resolve_settings(
    cli_output_dir: Optional[str] = None,
    cli_vault: Optional[str] = None,
    cli_format: Optional[str] = None,
    cli_work_dir: Optional[str] = None,
    cli_browser: Optional[str] = None,
    cli_cookies: Optional[str] = None,
    cli_sub_langs: Optional[str] = None,
    config_path: Path = DEFAULT_CONFIG_PATH,
) -> Settings:
    cfg = _load_config_dict(config_path)

    raw_output_dir = (
        cli_output_dir
        or cli_vault
        or os.environ.get(ENV_OUTPUT_DIR)
        or os.environ.get(ENV_VAULT)
        or cfg.get("output_dir")
        or cfg.get("vault")
        or str(DEFAULT_OUTPUT_DIR)
    )
    raw_format = (
        cli_format
        or os.environ.get(ENV_FORMAT)
        or cfg.get("output_format")
        or DEFAULT_OUTPUT_FORMAT
    )
    raw_work = (
        cli_work_dir
        or os.environ.get(ENV_WORK_DIR)
        or cfg.get("work_dir")
        or str(DEFAULT_WORK_DIR)
    )
    raw_cookies = (
        cli_cookies
        or os.environ.get(ENV_COOKIES)
        or cfg.get("cookies_file")
    )
    raw_browser = (
        cli_browser
        or os.environ.get(ENV_BROWSER)
        or cfg.get("cookies_from_browser")
        or DEFAULT_BROWSER
    )
    raw_sub_langs = (
        cli_sub_langs
        or os.environ.get(ENV_SUB_LANGS)
        or cfg.get("sub_langs")
        or DEFAULT_SUB_LANGS
    )
    raw_topics = cfg.get("topics")
    topics: Optional[List[str]] = None
    if isinstance(raw_topics, list):
        cleaned_topics = [str(t).strip() for t in raw_topics if str(t).strip()]
        topics = cleaned_topics or None

    output_dir = Path(raw_output_dir).expanduser().resolve()
    work_dir = Path(raw_work).expanduser().resolve()
    cookies_file = Path(raw_cookies).expanduser().resolve() if raw_cookies else None
    browser = None if cookies_file is not None else raw_browser

    return Settings(
        output_dir=output_dir,
        output_format=_validate_format(str(raw_format)),
        work_dir=work_dir,
        cookies_from_browser=browser,
        cookies_file=cookies_file,
        sub_langs=str(raw_sub_langs),
        topics=topics,
        config_path=config_path,
    )


def save_config(
    config_path: Path = DEFAULT_CONFIG_PATH,
    output_dir: Optional[Path] = None,
    vault: Optional[Path] = None,
    output_format: Optional[str] = None,
    work_dir: Optional[Path] = None,
    cookies_from_browser: Optional[str] = None,
    cookies_file: Optional[Path] = None,
    sub_langs: Optional[str] = None,
    topics: Optional[Sequence[str]] = None,
) -> Dict[str, Any]:
    data = _load_config_dict(config_path)
    target_dir = output_dir if output_dir is not None else vault
    if target_dir is not None:
        data["output_dir"] = str(Path(target_dir).expanduser().resolve())
        data.pop("vault", None)
    if output_format is not None:
        data["output_format"] = _validate_format(output_format)
    if work_dir is not None:
        data["work_dir"] = str(Path(work_dir).expanduser().resolve())
    if cookies_from_browser is not None:
        data["cookies_from_browser"] = cookies_from_browser
        data.pop("cookies_file", None)
    if cookies_file is not None:
        data["cookies_file"] = str(Path(cookies_file).expanduser().resolve())
    if sub_langs is not None:
        data["sub_langs"] = sub_langs.strip()
    if topics is not None:
        cleaned = [str(t).strip() for t in topics if str(t).strip()]
        if cleaned:
            data["topics"] = cleaned
        else:
            data.pop("topics", None)

    config_path.parent.mkdir(parents=True, exist_ok=True)
    config_path.write_text(
        json.dumps(data, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    return data
