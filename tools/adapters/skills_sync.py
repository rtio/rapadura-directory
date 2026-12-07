"""Adapter syncing skills/ into .agents/skills/ for agentskills.io discovery."""

from __future__ import annotations

from pathlib import Path

from tools.adapters import copy_skill_into
from tools.catalog import Catalog


def generate(catalog: Catalog, root: Path) -> dict[Path, bytes]:
    outputs: dict[Path, bytes] = {}
    skills_dir = root / "skills"
    for child in sorted(skills_dir.iterdir()):
        if child.is_dir() and (child / "SKILL.md").is_file():
            copy_skill_into(outputs, catalog, root, root / ".agents" / "skills" / child.name, child.name)
    return outputs
