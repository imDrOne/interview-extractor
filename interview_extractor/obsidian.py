from __future__ import annotations

from pathlib import Path
from typing import Any, Dict, Optional

from interview_extractor.renderer import (
    list_existing_questions,
    list_existing_topics,
    render_notes,
)


def render_to_obsidian(
    analysis: Dict[str, Any],
    vault_dir: Path,
    frames_root: Optional[Path] = None,
) -> Dict[str, Any]:
    return render_notes(
        analysis=analysis,
        output_dir=vault_dir,
        output_format="obsidian",
        frames_root=frames_root,
    )


__all__ = [
    "list_existing_questions",
    "list_existing_topics",
    "render_notes",
    "render_to_obsidian",
]
