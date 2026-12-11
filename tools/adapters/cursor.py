"""Adapter generating Cursor marketplace, native Cursor plugin, rule, skills, and deeplinks."""

from __future__ import annotations

from pathlib import Path

from tools.adapters import copy_skill_into
from tools.catalog import Catalog, dump_json


def generate(catalog: Catalog, root: Path) -> dict[Path, bytes]:
    brand = catalog.brand
    mcp_svc = catalog.service("mcp")
    pages_svc = catalog.service("pages")
    mcp_url = catalog.service_url(mcp_svc)
    pages_url = catalog.service_url(pages_svc)

    plugin_dir = root / "platforms" / "cursor" / "rapadura"
    outputs: dict[Path, bytes] = {}

    outputs[root / ".cursor-plugin" / "marketplace.json"] = dump_json(
        {
            "name": "rapadura",
            "owner": {
                "name": brand["developerName"],
                "email": brand["contactEmail"],
            },
            "metadata": {
                "description": "Rapadura Network plugins, MCP connectors, and Agent Skills for Cursor.",
            },
            "plugins": [
                {
                    "name": brand["name"],
                    "source": "platforms/cursor/rapadura",
                    "description": mcp_svc["description"],
                }
            ],
        }
    )

    outputs[plugin_dir / ".cursor-plugin" / "plugin.json"] = dump_json(
        {
            "name": brand["name"],
            "displayName": brand["displayName"],
            "description": mcp_svc["description"],
            "version": brand["version"],
            "author": {
                "name": brand["developerName"],
                "email": brand["contactEmail"],
            },
            "publisher": brand["developerName"],
            "homepage": brand["websiteURL"],
            "repository": brand["repositoryURL"],
            "license": brand["license"],
            "logo": "assets/icon.png",
            "keywords": brand["keywords"],
            "category": brand["category"],
            "skills": "./skills",
            "rules": "./rules",
            "mcpServers": "./mcp.json",
        }
    )

    outputs[plugin_dir / "mcp.json"] = dump_json(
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
    for skill_name in [mcp_svc["skill"], *mcp_svc.get("workflowSkills", [])]:
        copy_skill_into(outputs, catalog, root, plugin_dir / "skills" / skill_name, skill_name)

    outputs[plugin_dir / "rules" / "rapadura.mdc"] = (
        "---\n"
        "description: Rapadura static hosting safety, preflight, and idempotency rules\n"
        "alwaysApply: false\n"
        "---\n\n"
        "- Static hotsites on Rapadura serve static files only (HTML, CSS, JS, images, fonts, PDFs, JSON, `_redirects`). "
        "Never include `.env`, SSH keys, `wp-config.php`, or `.php`/server scripts in uploads.\n"
        "- Run `preflight_static_site.py` from `rapadura-deploy-site` before publishing to catch broken links, case mismatches, and invalid `_redirects` rules.\n"
        "- Always confirm with the user before `publish_site`, `create_site`, `rollback_site`, `delete_site`, "
        "`request_domain`, or `remove_domain`. Published hotsites are public.\n"
        "- Reuse the same `request_key` only when retrying an identical uncertain write; inspect `get_operation` "
        "before declaring completion (`queued`/`running`/`held` are not live).\n"
    ).encode("utf-8")

    outputs[plugin_dir / "README.md"] = (
        "# Rapadura for Cursor\n\n"
        f"Connects Cursor to `{mcp_url}` over Streamable HTTP with OAuth 2.1 + Dynamic Client Registration "
        "and bundles `rapadura-sites`, static-site deploy/redirects/rollback workflow skills, and safety rules.\n\n"
        "## Local testing\n\n"
        "```bash\n"
        "mkdir -p ~/.cursor/plugins/local\n"
        "cp -R platforms/cursor/rapadura ~/.cursor/plugins/local/rapadura\n"
        "```\n\n"
        "Alternatively, install the MCP server directly via [one-click links](../deeplinks.md).\n"
    ).encode("utf-8")

    mcp_links = catalog.cursor_deeplinks("rapadura", mcp_url)
    pages_links = catalog.cursor_deeplinks("rapadura-pages", pages_url)
    outputs[root / "platforms" / "cursor" / "deeplinks.md"] = (
        "# Cursor One-Click MCP Install Links\n\n"
        "Generated from `catalog/services.json`. Both endpoints authenticate via OAuth 2.1 PKCE + Dynamic Client Registration.\n\n"
        "## `rapadura` (`/mcp` — full static hotsites, domains & versions)\n\n"
        f"- **Endpoint:** `{mcp_url}`\n"
        f"- **Desktop deeplink:** `{mcp_links['cursor']}`\n"
        f"- **Web wrapper:** `{mcp_links['https']}`\n\n"
        "## `rapadura-pages` (`/mcp/pages` — chat-scoped page tools)\n\n"
        f"- **Endpoint:** `{pages_url}`\n"
        f"- **Desktop deeplink:** `{pages_links['cursor']}`\n"
        f"- **Web wrapper:** `{pages_links['https']}`\n"
    ).encode("utf-8")

    return outputs
