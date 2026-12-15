"""Unit tests for tools/: catalog, icons, generator, validator, packager, and extensibility."""

import copy
import json
import shutil
import struct
import sys
import tarfile
import tempfile
import unittest
import zipfile
import zlib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from contract import check_contract  # noqa: E402
from tools import build_icons, build_packages, catalog, generate, validate  # noqa: E402
from tools.adapters import clients, matrix, mcp_registry  # noqa: E402


class ToolsTests(unittest.TestCase):
    def test_inventory_is_independent_of_xai_access(self):
        cat = catalog.Catalog.load(ROOT)
        member = cat.service("mcp")
        sites = set("""whoami show_limits list_zones list_sites show_site create_site publish_site
            list_versions rollback_site delete_site restore_site site_logs request_domain list_domains
            remove_domain list_approvals get_operation list_operations cancel_operation plan_change""".split())
        apps = set("""apply_app_env artisan create_app list_app_cron list_app_env list_apps
            request_app_db request_app_secret run_app_command set_app_cron set_app_env
            show_app_db unset_app_env""".split())
        self.assertCountEqual(member["tools"], sites | apps)
        member["tools"].append("future_tool")
        path = ROOT / "platforms/clients/configs/xai-api-remote-mcp.json"
        entries = json.loads(clients.generate(cat, ROOT)[path])["tools"]
        allowed = {e["server_label"]: e["allowed_tools"] for e in entries}
        self.assertCountEqual(allowed["rapadura"], sites)
        self.assertEqual(allowed["rapadura-pages"], cat.service("pages")["tools"])
        doc = matrix.generate(cat, ROOT)[ROOT / "docs/compatibility-matrix.md"].decode()
        self.assertIn("34 `/mcp` tools", doc)
        self.assertNotIn("33 `/mcp` tools", doc)

    def test_catalog_rejects_duplicate_tools_and_unknown_permissions(self):
        cat = catalog.Catalog.load(ROOT)
        member = cat.service("mcp")
        member["tools"].append("whoami")
        member["xaiAllowedTools"] = ["unknown"]
        errors = []
        validate.validate_catalog_files(cat, ROOT, errors)
        self.assertIn("service mcp: duplicate tool", errors)
        self.assertIn("service mcp: invalid xAI tool allowlist", errors)

    def test_icons_match_disk_and_resamples_cleanly(self):
        self.assertEqual(build_icons.main(["--check"]), 0)

    def test_png_up_repeats_rows_and_wraps_deltas(self):
        def png(raw):
            chunk = build_icons._png_chunk
            header = struct.pack(">IIBBBBB", 1, 3, 8, 2, 0, 0, 0)
            return (build_icons.PNG_SIGNATURE + chunk(b"IHDR", header)
                    + chunk(b"IDAT", zlib.compress(raw)) + chunk(b"IEND", b""))

        raw = bytes([0, 250, 20, 30, 2, 0, 0, 0, 2, 10, 255, 1])
        self.assertEqual(
            build_icons.decode_rgb_png(png(raw)),
            (1, 3, [bytes([250, 20, 30]), bytes([250, 20, 30]), bytes([4, 19, 31])]),
        )
        with self.assertRaisesRegex(ValueError, "unsupported PNG filter"):
            build_icons.decode_rgb_png(png(b"\x05" + raw[1:]))

    def test_fractional_resampling_weights_repeated_rows(self):
        # Each output pixel covers 1.5 by 1.5 source pixels. The blue row
        # contributes two thirds of the bottom row and none of the top.
        red = bytes([90, 0, 0])
        green = bytes([0, 90, 0])
        blue = bytes([0, 0, 90])
        rows = [red + green + green] * 2 + [blue * 3]
        output = build_icons.downsample_rgb(3, 3, rows, 2)
        self.assertEqual(
            build_icons.decode_rgb_png(output),
            (2, 2, [bytes([60, 30, 0, 0, 90, 0]), bytes([20, 10, 60, 0, 30, 60])]),
        )

    def test_generate_check_matches_disk(self):
        self.assertEqual(generate.main(["--check"]), 0)

    def test_packages_have_exact_expected_members(self):
        cat = catalog.Catalog.load(ROOT)
        ver = f"v{cat.brand['version']}"
        with tempfile.TemporaryDirectory() as tmp:
            built = {p.name: p for p in build_packages.build_all(Path(tmp), cat, ROOT)}
            with zipfile.ZipFile(built[f"rapadura-m365-copilot-{ver}.zip"]) as zf:
                self.assertEqual(
                    sorted(zf.namelist()),
                    ["ai-plugin.json", "color.png", "declarativeAgent.json", "manifest.json", "outline.png"],
                )
            with zipfile.ZipFile(built[f"rapadura-antigravity-{ver}.zip"]) as zf:
                self.assertIn("plugin.json", zf.namelist())
                self.assertIn("mcp_config.json", zf.namelist())
                self.assertIn("rules/AGENTS.md", zf.namelist())
            with zipfile.ZipFile(built[f"rapadura-cursor-{ver}.zip"]) as zf:
                self.assertIn(".cursor-plugin/plugin.json", zf.namelist())
                self.assertIn("rules/rapadura.mdc", zf.namelist())
            with zipfile.ZipFile(built[f"rapadura-copilot-{ver}.zip"]) as zf:
                self.assertEqual(sorted(zf.namelist())[:3], ["README.md", "mcp.json", "plugin.json"])
            with tarfile.open(built[f"rapadura-gemini-{ver}.tar.gz"], "r:gz") as tf:
                self.assertIn("rapadura/gemini-extension.json", tf.getnames())
                self.assertIn("rapadura/GEMINI.md", tf.getnames())

    def test_adding_new_platform_updates_matrix_and_validates(self):
        base = catalog.Catalog.load(ROOT)
        platforms = copy.deepcopy(base.platforms)
        platforms.append(
            {
                "id": "synthetic-agent",
                "name": "Synthetic Agent",
                "vendor": "Example",
                "category": "IDE & Coding Agents",
                "integrationType": "Remote Streamable HTTP MCP",
                "status": "Prepared / ready to use",
                "services": ["mcp"],
                "capabilitiesSummary": "20 `/mcp` tools",
                "authAndOnboarding": "OAuth 2.1 DCR",
                "installLinkOrCommand": "`https://agents.rapadura.net/mcp`",
                "submissionLink": "`N/A`",
                "artifacts": ["README.md"],
                "limitationsAndBlockers": "None",
            }
        )
        extended = catalog.Catalog(brand=base.brand, services=base.services, platforms=platforms)
        errors: list[str] = []
        validate.validate_catalog_files(extended, ROOT, errors)
        self.assertEqual(errors, [])
        matrix_bytes = matrix.generate(extended, ROOT)[ROOT / "docs" / "compatibility-matrix.md"]
        self.assertIn("**Synthetic Agent**", matrix_bytes.decode("utf-8"))

    def test_validator_rejects_broken_manifests_skills_and_secrets(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp_root = Path(tmp)
            for rel in ("catalog", "skills", ".agents", ".claude-plugin", ".cursor-plugin", ".grok-plugin", ".github", "platforms", "assets", "claude", "chatgpt", "docs"):
                src = ROOT / rel
                if src.is_dir():
                    shutil.copytree(src, tmp_root / rel)
            shutil.copy2(ROOT / "README.md", tmp_root / "README.md")
            shutil.copy2(ROOT / "gemini-extension.json", tmp_root / "gemini-extension.json")
            cat = catalog.Catalog.load(tmp_root)

            # 1. MCP Registry >100-char description
            srv_path = tmp_root / "platforms" / "mcp-registry" / "server.mcp.json"
            srv = srv_path.read_text(encoding="utf-8")
            srv_obj = json.loads(srv)
            srv_obj["description"] = "x" * 101
            srv_path.write_text(json.dumps(srv_obj), encoding="utf-8")

            # 2. Missing M365 namespace
            ai_path = tmp_root / "platforms" / "m365-copilot" / "ai-plugin.json"
            ai_obj = json.loads(ai_path.read_text(encoding="utf-8"))
            del ai_obj["namespace"]
            ai_path.write_text(json.dumps(ai_obj), encoding="utf-8")

            # 3. Invalid OpenCode deprecated field
            oc_path = tmp_root / "platforms" / "clients" / "configs" / "opencode.json"
            oc_path.write_text('{"mcp": {"rapadura": {"type": "remote", "url": "https://agents.rapadura.net/mcp", "enabled": true}}}', encoding="utf-8")

            # 4. Orphan synced skill file
            (tmp_root / ".agents" / "skills" / "rapadura-pages" / "orphan.txt").write_text("bad", encoding="utf-8")

            # 5. Bundling `rapadura-pages` in a /mcp-only plugin without /mcp/pages
            #    (even if an unselected sibling `mcp.json` mentions /mcp/pages)
            shutil.copytree(
                tmp_root / "skills" / "rapadura-pages",
                tmp_root / "platforms" / "copilot" / "rapadura" / "skills" / "rapadura-pages",
            )
            shutil.copytree(
                tmp_root / "skills" / "rapadura-pages",
                tmp_root / "platforms" / "codex" / "rapadura" / "skills" / "rapadura-pages",
            )
            (tmp_root / "platforms" / "codex" / "rapadura" / "mcp.json").write_text(
                '{"mcpServers": {"rapadura-pages": {"type": "http", "url": "https://agents.rapadura.net/mcp/pages"}}}',
                encoding="utf-8",
            )

            # 6. Secret pattern leak in docs/
            (tmp_root / "docs" / "leak-test.md").write_text("do not leak rpd_live_synthetic_example_token", encoding="utf-8")

            errors: list[str] = []
            validate.validate_schemas(cat, tmp_root, errors)
            validate.validate_skills(cat, tmp_root, errors)
            validate.validate_hygiene(tmp_root, errors)
            joined = "\n".join(errors)
            self.assertIn("exceeds 100-char MCP Registry limit", joined)
            self.assertIn("missing required namespace", joined)
            self.assertIn("opencode.json missing mcp.servers", joined)
            self.assertIn("bundles rapadura-pages skill without configuring", joined)
            self.assertIn("platforms/codex/rapadura/skills/rapadura-pages: bundles rapadura-pages skill without configuring https://agents.rapadura.net/mcp/pages in .mcp.json", joined)
            self.assertIn("orphan synced skill files", joined)
            self.assertIn("secret pattern 'rpd_live_'", joined)

    def test_validator_passes(self):
        self.assertEqual(validate.main([]), 0)

    def test_packages_are_byte_for_byte_deterministic(self):
        cat = catalog.Catalog.load(ROOT)
        with tempfile.TemporaryDirectory() as d1, tempfile.TemporaryDirectory() as d2:
            paths1 = build_packages.build_all(Path(d1), cat, ROOT)
            paths2 = build_packages.build_all(Path(d2), cat, ROOT)
            self.assertEqual([p.name for p in paths1], [p.name for p in paths2])
            for p1, p2 in zip(paths1, paths2):
                self.assertGreater(p1.stat().st_size, 0, p1.name)
                self.assertEqual(p1.read_bytes(), p2.read_bytes(), f"{p1.name} is not deterministic")

    def test_deeplink_helpers_encode_exact_urls(self):
        mcp_url = "https://agents.rapadura.net/mcp"
        c_links = catalog.Catalog.cursor_deeplinks("rapadura", mcp_url)
        v_links = catalog.Catalog.vscode_deeplinks("rapadura", mcp_url)
        self.assertTrue(c_links["cursor"].startswith("cursor://anysphere.cursor-deeplink/mcp/install?name=rapadura"))
        self.assertTrue(v_links["vscode"].startswith("vscode:mcp/install?"))

    def test_adding_third_service_propagates_without_adapter_code_changes(self):
        base = catalog.Catalog.load(ROOT)
        services = copy.deepcopy(base.services)
        services.append(
            {
                "id": "docs",
                "name": "Rapadura Docs",
                "registryName": "net.rapadura/docs",
                "title": "Rapadura Docs",
                "description": "Search Rapadura member docs.",
                "endpointPath": "/mcp/docs",
                "resourceMetadataPath": "/.well-known/oauth-protected-resource/mcp/docs",
                "oauthScope": "docs:read",
                "oauthScopesSupported": ["docs:read"],
                "audience": "all",
                "transport": "streamable-http",
                "authModes": ["oauth_dcr"],
                "mcpApps": False,
                "documentationURL": "https://agents.rapadura.net/docs",
                "tools": ["search_docs"],
                "xaiAllowedTools": ["search_docs"],
                "uiViews": [],
                "skill": "rapadura-sites",
            }
        )
        extended = catalog.Catalog(brand=base.brand, services=services, platforms=base.platforms)
        with tempfile.TemporaryDirectory() as tmp:
            tmp_root = Path(tmp)
            reg_out = mcp_registry.generate(extended, tmp_root)
            cli_out = clients.generate(extended, tmp_root)
            self.assertIn(tmp_root / "platforms/mcp-registry/server.docs.json", reg_out)
            opencode_json = cli_out[tmp_root / "platforms/clients/configs/opencode.json"].decode("utf-8")
            self.assertIn("https://agents.rapadura.net/mcp/docs", opencode_json)
            xai_json = cli_out[tmp_root / "platforms/clients/configs/xai-api-remote-mcp.json"].decode("utf-8")
            self.assertIn("https://agents.rapadura.net/mcp/docs", xai_json)

        # Contract checker checks synthetic 3rd service too
        gw = extended.gateway_url
        routes = {
            ("GET", gw + "/.well-known/oauth-authorization-server"): (
                200,
                {},
                b'{"issuer":"https://agents.rapadura.net","authorization_endpoint":"https://agents.rapadura.net/oauth/authorize","token_endpoint":"https://agents.rapadura.net/oauth/token","registration_endpoint":"https://agents.rapadura.net/oauth/register","code_challenge_methods_supported":["S256"],"scopes_supported":["pages","mcp","mcp:read","mcp:publish","mcp:write","mcp:admin","docs:read"],"authorization_response_iss_parameter_supported":true}',
            )
        }
        for svc in services:
            routes[("GET", gw + svc["resourceMetadataPath"])] = (
                200,
                {},
                (
                    '{"resource":"'
                    + gw
                    + svc["endpointPath"]
                    + '","authorization_servers":["https://agents.rapadura.net"],"scopes_supported":["'
                    + svc["oauthScope"]
                    + '"]}'
                ).encode(),
            )
            routes[("POST", gw + svc["endpointPath"])] = (
                401,
                {"www-authenticate": f'Bearer resource_metadata="{gw}{svc["resourceMetadataPath"]}"'},
                b"{}",
            )

        def fetch(method, url, body=None):
            return routes[(method, url)]

        self.assertEqual(check_contract.check_services(gw, services, fetch), [])


if __name__ == "__main__":
    unittest.main()
