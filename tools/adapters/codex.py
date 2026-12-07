"""Adapter generating Codex local marketplace and .codex-plugin/ bundle."""

from __future__ import annotations

from pathlib import Path

from tools.adapters import copy_skill_into
from tools.catalog import Catalog, dump_json


def generate(catalog: Catalog, root: Path) -> dict[Path, bytes]:
    brand = catalog.brand
    mcp_svc = catalog.service("mcp")
    pages_svc = catalog.service("pages")
    mcp_url = catalog.service_url(mcp_svc)

    plugin_dir = root / "platforms" / "codex" / "rapadura"
    outputs: dict[Path, bytes] = {}

    outputs[root / ".agents" / "plugins" / "marketplace.json"] = dump_json(
        {
            "name": brand["name"],
            "interface": {
                "displayName": f"{brand['displayName']} Plugins",
            },
            "plugins": [
                {
                    "name": brand["name"],
                    "source": {
                        "source": "local",
                        "path": "./platforms/codex/rapadura",
                    },
                    "policy": {
                        "installation": "AVAILABLE",
                        "authentication": "ON_INSTALL",
                    },
                    "category": "Productivity",
                }
            ],
        }
    )

    outputs[plugin_dir / ".codex-plugin" / "plugin.json"] = dump_json(
        {
            "schema_version": "v1",
            "name": brand["name"],
            "display_name": brand["displayName"],
            "description": mcp_svc["description"],
            "version": brand["version"],
            "author": brand["developerName"],
            "extensions": {
                "com.openai": {
                    "presentation": {
                        "icon": "assets/icon.png",
                        "category": brand["category"],
                    },
                    "mcp_servers": "./.mcp.json",
                }
            },
        }
    )

    outputs[plugin_dir / ".mcp.json"] = dump_json(
        {
            "mcpServers": {
                "rapadura": {
                    "type": "http",
                    "url": mcp_url,
                }
            }
        }
    )

    outputs[plugin_dir / "assets" / "icon.png"] = catalog.asset_bytes("512", root)
    copy_skill_into(outputs, catalog, root, plugin_dir / "skills" / mcp_svc["skill"], mcp_svc["skill"])
    copy_skill_into(outputs, catalog, root, plugin_dir / "skills" / pages_svc["skill"], pages_svc["skill"])

    outputs[plugin_dir / "README.md"] = (
        "# Rapadura for OpenAI Codex\n\n"
        f"Connects Codex to `{mcp_url}` via OAuth 2.1 (`mcp` scope) alongside `rapadura-sites` and `rapadura-pages` skills.\n\n"
        "## Install via Codex marketplace\n\n"
        "```bash\n"
        "codex plugin marketplace add rtio/rapadura-directory\n"
        "codex plugin add rapadura@rapadura\n"
        "```\n\n"
        "Consumer ChatGPT & Codex universal directory submissions (`/mcp/pages`) are packaged in [`../../../chatgpt/`](../../../chatgpt/README.md).\n"
    ).encode("utf-8")

    return outputs
