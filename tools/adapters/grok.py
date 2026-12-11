"""Adapter generating Grok Build / Grok Bot marketplace, .grok-plugin/, and xai-org PR template."""

from __future__ import annotations

from pathlib import Path

from tools.adapters import copy_skill_into
from tools.catalog import Catalog, dump_json


def generate(catalog: Catalog, root: Path) -> dict[Path, bytes]:
    brand = catalog.brand
    mcp_svc = catalog.service("mcp")
    pages_svc = catalog.service("pages")
    mcp_url = catalog.service_url(mcp_svc)

    plugin_dir = root / "platforms" / "grok" / "rapadura"
    outputs: dict[Path, bytes] = {}

    entry_base = {
        "name": brand["name"],
        "description": mcp_svc["description"],
        "category": "deployment",
        "homepage": brand["websiteURL"],
        "keywords": ["rapadura", "rapadura pages", "rapadura sites", "rapadura.space"],
        "domains": ["rapadura.net", "rapadura.space", "agents.rapadura.net"],
    }

    outputs[root / ".grok-plugin" / "marketplace.json"] = dump_json(
        {
            "name": "rapadura",
            "description": "Rapadura Network plugin marketplace for Grok Build and Grok Bot.",
            "owner": {"name": brand["developerName"]},
            "plugins": [
                {
                    **entry_base,
                    "source": "./platforms/grok/rapadura",
                }
            ],
        }
    )

    outputs[plugin_dir / ".grok-plugin" / "plugin.json"] = dump_json(
        {
            "name": brand["name"],
            "version": brand["version"],
            "description": mcp_svc["description"],
            "author": {
                "name": brand["developerName"],
                "url": brand["websiteURL"],
            },
            "repository": brand["repositoryURL"],
            "license": brand["license"],
            "keywords": [*brand["keywords"], "domains"],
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

    outputs[plugin_dir / "assets" / "logo.svg"] = catalog.asset_bytes("svg", root)
    for skill_name in [mcp_svc["skill"], *mcp_svc.get("workflowSkills", [])]:
        copy_skill_into(outputs, catalog, root, plugin_dir / "skills" / skill_name, skill_name)

    outputs[plugin_dir / "README.md"] = (
        "# Rapadura for Grok\n\n"
        f"Connects Grok Build / Grok Bot to `{mcp_url}` over Streamable HTTP (with interactive OAuth 2.1 DCR "
        "token caching or `RAPADURA_TOKEN` bearer headers in CI) and bundles `rapadura-sites` plus "
        "the static-site deploy, redirects/domains, and rollback workflow skills.\n\n"
        f"Consumer Grok Connectors (`grok.com/connectors`) can add `{catalog.service_url(pages_svc)}` as a custom MCP connector.\n"
    ).encode("utf-8")

    # Template entry for a future PR against xai-org/plugin-marketplace once approved.
    outputs[root / "platforms" / "grok" / "xai-marketplace-entry.json"] = dump_json(
        {
            **entry_base,
            "source": {
                "source": "url",
                "url": f"{brand['repositoryURL']}.git",
                "path": "platforms/grok/rapadura",
                "sha": "REPLACE_WITH_40_CHAR_MAIN_COMMIT_SHA",
            },
        }
    )

    return outputs
