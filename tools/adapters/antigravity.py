"""Adapter generating Google Antigravity native plugin (plugin.json, mcp_config.json, rules, skills)."""

from __future__ import annotations

from pathlib import Path

from tools.adapters import copy_skill_into
from tools.catalog import Catalog, dump_json


def generate(catalog: Catalog, root: Path) -> dict[Path, bytes]:
    brand = catalog.brand
    mcp_svc = catalog.service("mcp")
    pages_svc = catalog.service("pages")
    mcp_url = catalog.service_url(mcp_svc)

    plugin_dir = root / "platforms" / "antigravity" / "rapadura"
    outputs: dict[Path, bytes] = {}

    outputs[plugin_dir / "plugin.json"] = dump_json(
        {
            "name": brand["name"],
            "displayName": brand["displayName"],
            "version": brand["version"],
            "description": mcp_svc["description"],
            "logo": "assets/icon.svg",
            "suggestedPrompts": [
                "Show my Rapadura identity and site quota limits",
                "List my Rapadura static hotsites",
                "Publish this build directory to my Rapadura site",
            ],
            "keywords": brand["keywords"],
            "author": {
                "name": brand["developerName"],
                "url": brand["websiteURL"],
            },
            "homepage": brand["websiteURL"],
            "repository": brand["repositoryURL"],
            "license": brand["license"],
            "skills": ["./skills"],
        }
    )

    outputs[plugin_dir / "mcp_config.json"] = dump_json(
        {
            "mcpServers": {
                "rapadura": {
                    "url": mcp_url,
                }
            }
        }
    )

    outputs[plugin_dir / "assets" / "icon.svg"] = catalog.asset_bytes("svg", root)

    outputs[plugin_dir / "rules" / "AGENTS.md"] = (
        "# Rapadura Antigravity Rules\n\n"
        f"- Remote MCP endpoint: `{mcp_url}` (Streamable HTTP, OAuth 2.1).\n"
        "- Confirm with the user before `create_site`, `publish_site`, `rollback_site`, `delete_site`, "
        "`request_domain`, or `remove_domain`. Published hotsites are public.\n"
        "- Exclude `.env`, private keys, and server-side code from uploads.\n"
        "- Verify operation completion via `get_operation` rather than assuming writes are immediately live.\n"
    ).encode("utf-8")

    copy_skill_into(outputs, catalog, root, plugin_dir / "skills" / mcp_svc["skill"], mcp_svc["skill"])
    copy_skill_into(outputs, catalog, root, plugin_dir / "skills" / pages_svc["skill"], pages_svc["skill"])

    outputs[plugin_dir / "README.md"] = (
        "# Rapadura Plugin for Google Antigravity\n\n"
        f"Native Antigravity plugin bundling `mcp_config.json` (`{mcp_url}`), consolidated `rules/AGENTS.md`, "
        "and both shared Agent Skills.\n\n"
        "Validate locally:\n\n"
        "```bash\n"
        "agy plugin validate --strict platforms/antigravity/rapadura\n"
        "```\n"
    ).encode("utf-8")

    return outputs
