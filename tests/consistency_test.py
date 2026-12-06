"""The packages agree with each other.

The ChatGPT package, the Claude plugin, the marketplace and the contract
check each name the gateway, the version and the listing facts in their own
files. A release ships all of them at once, so a fact that differs between
them is a listing that points somewhere else or a version nobody released.
"""

import json
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def load(relative):
    return json.loads((ROOT / relative).read_text(encoding="utf-8"))


class ConsistencyTests(unittest.TestCase):
    def setUp(self):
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

    def test_both_packages_carry_one_version(self):
        self.assertEqual(self.claude_plugin["version"], self.chatgpt_plugin["version"])

    def test_both_packages_carry_one_privacy_policy(self):
        self.assertEqual(self.claude_plugin["privacyPolicyUrl"], self.listing["privacyPolicyURL"])

    def test_chatgpt_package_asks_for_the_pages_scope_alone(self):
        auth = self.chatgpt_mcp["mcpServers"]["rapadura"]["extensions"]["com.openai"]["auth"]
        self.assertEqual(auth["baseScopes"], ["pages"])

    def test_claude_icon_is_the_shared_icon(self):
        icon = ROOT / "claude/plugin" / self.claude_plugin["icon"]
        self.assertFalse(icon.is_symlink())
        self.assertEqual(icon.read_bytes(), (ROOT / "assets/rapadura-icon-1024.png").read_bytes())

    def test_marketplace_lists_the_plugin_by_its_own_name(self):
        entries = self.marketplace["plugins"]
        self.assertEqual([entry["name"] for entry in entries], [self.claude_plugin["name"]])
        source = entries[0]["source"]
        self.assertTrue(source.startswith("./"))
        self.assertTrue((ROOT / source / ".claude-plugin/plugin.json").is_file())


if __name__ == "__main__":
    unittest.main()
