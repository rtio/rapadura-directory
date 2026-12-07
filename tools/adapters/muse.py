"""Adapter generating Meta Muse Code settings and Consumer Muse 512x512 icon."""

from __future__ import annotations

from pathlib import Path

from tools.catalog import Catalog, dump_json


def generate(catalog: Catalog, root: Path) -> dict[Path, bytes]:
    mcp_svc = catalog.service("mcp")
    mcp_url = catalog.service_url(mcp_svc)
    out_dir = root / "platforms" / "muse"
    return {
        out_dir / "muse-code-settings.json": dump_json(
            {
                "schema_version": 1,
                "mcp_servers": {
                    "rapadura": {
                        "transport": "streamable_http",
                        "url": mcp_url,
                        "headers": {},
                        "enabled": True,
                        "mode": "optional",
                    }
                },
            }
        ),
        out_dir / "icon-512.png": catalog.asset_bytes("512", root),
    }
