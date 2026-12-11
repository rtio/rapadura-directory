"""Adapter extending Claude Code marketplace with rapadura-sites (/mcp) alongside rapadura (/mcp/pages)."""

from __future__ import annotations

from pathlib import Path

from tools.adapters import copy_skill_into
from tools.catalog import Catalog, dump_json


def generate(catalog: Catalog, root: Path) -> dict[Path, bytes]:
    brand = catalog.brand
    pages_svc = catalog.service("pages")
    mcp_svc = catalog.service("mcp")

    plugin_root = root / "platforms" / "claude-code" / "rapadura-sites"
    outputs: dict[Path, bytes] = {}

    plugin_manifest = {
        "name": "rapadura-sites",
        "version": brand["version"],
        "description": (
            "Publish, inspect, roll back, and manage static hotsites, custom domains, "
            "and versions on Rapadura Network via /mcp."
        ),
        "author": {
            "name": brand["developerName"],
            "email": brand["contactEmail"],
            "url": brand["websiteURL"],
        },
        "homepage": brand["websiteURL"],
        "supportUrl": mcp_svc["documentationURL"],
        "documentationUrl": mcp_svc["documentationURL"],
        "privacyPolicyUrl": brand["privacyPolicyURL"],
        "repository": brand["repositoryURL"],
        "license": brand["license"],
        "keywords": [*brand["keywords"], "domains", "rollback"],
        "icon": ".claude-plugin/icon.png",
    }
    outputs[plugin_root / ".claude-plugin" / "plugin.json"] = dump_json(plugin_manifest)
    outputs[plugin_root / ".claude-plugin" / "icon.png"] = catalog.asset_bytes("1024", root)
    outputs[plugin_root / ".mcp.json"] = dump_json(
        {
            "mcpServers": {
                "rapadura": {
                    "type": "http",
                    "url": catalog.service_url(mcp_svc),
                }
            }
        }
    )
    for skill_name in [mcp_svc["skill"], *mcp_svc.get("workflowSkills", [])]:
        copy_skill_into(outputs, catalog, root, plugin_root / "skills" / skill_name, skill_name)

    outputs[plugin_root / "README.md"] = (
        "# Rapadura Sites for Claude Code\n\n"
        f"Connects Claude Code to `{catalog.service_url(mcp_svc)}` (`mcp` OAuth scope) for full "
        "static hotsite management: preflight site audits, site creation, inline/CLI publishing, `_redirects`/SPA & "
        "custom domain verification, version history, rollbacks, dry-run plans, and operation tracking.\n\n"
        "For interactive web/desktop cards (`ui://rapadura/*`) scoped strictly to `pages`, install the sibling "
        "`rapadura@rapadura` plugin.\n\n"
        "## Install\n\n"
        "```bash\n"
        "claude plugin marketplace add rtio/rapadura-directory\n"
        "claude plugin install rapadura-sites@rapadura\n"
        "```\n\n"
        "Need an account? Request access via [r@rapadura.net](mailto:r@rapadura.net).\n"
    ).encode("utf-8")

    # Preserve existing claude/plugin submission (`rapadura`) untouched while registering rapadura-sites.
    marketplace = {
        "name": "rapadura",
        "description": "Rapadura's plugins for Claude: publish and find your static pages and sites on Rapadura Network.",
        "owner": {
            "name": brand["developerName"],
            "email": brand["contactEmail"],
            "url": brand["websiteURL"],
        },
        "plugins": [
            {
                "name": "rapadura",
                "source": "./claude/plugin",
                "description": (
                    f"{pages_svc['description']} (Claude Directory plugin bundle & connector channel.)"
                ),
            },
            {
                "name": "rapadura-sites",
                "source": "./platforms/claude-code/rapadura-sites",
                "description": plugin_manifest["description"],
            },
        ],
    }
    outputs[root / ".claude-plugin" / "marketplace.json"] = dump_json(marketplace)
    return outputs
