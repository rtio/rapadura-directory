#!/usr/bin/env python3
"""Build deterministic distribution archives for all multi-platform submission packages."""

from __future__ import annotations

import argparse
import gzip
import io
import stat
import sys
import tarfile
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from tools.catalog import Catalog  # noqa: E402

FIXED_EPOCH = 1765065600  # 2025-12-07T00:00:00Z (fixed reproducible archive timestamp)
FIXED_ZIP_DATE = (2025, 12, 7, 0, 0, 0)


def _iter_source_files(
    source_dir: Path,
    allowlist: tuple[str, ...] | None = None,
) -> list[tuple[str, bytes]]:
    if allowlist is not None:
        files: list[tuple[str, bytes]] = []
        for rel in sorted(allowlist):
            target = source_dir / rel
            if target.is_symlink():
                raise ValueError(f"symlinks are forbidden in release packages: {target}")
            if not target.is_file():
                raise FileNotFoundError(f"allowlisted package file missing: {target}")
            files.append((rel, target.read_bytes()))
        return files

    files = []
    for path in sorted(source_dir.rglob("*")):
        if path.is_symlink():
            raise ValueError(f"symlinks are forbidden in release packages: {path}")
        if path.is_file():
            if "__pycache__" in path.parts or path.suffix in {".pyc", ".pyo"} or path.name == ".DS_Store":
                continue
            files.append((path.relative_to(source_dir).as_posix(), path.read_bytes()))
    return files


def build_deterministic_zip(
    source_dir: Path,
    output_path: Path,
    allowlist: tuple[str, ...] | None = None,
) -> Path:
    entries = _iter_source_files(source_dir, allowlist=allowlist)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(output_path, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        for rel, data in entries:
            info = zipfile.ZipInfo(rel, date_time=FIXED_ZIP_DATE)
            info.external_attr = (stat.S_IFREG | 0o644) << 16
            info.compress_type = zipfile.ZIP_DEFLATED
            zf.writestr(info, data)
    return output_path


def build_deterministic_targz(source_dir: Path, output_path: Path, prefix: str = "") -> Path:
    entries = _iter_source_files(source_dir)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    tar_buf = io.BytesIO()
    with tarfile.open(fileobj=tar_buf, mode="w", format=tarfile.PAX_FORMAT) as tf:
        for rel, data in entries:
            arcname = f"{prefix.rstrip('/')}/{rel}" if prefix else rel
            info = tarfile.TarInfo(arcname)
            info.size = len(data)
            info.mtime = FIXED_EPOCH
            info.mode = 0o644
            info.uid = 0
            info.gid = 0
            info.uname = ""
            info.gname = ""
            tf.addfile(info, io.BytesIO(data))
    with output_path.open("wb") as raw_out:
        with gzip.GzipFile(filename="", mode="wb", fileobj=raw_out, mtime=0) as gz:
            gz.write(tar_buf.getvalue())
    return output_path


def build_all(output_dir: Path, catalog: Catalog | None = None, root: Path = ROOT) -> list[Path]:
    cat = catalog or Catalog.load(root)
    version = f"v{cat.brand['version']}"
    outputs = [
        build_deterministic_targz(
            root / "platforms" / "gemini" / "rapadura",
            output_dir / f"rapadura-gemini-{version}.tar.gz",
            prefix="rapadura",
        ),
        build_deterministic_zip(
            root / "platforms" / "antigravity" / "rapadura",
            output_dir / f"rapadura-antigravity-{version}.zip",
        ),
        build_deterministic_zip(
            root / "platforms" / "cursor" / "rapadura",
            output_dir / f"rapadura-cursor-{version}.zip",
        ),
        build_deterministic_zip(
            root / "platforms" / "copilot" / "rapadura",
            output_dir / f"rapadura-copilot-{version}.zip",
        ),
        build_deterministic_zip(
            root / "platforms" / "m365-copilot",
            output_dir / f"rapadura-m365-copilot-{version}.zip",
            allowlist=("ai-plugin.json", "color.png", "declarativeAgent.json", "manifest.json", "outline.png"),
        ),
    ]
    return outputs


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output-dir", default="dist", help="destination directory for release packages")
    args = parser.parse_args(argv)

    built = build_all(Path(args.output_dir))
    for path in built:
        print(f"wrote {path} ({path.stat().st_size} bytes)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
