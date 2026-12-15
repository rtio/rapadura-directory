"""The opt-in Hosting builds must never change the Pages release or widen defaults."""

import json
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from chatgpt import build as pages  # noqa: E402
from preview.hosting import build as hosting  # noqa: E402


class HostingTests(unittest.TestCase):
    def test_isolated_profiles(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            for recovery in (False, True):
                with self.subTest(recovery=recovery):
                    args = {"recovery": True} if recovery else {}
                    first = hosting.build(root / "first", **args)
                    second = hosting.build(root / "second", **args)
                    self.assertEqual([p.read_bytes() for p in first], [p.read_bytes() for p in second])
                    name = "rapadura-recovery" if recovery else "rapadura-history"
                    skills = {
                        "skills/rapadura-history/SKILL.md",
                        "skills/rapadura-traffic/SKILL.md",
                        "skills/rapadura-domains/SKILL.md",
                    }
                    if recovery:
                        skills.add("skills/rapadura-recovery/SKILL.md")
                        skills.add("skills/rapadura-request-domain/SKILL.md")
                    with zipfile.ZipFile(first[0]) as chat, zipfile.ZipFile(first[1]) as claude:
                        self.assertEqual(set(chat.namelist()), skills | {
                            "plugin.json", "mcp.json", "assets/icon.png", "assets/logo.png"})
                        self.assertEqual(set(claude.namelist()), skills | {
                            ".claude-plugin/plugin.json", ".claude-plugin/icon.png", "README.md"})
                        self.assertEqual(json.loads(chat.read("plugin.json"))["name"], name)
                        self.assertEqual(json.loads(claude.read(".claude-plugin/plugin.json"))["name"], name)
                        for path in skills:
                            self.assertEqual(chat.read(path), claude.read(path))
                        traffic = chat.read("skills/rapadura-traffic/SKILL.md")
                        self.assertIn(b"site_traffic", traffic)
                        self.assertNotIn(b"site_logs", traffic)
                        domains = chat.read("skills/rapadura-domains/SKILL.md")
                        self.assertIn(b"list_domains", domains)
                        self.assertNotIn(b"request_domain", domains)
                        self.assertNotIn(b"remove_domain", domains)
                        if recovery:
                            request = chat.read("skills/rapadura-request-domain/SKILL.md")
                            for term in (b"domain.add", b"plan_change", b"confirmation", b"request_domain",
                                         b"list_approvals", b"pending", b"digest"):
                                self.assertIn(term, request)
                            self.assertNotIn(b"remove_domain", request)
                            self.assertIn(b"detachment", chat.read("plugin.json"))
                            self.assertIn(b"detachment", claude.read("README.md"))
                        servers = json.loads(chat.read("mcp.json"))["mcpServers"]
                        self.assertEqual(list(servers), [name])
                        server = servers[name]
                        auth = server["extensions"]["com.openai"]["auth"]
                        self.assertEqual(server["url"], "https://agents.rapadura.net/mcp")
                        self.assertEqual(auth["resource"], server["url"])
                        self.assertEqual(server["type"], "streamable-http")
                        self.assertEqual(auth["type"], "oauth")
                        for key, path in (("authorizationUrl", "authorize"), ("tokenUrl", "token"),
                                          ("registrationUrl", "register")):
                            self.assertEqual(auth[key], f"https://agents.rapadura.net/oauth/{path}")
                        self.assertEqual(auth["client"], {"mode": "dcr"})
                        self.assertEqual(auth["defaultScopes"], [])
                        self.assertEqual(auth["baseScopes"], ["mcp:read", "mcp:publish"] if recovery else ["mcp:read"])
                        self.assertNotIn(b"rollback_site", chat.read("skills/rapadura-history/SKILL.md"))
                        if recovery:
                            workflow = chat.read("skills/rapadura-recovery/SKILL.md").decode()
                            for term in ("plan_change", "digest", "confirmation", "rollback_site", "request_key", "get_operation"):
                                self.assertIn(term, workflow)
            self.assertEqual(len(list((root / "first").glob("*.zip"))), 4)
            pages.build(ROOT / "chatgpt/listing.json", root / "pages.zip")
            with zipfile.ZipFile(root / "pages.zip") as archive:
                servers = json.loads(archive.read("mcp.json"))["mcpServers"]
                self.assertEqual(list(servers), ["rapadura"])
                self.assertEqual(servers["rapadura"]["url"], "https://agents.rapadura.net/mcp/pages")
                self.assertEqual(servers["rapadura"]["extensions"]["com.openai"]["auth"]["baseScopes"], ["pages"])
