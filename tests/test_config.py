from __future__ import annotations

import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from interview_extractor.config import resolve_settings, save_config


class TestConfig(unittest.TestCase):
    def test_defaults_when_no_config_or_env(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            cfg_path = Path(tmp) / "config.json"
            with patch.dict(os.environ, {}, clear=True):
                s = resolve_settings(config_path=cfg_path)
            self.assertEqual(s.vault, (Path.home() / "obsidian-interviews").resolve())
            self.assertEqual(s.work_dir, (Path.home() / "Documents" / "interviews").resolve())
            self.assertEqual(s.cookies_from_browser, "chrome")
            self.assertIsNone(s.cookies_file)

    def test_precedence_cli_over_env_over_file(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            cfg_path = tmp_path / "config.json"
            save_config(
                config_path=cfg_path,
                vault=tmp_path / "file-vault",
                work_dir=tmp_path / "file-work",
                cookies_from_browser="safari",
            )
            env = {
                "INTERVIEW_EXTRACTOR_VAULT": str(tmp_path / "env-vault"),
                "INTERVIEW_EXTRACTOR_BROWSER": "firefox",
            }
            with patch.dict(os.environ, env, clear=True):
                # ENV overrides file; file provides work_dir
                s_env = resolve_settings(config_path=cfg_path)
                self.assertEqual(s_env.vault, (tmp_path / "env-vault").resolve())
                self.assertEqual(s_env.work_dir, (tmp_path / "file-work").resolve())
                self.assertEqual(s_env.cookies_from_browser, "firefox")

                # CLI overrides ENV and file
                s_cli = resolve_settings(
                    cli_vault=str(tmp_path / "cli-vault"),
                    cli_browser="brave",
                    config_path=cfg_path,
                )
                self.assertEqual(s_cli.vault, (tmp_path / "cli-vault").resolve())
                self.assertEqual(s_cli.cookies_from_browser, "brave")

    def test_save_config_merges_existing_values(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            cfg_path = Path(tmp) / "nested" / "config.json"
            save_config(config_path=cfg_path, vault=Path("/tmp/v1"))
            save_config(config_path=cfg_path, cookies_from_browser="safari")
            raw = json.loads(cfg_path.read_text(encoding="utf-8"))
            self.assertEqual(raw["vault"], str(Path("/tmp/v1").resolve()))
            self.assertEqual(raw["cookies_from_browser"], "safari")


if __name__ == "__main__":
    unittest.main()
