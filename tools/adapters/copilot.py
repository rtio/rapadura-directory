"""Adapter generating GitHub Copilot CLI plugin/marketplace, VS Code MCP config, and deeplinks."""

from __future__ import annotations

from pathlib import Path

from tools.adapters import copy_skill_into
from tools.catalog import Catalog, dump_json

AGENT_PLUGIN_SCHEMA = "https://agent-plugins.org/schemas/1.0.0/plugin.schema.json"
AGENT_MCP_SCHEMA = "https://agent-plugins.org/schemas/1.0.0/mcp.schema.json"


def generate(catalog: Catalog, root: Path) -> dict[Path, bytes]:
    brand = catalog.brand
    mcp_svc = catalog.service("mcp")
    pages_svc = catalog.service("pages")
    mcp_url = catalog.service_url(mcp_svc)
    pages_url = catalog.service_url(pages_svc)
    repo_slug = brand["repositoryURL"].removeprefix("https://github.com/").strip("/")
    workflow_skills = list(mcp_svc.get("workflowSkills", []))
    copilot_description = (
        "Pre-publish static site audits, _redirects/SPA & custom domain verification, "
        "and version-diff rollback workflows for Rapadura Network (/mcp)."
    )

    plugin_dir = root / "platforms" / "copilot" / "rapadura"
    outputs: dict[Path, bytes] = {}

    outputs[root / ".github" / "plugin" / "marketplace.json"] = dump_json(
        {
            "name": brand["name"],
            "metadata": {
                "description": "Rapadura Network GitHub Copilot CLI plugins, MCP configs, and Agent Skills.",
                "version": brand["version"],
            },
            "owner": {
                "name": brand["developerName"],
                "email": brand["contactEmail"],
            },
            "plugins": [
                {
                    "name": brand["name"],
                    "description": copilot_description,
                    "version": brand["version"],
                    "author": {
                        "name": brand["developerName"],
                        "url": brand["websiteURL"],
                    },
                    "source": {
                        "source": "github",
                        "repo": repo_slug,
                        "path": "platforms/copilot/rapadura",
                    },
                }
            ],
        }
    )

    # Strict Agent Plugins 1.0 plugin.json (additionalProperties: false)
    outputs[plugin_dir / "plugin.json"] = dump_json(
        {
            "$schema": AGENT_PLUGIN_SCHEMA,
            "name": brand["name"],
            "version": brand["version"],
            "description": copilot_description,
            "author": {
                "name": brand["developerName"],
                "email": brand["contactEmail"],
                "url": brand["websiteURL"],
            },
            "homepage": brand["websiteURL"],
            "repository": brand["repositoryURL"],
            "license": brand["license"],
            "keywords": [*brand["keywords"], "copilot", "vscode", "static-sites", "redirects", "preflight"],
        }
    )

    # Strict Agent Plugins 1.0 mcp.json (additionalProperties: false, no vendor extensions)
    outputs[plugin_dir / "mcp.json"] = dump_json(
        {
            "$schema": AGENT_MCP_SCHEMA,
            "mcpServers": {
                "rapadura": {
                    "type": "streamable-http",
                    "url": mcp_url,
                }
            },
        }
    )

    for skill_name in workflow_skills:
        copy_skill_into(outputs, catalog, root, plugin_dir / "skills" / skill_name, skill_name)

    outputs[plugin_dir / "README.md"] = (
        "# Rapadura for GitHub Copilot CLI & VS Code\n\n"
        f"Portable Agent Plugins 1.0 bundle connecting Copilot CLI to `{mcp_url}` (`mcp` OAuth scope) "
        "paired with three local-workspace workflow skills and zero-dependency Python 3 preflight/verification scripts:\n\n"
        "- `rapadura-deploy-site` (`scripts/preflight_static_site.py`) — generator detection, broken-link & case-mismatch checks, streamed secret blocking across text files, and upload transport guidance.\n"
        "- `rapadura-redirects-and-domains` (`scripts/check_redirects_and_dns.py`) — `_redirects`/SPA validation, live `301`/`302` probing, and custom-domain DNS/TLS checks.\n"
        "- `rapadura-debug-and-rollback` (`scripts/verify_live_site.py`) — live route/asset checks and immutable `--v<n>` comparison before rolling back.\n\n"
        "```bash\n"
        "copilot plugin marketplace add rtio/rapadura-directory\n"
        "copilot plugin install rapadura@rapadura\n"
        "```\n"
    ).encode("utf-8")

    outputs[root / "platforms" / "copilot" / "vscode-mcp.json"] = dump_json(
        {
            "servers": {
                "rapadura": {
                    "type": "http",
                    "url": mcp_url,
                },
                "rapadura-pages": {
                    "type": "http",
                    "url": pages_url,
                },
            }
        }
    )

    outputs[root / "platforms" / "copilot" / "copilot-cli-mcp-config.json"] = dump_json(
        {
            "mcpServers": {
                "rapadura": {
                    "type": "http",
                    "url": mcp_url,
                }
            }
        }
    )

    mcp_links = catalog.vscode_deeplinks("rapadura", mcp_url)
    pages_links = catalog.vscode_deeplinks("rapadura-pages", pages_url)
    outputs[root / "platforms" / "copilot" / "deeplinks.md"] = (
        "# VS Code & GitHub Copilot One-Click MCP Links\n\n"
        "Generated from `catalog/services.json`.\n\n"
        "## `rapadura` (`/mcp` — full static hotsites, domains & versions)\n\n"
        f"- **Endpoint:** `{mcp_url}`\n"
        f"- **VS Code:** `{mcp_links['vscode']}`\n"
        f"- **VS Code Insiders:** `{mcp_links['vscode_insiders']}`\n"
        f"- **Web redirect:** `{mcp_links['https']}`\n\n"
        "## `rapadura-pages` (`/mcp/pages` — chat-scoped page tools)\n\n"
        f"- **Endpoint:** `{pages_url}`\n"
        f"- **VS Code:** `{pages_links['vscode']}`\n"
        f"- **VS Code Insiders:** `{pages_links['vscode_insiders']}`\n"
        f"- **Web redirect:** `{pages_links['https']}`\n"
    ).encode("utf-8")

    return outputs
