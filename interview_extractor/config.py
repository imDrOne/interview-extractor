from __future__ import annotations

import json
import os
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, Optional

DEFAULT_CONFIG_PATH = Path.home() / ".config" / "interview-extractor" / "config.json"
DEFAULT_VAULT_DIR = Path.home() / "obsidian-interviews"
DEFAULT_WORK_DIR = Path.home() / "Documents" / "interviews"
DEFAULT_BROWSER = "chrome"

ENV_VAULT = "INTERVIEW_EXTRACTOR_VAULT"
ENV_WORK_DIR = "INTERVIEW_EXTRACTOR_WORK_DIR"
ENV_BROWSER = "INTERVIEW_EXTRACTOR_BROWSER"
ENV_COOKIES = "INTERVIEW_EXTRACTOR_COOKIES"


@dataclass(frozen=True)
class Settings:
    vault: Path
    work_dir: Path
    cookies_from_browser: Optional[str]
    cookies_file: Optional[Path]
    config_path: Path

    def to_dict(self) -> Dict[str, Any]:
        return {
            "vault": str(self.vault),
            "work_dir": str(self.work_dir),
            "cookies_from_browser": self.cookies_from_browser,
            "cookies_file": str(self.cookies_file) if self.cookies_file else None,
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


def resolve_settings(
    cli_vault: Optional[str] = None,
    cli_work_dir: Optional[str] = None,
    cli_browser: Optional[str] = None,
    cli_cookies: Optional[str] = None,
    config_path: Path = DEFAULT_CONFIG_PATH,
) -> Settings:
    cfg = _load_config_dict(config_path)

    raw_vault = (
        cli_vault
        or os.environ.get(ENV_VAULT)
        or cfg.get("vault")
        or str(DEFAULT_VAULT_DIR)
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

    vault = Path(raw_vault).expanduser().resolve()
    work_dir = Path(raw_work).expanduser().resolve()
    cookies_file = Path(raw_cookies).expanduser().resolve() if raw_cookies else None
    browser = None if cookies_file is not None else raw_browser

    return Settings(
        vault=vault,
        work_dir=work_dir,
        cookies_from_browser=browser,
        cookies_file=cookies_file,
        config_path=config_path,
    )


def save_config(
    config_path: Path = DEFAULT_CONFIG_PATH,
    vault: Optional[Path] = None,
    work_dir: Optional[Path] = None,
    cookies_from_browser: Optional[str] = None,
    cookies_file: Optional[Path] = None,
) -> Dict[str, Any]:
    data = _load_config_dict(config_path)
    if vault is not None:
        data["vault"] = str(Path(vault).expanduser().resolve())
    if work_dir is not None:
        data["work_dir"] = str(Path(work_dir).expanduser().resolve())
    if cookies_from_browser is not None:
        data["cookies_from_browser"] = cookies_from_browser
        data.pop("cookies_file", None)
    if cookies_file is not None:
        data["cookies_file"] = str(Path(cookies_file).expanduser().resolve())

    config_path.parent.mkdir(parents=True, exist_ok=True)
    config_path.write_text(
        json.dumps(data, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    return data
