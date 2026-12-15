"""Adapter generating universal remote MCP client configurations from catalog/services.json."""

from __future__ import annotations

import json
from pathlib import Path

from tools.catalog import Catalog, dump_json


def _service_entries(catalog: Catalog) -> list[tuple[str, dict, str]]:
    """Return [(client_server_key, service_dict, url), ...] cleanly derived from catalog/services.json."""
    entries: list[tuple[str, dict, str]] = []
    for svc in catalog.services:
        key = "rapadura" if svc["id"] == "mcp" else f"rapadura-{svc['id']}"
        entries.append((key, svc, catalog.service_url(svc)))
    return entries


def generate(catalog: Catalog, root: Path) -> dict[Path, bytes]:
    mcp_svc = catalog.service("mcp")
    mcp_url = catalog.service_url(mcp_svc)
    services = _service_entries(catalog)

    cfg_dir = root / "platforms" / "clients" / "configs"
    outputs: dict[Path, bytes] = {}

    outputs[cfg_dir / "windsurf-mcp_config.json"] = dump_json(
        {
            "mcpServers": {
                key: {"serverUrl": url}
                for key, _, url in services
            }
        }
    )

    outputs[cfg_dir / "opencode.json"] = dump_json(
        {
            "$schema": "https://opencode.ai/config.json",
            "mcp": {
                "servers": {
                    key: {"type": "remote", "url": url}
                    for key, _, url in services
                }
            },
        }
    )

    outputs[cfg_dir / "cline-mcp-settings.json"] = dump_json(
        {
            "mcpServers": {
                key: {
                    "type": "streamableHttp",
                    "url": url,
                    "disabled": False,
                }
                for key, _, url in services
            }
        }
    )

    outputs[cfg_dir / "zed-settings.json"] = dump_json(
        {
            "context_servers": {
                key: {
                    "source": "custom",
                    "url": url,
                }
                for key, _, url in services
            }
        }
    )

    # JetBrains AI Assistant & Junie expects {"mcpServers": {"name": {"url": ...}}} without type: "remote".
    outputs[cfg_dir / "jetbrains-mcp.json"] = dump_json(
        {
            "mcpServers": {
                key: {"url": url}
                for key, _, url in services
            }
        }
    )

    outputs[cfg_dir / "kiro-mcp.json"] = dump_json(
        {
            "mcpServers": {
                key: {
                    "type": "http",
                    "url": url,
                    "disabled": False,
                }
                for key, _, url in services
            }
        }
    )

    outputs[cfg_dir / "openclaw-mcp.json"] = dump_json(
        {
            "mcp": {
                "servers": {
                    key: {
                        "transport": "streamable-http",
                        "url": url,
                    }
                    for key, _, url in services
                }
            }
        }
    )

    outputs[cfg_dir / "goose-extension.yaml"] = (
        "extensions:\n"
        "  rapadura:\n"
        "    name: Rapadura\n"
        "    type: streamable_http\n"
        "    enabled: true\n"
        f"    uri: {mcp_url}\n"
        f"    description: {json.dumps(mcp_svc['description'])}\n"
        "    timeout: 300\n"
    ).encode("utf-8")

    outputs[cfg_dir / "xai-api-remote-mcp.json"] = dump_json(
        {
            "tools": [
                {
                    "type": "mcp",
                    "server_label": key,
                    "server_url": url,
                    "allowed_tools": svc["xaiAllowedTools"],
                }
                for key, svc, url in services
            ]
        }
    )

    return outputs
