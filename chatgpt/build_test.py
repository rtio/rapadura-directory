import json
import binascii
import os
import struct
import subprocess
import sys
import tempfile
import unittest
import zipfile
import zlib
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
BUILDER = ROOT / "chatgpt/build.py"


def synthetic_png():
    def chunk(kind, contents):
        checksum = binascii.crc32(kind + contents) & 0xFFFFFFFF
        return struct.pack(">I", len(contents)) + kind + contents + struct.pack(">I", checksum)

    header = struct.pack(">IIBBBBB", 48, 48, 8, 6, 0, 0, 0)
    rows = b"".join(b"\x00" + bytes(48 * 4) for _ in range(48))
    return (
        b"\x89PNG\r\n\x1a\n"
        + chunk(b"IHDR", header)
        + chunk(b"IDAT", zlib.compress(rows))
        + chunk(b"IEND", b"")
    )


class ChatGPTPackageBuilderTests(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.work = Path(self.temp_dir.name)
        self.config_path = self.work / "listing.json"
        self.output_path = self.work / "package.zip"
        self.config = {
            "displayName": "Rapadura",
            "shortDescription": "Synthetic Rapadura demo",
            "longDescription": "Synthetic listing example for tests only.",
            "developerName": "Rapadura Publisher",
            "category": "Developer Tools",
            "logoFile": str(self.work / "logo.png"),
            "websiteURL": "https://www.example.test/",
            "supportURL": "https://www.example.test/support",
            "privacyPolicyURL": "https://www.example.test/privacy",
            "termsOfServiceURL": "https://www.example.test/terms",
            "gatewayURL": "https://gateway.example.test",
        }
        (self.work / "logo.png").write_bytes(synthetic_png())

    def tearDown(self):
        self.temp_dir.cleanup()

    def run_builder(self, config=None, output=None, synthetic=False):
        if config is not None:
            self.config_path.write_text(json.dumps(config), encoding="utf-8")
        command = [
            sys.executable,
            str(BUILDER),
            "--config",
            str(self.config_path),
            "--output",
            str(output or self.output_path),
        ]
        if synthetic:
            command.append("--allow-synthetic")
        return subprocess.run(
            command,
            cwd=self.work,
            capture_output=True,
            text=True,
            check=False,
            env={**os.environ, "PYTHONPATH": ""},
        )

    def test_builds_only_expected_files_from_synthetic_public_config(self):
        result = self.run_builder(self.config, synthetic=True)
        self.assertEqual(result.returncode, 0, result.stderr)
        with zipfile.ZipFile(self.output_path) as archive:
            self.assertEqual(
                sorted(archive.namelist()),
                ["assets/icon.png", "assets/logo.png", "mcp.json", "plugin.json"],
            )
            plugin = json.loads(archive.read("plugin.json"))
            mcp = json.loads(archive.read("mcp.json"))
        template_version = json.loads((ROOT / "chatgpt/plugin.template.json").read_text(encoding="utf-8"))["version"]
        self.assertEqual(plugin["name"], "rapadura")
        self.assertEqual(plugin["version"], template_version)
        self.assertEqual(plugin["author"]["name"], self.config["developerName"])
        review = plugin["extensions"]["com.openai"]["review"]["test_cases"]
        self.assertEqual(len(review["positive"]), 5)
        self.assertEqual(len(review["negative"]), 3)
        server = mcp["mcpServers"]["rapadura"]
        self.assertEqual(server["type"], "streamable-http")
        self.assertEqual(server["url"], "https://gateway.example.test/mcp/pages")
        auth = server["extensions"]["com.openai"]["auth"]
        self.assertEqual(auth["resource"], "https://gateway.example.test/mcp/pages")
        self.assertEqual(auth["baseScopes"], ["pages"])
        self.assertEqual(auth["defaultScopes"], [])
        self.assertEqual(auth["client"], {"mode": "dcr"})
        self.assertEqual(auth["authorizationUrl"], "https://gateway.example.test/oauth/authorize")
        self.assertEqual(auth["tokenUrl"], "https://gateway.example.test/oauth/token")
        self.assertEqual(auth["registrationUrl"], "https://gateway.example.test/oauth/register")

    def test_rejects_missing_required_fields(self):
        config = dict(self.config)
        del config["privacyPolicyURL"]
        result = self.run_builder(config, synthetic=True)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("privacyPolicyURL", result.stderr)

    def test_rejects_metadata_over_submission_limit(self):
        config = dict(self.config, shortDescription="x" * 31)
        result = self.run_builder(config, synthetic=True)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("shortDescription", result.stderr)

    def test_rejects_malformed_or_too_small_logo(self):
        (self.work / "logo.png").write_bytes(b"not a PNG")
        result = self.run_builder(self.config, synthetic=True)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("PNG", result.stderr)

    def test_rejects_non_https_urls(self):
        config = dict(self.config, websiteURL="http://www.example.test/")
        result = self.run_builder(config, synthetic=True)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("HTTPS", result.stderr)

    def test_rejects_malformed_and_loopback_urls(self):
        for url in ("https://bad host/path", "https://localhost/path", "https://127.0.0.1/path"):
            with self.subTest(url=url):
                config = dict(self.config, websiteURL=url)
                result = self.run_builder(config, synthetic=True)
                self.assertNotEqual(result.returncode, 0)

    def test_rejects_credentials_in_urls(self):
        for url in (
            "https://user:pass@example.test/help",
            "https://rapadura.test/help?access_token=not-a-real-token",
        ):
            with self.subTest(url=url):
                config = dict(self.config, supportURL=url)
                result = self.run_builder(config, synthetic=True)
                self.assertNotEqual(result.returncode, 0)
                self.assertTrue(any(word in result.stderr.lower() for word in ("credentials", "credential")))

    def test_rejects_secret_bearing_keys(self):
        config = dict(self.config, api_key="must not be included")
        result = self.run_builder(config, synthetic=True)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("forbidden", result.stderr.lower())

    def test_rejects_unresolved_placeholder_values(self):
        config = dict(self.config, supportURL="https://<SUPPORT_URL>")
        result = self.run_builder(config)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("placeholder", result.stderr.lower())

    def test_rejects_extra_files_in_config_directory(self):
        config = dict(self.config, files=["unexpected.txt"])
        result = self.run_builder(config, synthetic=True)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("extra", result.stderr.lower())

    def test_output_is_byte_for_byte_deterministic(self):
        first = self.work / "first.zip"
        second = self.work / "second.zip"
        self.assertEqual(self.run_builder(self.config, first, synthetic=True).returncode, 0)
        self.assertEqual(self.run_builder(output=second, synthetic=True).returncode, 0)
        self.assertEqual(first.read_bytes(), second.read_bytes())

    def test_builder_accepts_repo_listing_icon(self):
        icon_path = ROOT / "assets/rapadura-icon-1024.png"
        config = dict(self.config, logoFile=str(icon_path))
        result = self.run_builder(config, synthetic=True)
        self.assertEqual(result.returncode, 0, result.stderr)
        expected = icon_path.read_bytes()
        with zipfile.ZipFile(self.output_path) as archive:
            self.assertEqual(archive.read("assets/icon.png"), expected)
            self.assertEqual(archive.read("assets/logo.png"), expected)

    def test_strict_mode_allows_second_person_prose_and_rejects_your_placeholders(self):
        strict_config = {
            "displayName": "Rapadura",
            "shortDescription": "Publish static Rapadura pages",
            "longDescription": "Publish and find your public static pages on Rapadura Network. List your pages and storage.",
            "developerName": "Rapadura Network",
            "category": "Developer Tools",
            "logoFile": self.config["logoFile"],
            "websiteURL": "https://rapadura.net",
            "supportURL": "https://agents.rapadura.net/docs/en/chatgpt.html",
            "privacyPolicyURL": "https://rapadura.net/privacy",
            "termsOfServiceURL": "https://rapadura.net/terms",
            "gatewayURL": "https://agents.rapadura.net",
        }
        result = self.run_builder(strict_config, synthetic=False)
        self.assertEqual(result.returncode, 0, result.stderr)

        for field, bad_value in (
            ("developerName", "YOUR_COMPANY"),
            ("supportURL", "https://your-domain.org/help"),
        ):
            with self.subTest(field=field, value=bad_value):
                bad_config = dict(strict_config, **{field: bad_value})
                rejected = self.run_builder(bad_config, synthetic=False)
                self.assertNotEqual(rejected.returncode, 0)
                self.assertIn("placeholder", rejected.stderr.lower())


if __name__ == "__main__":
    unittest.main()
