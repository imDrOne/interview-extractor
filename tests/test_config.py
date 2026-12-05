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
            self.assertEqual(s.output_dir, (Path.home() / "interview-notes").resolve())
            self.assertEqual(s.vault, s.output_dir)
            self.assertEqual(s.output_format, "plain")
            self.assertEqual(s.work_dir, (Path.home() / "Documents" / "interviews").resolve())
            self.assertEqual(s.cookies_from_browser, "chrome")
            self.assertEqual(s.sub_langs, "ru-orig,ru,en-orig,en")
            self.assertIsNone(s.topics)
            self.assertIsNone(s.cookies_file)

    def test_precedence_cli_over_env_over_file(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            cfg_path = tmp_path / "config.json"
            save_config(
                config_path=cfg_path,
                output_dir=tmp_path / "file-notes",
                output_format="obsidian",
                work_dir=tmp_path / "file-work",
                cookies_from_browser="safari",
                sub_langs="en-orig,en",
                topics=["Go Core", "Kubernetes"],
            )
            env = {
                "INTERVIEW_EXTRACTOR_OUTPUT_DIR": str(tmp_path / "env-notes"),
                "INTERVIEW_EXTRACTOR_FORMAT": "plain",
                "INTERVIEW_EXTRACTOR_BROWSER": "firefox",
                "INTERVIEW_EXTRACTOR_SUB_LANGS": "de,en",
            }
            with patch.dict(os.environ, env, clear=True):
                s_env = resolve_settings(config_path=cfg_path)
                self.assertEqual(s_env.output_dir, (tmp_path / "env-notes").resolve())
                self.assertEqual(s_env.output_format, "plain")
                self.assertEqual(s_env.work_dir, (tmp_path / "file-work").resolve())
                self.assertEqual(s_env.cookies_from_browser, "firefox")
                self.assertEqual(s_env.sub_langs, "de,en")
                self.assertEqual(s_env.topics, ["Go Core", "Kubernetes"])

                s_cli = resolve_settings(
                    cli_output_dir=str(tmp_path / "cli-notes"),
                    cli_format="obsidian",
                    cli_browser="brave",
                    cli_sub_langs="ru,en",
                    config_path=cfg_path,
                )
                self.assertEqual(s_cli.output_dir, (tmp_path / "cli-notes").resolve())
                self.assertEqual(s_cli.output_format, "obsidian")
                self.assertEqual(s_cli.cookies_from_browser, "brave")
                self.assertEqual(s_cli.sub_langs, "ru,en")

    def test_save_config_merges_and_validates_format(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            cfg_path = Path(tmp) / "nested" / "config.json"
            save_config(config_path=cfg_path, output_dir=Path("/tmp/n1"), output_format="obsidian")
            save_config(config_path=cfg_path, cookies_from_browser="safari", topics=["Python"])
            raw = json.loads(cfg_path.read_text(encoding="utf-8"))
            self.assertEqual(raw["output_dir"], str(Path("/tmp/n1").resolve()))
            self.assertEqual(raw["output_format"], "obsidian")
            self.assertEqual(raw["cookies_from_browser"], "safari")
            self.assertEqual(raw["topics"], ["Python"])

            with self.assertRaises(ValueError):
                save_config(config_path=cfg_path, output_format="notion")


if __name__ == "__main__":
    unittest.main()
