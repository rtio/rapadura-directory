"""Adapter generating Official MCP Registry server.json files for all catalog services."""

from __future__ import annotations

from pathlib import Path

from tools.catalog import Catalog, dump_json

SERVER_SCHEMA = "https://static.modelcontextprotocol.io/schemas/2025-12-11/server.schema.json"


def generate(catalog: Catalog, root: Path) -> dict[Path, bytes]:
    brand = catalog.brand
    outputs: dict[Path, bytes] = {}
    out_dir = root / "platforms" / "mcp-registry"

    for svc in catalog.services:
        doc = {
            "$schema": SERVER_SCHEMA,
            "name": svc["registryName"],
            "title": svc["title"],
            "description": svc["description"],
            "version": brand["version"],
            "websiteUrl": brand["websiteURL"],
            "repository": {
                "url": brand["repositoryURL"],
                "source": "github",
                "id": brand["repositoryId"],
            },
            "icons": [
                {
                    "src": brand["iconURL"],
                    "mimeType": "image/svg+xml",
                    "sizes": ["any"],
                }
            ],
            "remotes": [
                {
                    "type": svc["transport"],
                    "url": catalog.service_url(svc),
                }
            ],
        }
        outputs[out_dir / f"server.{svc['id']}.json"] = dump_json(doc)

    return outputs
