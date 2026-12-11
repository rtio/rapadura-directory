"""Adapter generating Gemini CLI extension package (gemini-extension.json + GEMINI.md + skills)."""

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

    ext_dir = root / "platforms" / "gemini" / "rapadura"
    outputs: dict[Path, bytes] = {}

    mcp_server_entry = {
        "httpUrl": mcp_url,
        "authProviderType": "oauth",
        "oauth": {
            "scopes": [mcp_svc["oauthScope"]],
        },
        "timeout": 30000,
    }
    pages_server_entry = {
        "httpUrl": pages_url,
        "authProviderType": "oauth",
        "oauth": {
            "scopes": [pages_svc["oauthScope"]],
        },
        "timeout": 30000,
    }
    manifest_base = {
        "name": brand["name"],
        "version": brand["version"],
        "description": mcp_svc["description"],
    }

    outputs[ext_dir / "gemini-extension.json"] = dump_json(
        {
            **manifest_base,
            "contextFileName": "GEMINI.md",
            "mcpServers": {
                "rapadura": mcp_server_entry,
            },
        }
    )

    outputs[root / "gemini-extension.json"] = dump_json(
        {
            **manifest_base,
            "contextFileName": "platforms/gemini/rapadura/GEMINI.md",
            "mcpServers": {
                "rapadura": mcp_server_entry,
                "rapadura-pages": pages_server_entry,
            },
        }
    )

    outputs[ext_dir / "GEMINI.md"] = (
        "# Rapadura Network Extension Context\n\n"
        f"You are connected to Rapadura's hosted MCP server at `{mcp_url}` (OAuth scope `{mcp_svc['oauthScope']}`).\n\n"
        "## Rules\n\n"
        "- Run `whoami` and `show_limits` before site operations if membership or quota is uncertain.\n"
        "- Static hotsites serve static assets only (`HTML`, `CSS`, `JS`, images, fonts, PDFs, JSON, `_redirects`). "
        "Never include `.env`, keys, `wp-config.php`, or server scripts.\n"
        "- Ask for explicit user confirmation before `create_site`, `publish_site`, `rollback_site`, `delete_site`, "
        "`request_domain`, or `remove_domain`.\n"
        "- Use `plan_change` for dry runs, supply a unique `request_key` per new write, and follow operations via "
        "`get_operation` (`queued` / `running` / `held` are not live).\n"
    ).encode("utf-8")

    for skill_name in [mcp_svc["skill"], *mcp_svc.get("workflowSkills", [])]:
        copy_skill_into(outputs, catalog, root, ext_dir / "skills" / skill_name, skill_name)

    outputs[ext_dir / "README.md"] = (
        "# Rapadura Extension for Gemini CLI\n\n"
        f"Connects Gemini CLI to `{mcp_url}` using Streamable HTTP (`httpUrl`) with OAuth 2.1 discovery.\n\n"
        "## Authenticate\n\n"
        "After installing the extension, run `/mcp auth rapadura` inside Gemini CLI to complete GitHub sign-in and consent.\n"
    ).encode("utf-8")

    return outputs
