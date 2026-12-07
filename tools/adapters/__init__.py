"""Platform adapters translating catalog/ and skills/ into platform-native outputs."""

from __future__ import annotations

from pathlib import Path

from tools.catalog import Catalog


def copy_skill_into(
    outputs: dict[Path, bytes],
    catalog: Catalog,
    root: Path,
    dest_root: Path,
    skill_name: str,
) -> None:
    """Populate outputs with byte-exact copies of a shared skill folder."""
    for rel, content in catalog.skill_files(skill_name, root).items():
        outputs[dest_root / rel] = content
