#!/usr/bin/env python3
"""Generate or drift-check all multi-platform artifacts from catalog/ and skills/."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from tools.adapters.registry import ALL_ADAPTERS  # noqa: E402
from tools.catalog import Catalog  # noqa: E402


def desired_outputs(catalog: Catalog | None = None, root: Path = ROOT) -> dict[Path, bytes]:
    """Run every registered adapter and return the merged {output_path: content_bytes} map."""
    cat = catalog or Catalog.load(root)
    merged: dict[Path, bytes] = {}
    for adapter in ALL_ADAPTERS:
        produced = adapter.generate(cat, root)
        for path, content in produced.items():
            if path in merged:
                raise RuntimeError(f"multiple adapters wrote {path}")
            merged[path] = content
    return merged


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true", help="exit 1 if generated files on disk differ")
    args = parser.parse_args(argv)

    outputs = desired_outputs(root=ROOT)
    if args.check:
        drifted: list[Path] = []
        for path, content in sorted(outputs.items()):
            if path.is_symlink() or not path.is_file() or path.read_bytes() != content:
                drifted.append(path)
        if drifted:
            for path in drifted:
                print(
                    f"generated drift: {path.relative_to(ROOT)} differs from catalog; run python3 tools/generate.py",
                    file=sys.stderr,
                )
            return 1
        print(f"generated outputs ok ({len(outputs)} files match catalog)")
        return 0

    for path, content in sorted(outputs.items()):
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(content)
    print(f"wrote {len(outputs)} generated files across {len(ALL_ADAPTERS)} adapters")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
