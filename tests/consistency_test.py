"""The packages agree with each other and match the single-source catalog."""

import json
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def load(relative):
    return json.loads((ROOT / relative).read_text(encoding="utf-8"))


class ConsistencyTests(unittest.TestCase):
    def setUp(self):
        self.brand = load("catalog/brand.json")
        self.services = {s["id"]: s for s in load("catalog/services.json")}
        self.listing = load("chatgpt/listing.json")
        self.chatgpt_plugin = load("chatgpt/plugin.template.json")
        self.chatgpt_mcp = load("chatgpt/mcp.template.json")
        self.claude_plugin = load("claude/plugin/.claude-plugin/plugin.json")
        self.claude_mcp = load("claude/plugin/.mcp.json")
        self.marketplace = load(".claude-plugin/marketplace.json")

    def test_claude_plugin_connects_to_the_listed_gateway(self):
        servers = self.claude_mcp["mcpServers"]
        self.assertEqual(list(servers), ["rapadura"])
        self.assertEqual(servers["rapadura"]["type"], "http")
        self.assertEqual(servers["rapadura"]["url"], self.listing["gatewayURL"].rstrip("/") + "/mcp/pages")

    def test_claude_plugin_sends_no_headers_or_credentials(self):
        self.assertEqual(set(self.claude_mcp["mcpServers"]["rapadura"]), {"type", "url"})

    def test_both_packages_and_catalog_carry_one_version(self):
        self.assertEqual(self.claude_plugin["version"], self.chatgpt_plugin["version"])
        self.assertEqual(self.brand["version"], self.claude_plugin["version"])

    def test_both_packages_and_catalog_carry_one_privacy_policy(self):
        self.assertEqual(self.claude_plugin["privacyPolicyUrl"], self.listing["privacyPolicyURL"])
        self.assertEqual(self.brand["privacyPolicyURL"], self.listing["privacyPolicyURL"])
        self.assertEqual(self.brand["gatewayURL"], self.listing["gatewayURL"])

    def test_chatgpt_package_asks_for_the_pages_scope_alone(self):
        auth = self.chatgpt_mcp["mcpServers"]["rapadura"]["extensions"]["com.openai"]["auth"]
        self.assertEqual(auth["resource"], "__MCP_URL__")
        self.assertEqual(auth["baseScopes"], ["pages"])
        self.assertEqual(auth["defaultScopes"], [])

    def test_claude_icon_is_the_shared_icon(self):
        icon = ROOT / "claude/plugin" / self.claude_plugin["icon"]
        self.assertFalse(icon.is_symlink())
        self.assertEqual(icon.read_bytes(), (ROOT / "assets/rapadura-icon-1024.png").read_bytes())

    def test_marketplace_lists_claude_plugins_cleanly(self):
        entries = self.marketplace["plugins"]
        self.assertEqual([entry["name"] for entry in entries], ["rapadura", "rapadura-sites"])
        for entry in entries:
            source = entry["source"]
            self.assertTrue(source.startswith("./"))
            plugin_json = ROOT / source / ".claude-plugin/plugin.json"
            self.assertTrue(plugin_json.is_file(), plugin_json)
            manifest = json.loads(plugin_json.read_text(encoding="utf-8"))
            self.assertEqual(manifest["name"], entry["name"])
            self.assertEqual(manifest["version"], self.brand["version"])

    def test_platform_manifests_match_catalog_urls_and_versions(self):
        mcp_url = self.brand["gatewayURL"].rstrip("/") + self.services["mcp"]["endpointPath"]
        pages_url = self.brand["gatewayURL"].rstrip("/") + self.services["pages"]["endpointPath"]
        ver = self.brand["version"]

        self.assertEqual(
            load("platforms/cursor/rapadura/.cursor-plugin/plugin.json")["version"],
            ver,
        )
        self.assertEqual(
            load("platforms/cursor/rapadura/mcp.json")["mcpServers"]["rapadura"]["url"],
            mcp_url,
        )
        self.assertEqual(
            load("platforms/grok/rapadura/.grok-plugin/plugin.json")["version"],
            ver,
        )
        self.assertEqual(
            load("platforms/grok/rapadura/.mcp.json")["mcpServers"]["rapadura"]["url"],
            mcp_url,
        )
        self.assertEqual(
            load("platforms/codex/rapadura/.codex-plugin/plugin.json")["version"],
            ver,
        )
        self.assertEqual(
            load("platforms/codex/rapadura/.mcp.json")["mcpServers"]["rapadura"]["url"],
            mcp_url,
        )
        self.assertEqual(
            load("platforms/gemini/rapadura/gemini-extension.json")["mcpServers"]["rapadura"]["httpUrl"],
            mcp_url,
        )
        self.assertEqual(
            load("platforms/antigravity/rapadura/mcp_config.json")["mcpServers"]["rapadura"]["url"],
            mcp_url,
        )
        self.assertEqual(
            load("platforms/copilot/rapadura/mcp.json")["mcpServers"]["rapadura"]["url"],
            mcp_url,
        )
        self.assertEqual(
            load("platforms/m365-copilot/ai-plugin.json")["runtimes"][0]["spec"]["url"],
            pages_url,
        )
        self.assertEqual(
            load("platforms/muse/muse-code-settings.json")["mcp_servers"]["rapadura"]["url"],
            mcp_url,
        )


if __name__ == "__main__":
    unittest.main()
