"""Adapter generating Microsoft 365 Copilot Declarative Agent v1.9 + RemoteMCPServer v2.4 package."""

from __future__ import annotations

from pathlib import Path
from urllib.parse import urlsplit

from tools.catalog import Catalog, dump_json

M365_MANIFEST_SCHEMA = (
    "https://developer.microsoft.com/en-us/json-schemas/teams/v1.19/MicrosoftTeams.schema.json"
)
DECLARATIVE_AGENT_SCHEMA = (
    "https://developer.microsoft.com/json-schemas/copilot/declarative-agent/v1.9/schema.json"
)
AI_PLUGIN_SCHEMA = "https://developer.microsoft.com/json-schemas/copilot/plugin/v2.4/schema.json"


def generate(catalog: Catalog, root: Path) -> dict[Path, bytes]:
    brand = catalog.brand
    pages_svc = catalog.service("pages")
    pages_url = catalog.service_url(pages_svc)
    gateway_host = urlsplit(catalog.gateway_url).hostname
    site_host = urlsplit(brand["websiteURL"]).hostname

    out_dir = root / "platforms" / "m365-copilot"
    outputs: dict[Path, bytes] = {}

    outputs[out_dir / "manifest.json"] = dump_json(
        {
            "$schema": M365_MANIFEST_SCHEMA,
            "manifestVersion": "1.19",
            "version": brand["version"],
            "id": "${{TEAMS_APP_ID}}",
            "developer": {
                "name": brand["developerName"],
                "websiteUrl": brand["websiteURL"],
                "privacyUrl": brand["privacyPolicyURL"],
                "termsOfUseUrl": brand["termsOfServiceURL"],
            },
            "icons": {
                "color": "color.png",
                "outline": "outline.png",
            },
            "name": {
                "short": brand["displayName"],
                "full": pages_svc["name"],
            },
            "description": {
                "short": f"{brand['shortDescription']}.",
                "full": brand["longDescription"],
            },
            "accentColor": "#E8884A",
            "copilotAgents": {
                "declarativeAgents": [
                    {
                        "id": "rapaduraPages",
                        "file": "declarativeAgent.json",
                    }
                ]
            },
            "validDomains": [gateway_host, site_host],
        }
    )

    outputs[out_dir / "declarativeAgent.json"] = dump_json(
        {
            "$schema": DECLARATIVE_AGENT_SCHEMA,
            "version": "v1.9",
            "name": pages_svc["name"],
            "description": pages_svc["description"],
            "instructions": (
                "Help approved Rapadura Network members publish, update, inspect, and monitor their public "
                "static pages via the Rapadura Pages MCP plugin. Always check publishing_options or get_page "
                "before replacing an existing page, confirm before reserve_page or publish_page, explain that "
                "published pages are public and empty reservations consume site slots, and follow operations "
                "until finished using get_publish_status."
            ),
            "actions": [
                {
                    "id": "rapaduraPagesAction",
                    "file": "ai-plugin.json",
                }
            ],
        }
    )

    outputs[out_dir / "ai-plugin.json"] = dump_json(
        {
            "$schema": AI_PLUGIN_SCHEMA,
            "schema_version": "v2.4",
            "namespace": "rapaduraPages",
            "name_for_human": pages_svc["name"],
            "description_for_human": pages_svc["description"],
            "runtimes": [
                {
                    "type": "RemoteMCPServer",
                    "auth": {
                        "type": "OAuthPluginVault",
                        "reference_id": "${{OAUTH_CLIENT_REGISTRATION_ID}}",
                    },
                    "spec": {
                        "url": pages_url,
                    },
                    "run_for_functions": list(pages_svc["tools"]),
                }
            ],
        }
    )

    outputs[out_dir / "color.png"] = catalog.asset_bytes("192", root)
    outputs[out_dir / "outline.png"] = catalog.asset_bytes("outline32", root)
    return outputs
