"""Unit tests for the three Rapadura workflow skill scripts."""

from __future__ import annotations

from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import importlib.util
import json
from pathlib import Path
import sys
import tempfile
import threading
import time
import unittest
from unittest import mock

ROOT = Path(__file__).resolve().parents[2]


def _load_module(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, path)
    assert spec is not None and spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    prev = sys.dont_write_bytecode
    sys.dont_write_bytecode = True
    try:
        spec.loader.exec_module(mod)
    finally:
        sys.dont_write_bytecode = prev
    return mod


preflight = _load_module(
    "preflight_static_site",
    ROOT / "skills" / "rapadura-deploy-site" / "scripts" / "preflight_static_site.py",
)
redirects_dns = _load_module(
    "check_redirects_and_dns",
    ROOT / "skills" / "rapadura-redirects-and-domains" / "scripts" / "check_redirects_and_dns.py",
)
verify_live = _load_module(
    "verify_live_site",
    ROOT / "skills" / "rapadura-debug-and-rollback" / "scripts" / "verify_live_site.py",
)


class _StubServer:
    def __init__(self, routes: dict[str, tuple[int, dict[str, str], bytes]]) -> None:
        self.routes = routes

        class Handler(BaseHTTPRequestHandler):
            def do_HEAD(inner_self) -> None:
                inner_self._serve(send_body=False)

            def do_GET(inner_self) -> None:
                inner_self._serve(send_body=True)

            def _serve(inner_self, *, send_body: bool) -> None:
                path = inner_self.path if inner_self.path in self.routes else inner_self.path.split("?", 1)[0]
                if path in self.routes:
                    status, hdrs, body = self.routes[path]
                else:
                    status, hdrs, body = 404, {"Content-Type": "text/html"}, b"<h1>404</h1>"
                inner_self.send_response(status)
                for k, v in hdrs.items():
                    inner_self.send_header(k, v)
                inner_self.send_header("Content-Length", str(len(body)))
                inner_self.end_headers()
                if send_body:
                    inner_self.wfile.write(body)

            def log_message(inner_self, fmt: str, *args) -> None:
                return

        self.httpd = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.thread = threading.Thread(target=self.httpd.serve_forever, daemon=True)

    @property
    def base_url(self) -> str:
        host, port = self.httpd.server_address
        return f"http://{host}:{port}"

    def __enter__(self) -> "_StubServer":
        self.thread.start()
        return self

    def __exit__(self, *args) -> None:
        self.httpd.shutdown()
        self.httpd.server_close()


class PreflightScriptTests(unittest.TestCase):
    def test_clean_site_and_generator_detection_pass(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            proj = Path(tmp)
            (proj / "vite.config.ts").write_text("export default {};\n", encoding="utf-8")
            dist = proj / "dist"
            dist.mkdir()
            (dist / "index.html").write_text(
                '<!doctype html><link rel="stylesheet" href="/style.a1b2c3.css">'
                '<a href="/about">About</a><script src="app.9f8e7d.js"></script>',
                encoding="utf-8",
            )
            (dist / "about.html").write_text("<h1>About</h1>", encoding="utf-8")
            (dist / "404.html").write_text("<h1>Not found</h1>", encoding="utf-8")
            (dist / "style.a1b2c3.css").write_text("body { color: #111; }", encoding="utf-8")
            (dist / "app.9f8e7d.js").write_text("console.log('ok');", encoding="utf-8")

            fw, target = preflight.detect_site_directory(proj)
            self.assertEqual(fw, "Vite")
            self.assertEqual(target, dist)

            report = preflight.audit_site(target, detected_framework=fw)
            self.assertTrue(report["ok"], report)
            self.assertEqual(report["transport_recommendation"]["mode"], "hosted_inline_ok")
            self.assertEqual(report["errors"], [])

    def test_rejects_php_env_secrets_localhost_traversal_and_case_mismatch(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            site = Path(tmp)
            assets = site / "Assets"
            assets.mkdir()
            (assets / "App.css").write_text("body{}", encoding="utf-8")
            (site / "index.html").write_text(
                '<!doctype html>'
                '<link rel="stylesheet" href="/assets/app.css">'
                '<script src="http://localhost:3000/dev.js"></script>'
                '<a href="/missing-page">Missing</a>'
                '<a href="../escape.txt">Escape</a>',
                encoding="utf-8",
            )
            (site / "wp-config.php").write_text("<?php ?>", encoding="utf-8")
            (site / ".env").write_text("APP_KEY=secret\n", encoding="utf-8")
            fake_secret = "rpd_" + "live_TESTSECRET123456"
            (site / "config.js").write_text(f"const k = '{fake_secret}';\n", encoding="utf-8")

            report = preflight.audit_site(site)
            self.assertFalse(report["ok"])
            codes = {err["code"] for err in report["errors"]}
            self.assertIn("server_code_forbidden", codes)
            self.assertIn("sensitive_env_file", codes)
            self.assertIn("secret_detected", codes)
            self.assertIn("case_mismatch", codes)
            self.assertIn("localhost_reference", codes)
            self.assertIn("broken_local_reference", codes)
            self.assertIn("path_traversal", codes)

    def test_missing_index_and_binary_transport_recommendation(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            site = Path(tmp)
            (site / "logo.png").write_bytes(b"\x89PNG\r\n\x1a\n" + b"0" * 64)
            (site / "about.html").write_text("<p>hi</p>", encoding="utf-8")

            report = preflight.audit_site(site)
            self.assertFalse(report["ok"])
            codes = {err["code"] for err in report["errors"]}
            self.assertIn("missing_root_index", codes)
            self.assertEqual(report["transport_recommendation"]["mode"], "cli_or_stdio")

    def test_spa_fallback_allows_routes_but_flags_missing_assets(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            site = Path(tmp)
            (site / "_redirects").write_text("/* /index.html 200\n", encoding="utf-8")
            (site / "index.html").write_text(
                '<!doctype html><a href="/dashboard/settings">Settings</a><script src="/missing.js"></script>',
                encoding="utf-8",
            )

            report = preflight.audit_site(site)
            self.assertFalse(report["ok"])
            self.assertEqual(len(report["errors"]), 1)
            self.assertEqual(report["errors"][0]["code"], "broken_local_reference")
            self.assertIn("/missing.js", report["errors"][0]["message"])

    def test_scans_oversized_js_bundle_for_secrets_and_validates_long_acyclic_chain_fast(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            site = Path(tmp)
            (site / "index.html").write_text('<!doctype html><script src="/bundle.js"></script>', encoding="utf-8")
            # Exceed previous 2 MiB skip threshold cleanly and verify secret detection.
            fake_secret = "gh" + "p_1234567890abcdefghij123456"
            padding = "x" * (2 * 1024 * 1024 + 5000)
            (site / "bundle.js").write_text(f"const s='{fake_secret}';const p='{padding}';", encoding="utf-8")

            chain = "\n".join(f"/step-{i} /step-{i + 1} 302" for i in range(2000))
            t0 = time.monotonic()
            parsed = preflight.parse_redirects_text(chain)
            elapsed = time.monotonic() - t0
            self.assertEqual(parsed.errors, [])
            self.assertLess(elapsed, 1.0)

            report = preflight.audit_site(site)
            self.assertFalse(report["ok"])
            codes = {err["code"] for err in report["errors"]}
            self.assertIn("secret_detected", codes)


class RedirectsAndLiveTests(unittest.TestCase):
    def test_redirects_validation_and_live_probing(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            site = Path(tmp)
            (site / "index.html").write_text("<h1>SPA</h1>", encoding="utf-8")
            (site / "target.html").write_text("<h1>Target</h1>", encoding="utf-8")
            r_file = site / "_redirects"
            r_file.write_text(
                "# comments ignored\n"
                "/old /target 301\n"
                "/docs https://agents.rapadura.net/docs/ 302\n"
                "/* /index.html 200\n",
                encoding="utf-8",
            )
            val = redirects_dns.validate_redirects_file(r_file, site_dir=site)
            self.assertEqual(val.errors, [])
            self.assertTrue(val.has_spa_fallback)

            routes = {
                "/_redirects": (404, {"Content-Type": "text/html"}, b"404"),
                "/old": (301, {"Location": "/target"}, b""),
                "/docs": (302, {"Location": "https://agents.rapadura.net/docs/"}, b""),
                "/__rapadura_spa_probe__": (200, {"Content-Type": "text/html; charset=utf-8"}, b"<h1>SPA</h1>"),
                "/__rapadura_missing_probe__.js": (404, {"Content-Type": "text/html"}, b"404"),
            }
            with _StubServer(routes) as srv:
                res = redirects_dns.probe_live_redirects(srv.base_url, val)
                self.assertEqual(res["errors"], [])

    def test_rejects_bad_redirects_syntax_duplicates_wildcards_and_cycles(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            bad = Path(tmp) / "_redirects"
            bad.write_text(
                "/blog/* /news/:splat 301\n"
                "/dup /a 301\n"
                "/dup /b 302\n"
                "/a /b 302\n"
                "/b /a 302\n"
                "/custom /home 200\n",
                encoding="utf-8",
            )
            val = redirects_dns.validate_redirects_file(bad)
            codes = {e.code for e in val.errors}
            self.assertIn("wildcard_not_supported", codes)
            self.assertIn("duplicate_redirect_source", codes)
            self.assertIn("redirect_cycle", codes)
            self.assertIn("invalid_redirect_status", codes)

    def test_unreadable_redirects_malformed_target_spa_asset_warning_and_dns_hardening(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            site = Path(tmp)
            (site / "index.html").write_text("<h1>SPA</h1>", encoding="utf-8")
            r_file = site / "_redirects"
            r_file.write_text("/bad //[ 302\n/old /assets/missing.js 302\n/* /index.html 200\n", encoding="utf-8")
            val = redirects_dns.validate_redirects_file(r_file, site_dir=site)
            self.assertIn("invalid_redirect_target", {e.code for e in val.errors})
            self.assertIn("missing_local_redirect_target", {w.code for w in val.warnings})

            with mock.patch.object(Path, "read_text", side_effect=PermissionError("denied")):
                unreadable = redirects_dns.validate_redirects_file(r_file)
                self.assertIn("unreadable_redirects_file", {e.code for e in unreadable.errors})

        fake_addrinfo = [
            (2, 1, 6, "", ("192.0.2.10", 443)),
            (2, 1, 6, "", ("192.0.2.99", 443)),
        ]
        with (
            mock.patch.object(redirects_dns.socket, "getaddrinfo", return_value=fake_addrinfo),
            mock.patch.object(redirects_dns, "_lookup_txt_records", return_value=(["rapadura-verify=abcd"], None)),
            mock.patch.object(redirects_dns, "_single_probe", return_value=(200, {}, b"ok")),
        ):
            dns_report = redirects_dns.check_custom_domain(
                "www.example.com",
                expected_ip="192.0.2.10",
                verify_token="abc",
            )
            err_codes = {e["code"] for e in dns_report["errors"]}
            self.assertIn("extra_dns_ips", err_codes)
            self.assertIn("verify_txt_mismatch", err_codes)

    def test_verify_live_site_single_and_compare_modes(self) -> None:
        broken_live_routes = {
            "/": (
                200,
                {"Content-Type": "text/html; charset=utf-8", "Cache-Control": "no-cache"},
                b"<!doctype html><title>Broken</title><link rel='stylesheet' href='/app.css'><script src='/bad.js'></script>",
            ),
            "/app.css": (200, {"Content-Type": "text/html"}, b"<h1>SPA mistakenly served CSS</h1>"),
            "/bad.js": (404, {"Content-Type": "text/html"}, b"404"),
        }
        healthy_candidate_routes = {
            "/": (
                200,
                {"Content-Type": "text/html; charset=utf-8", "Cache-Control": "no-cache"},
                b"<!doctype html><title>Healthy</title><link rel='stylesheet' href='/app.css'><script src='/bad.js'></script>",
            ),
            "/app.css": (200, {"Content-Type": "text/css"}, b"body{margin:0}"),
            "/bad.js": (200, {"Content-Type": "application/javascript"}, b"console.log(1)"),
        }
        with _StubServer(broken_live_routes) as live_srv, _StubServer(healthy_candidate_routes) as cand_srv:
            import io
            from contextlib import redirect_stdout

            with redirect_stdout(io.StringIO()):
                self.assertEqual(verify_live.main(["--url", live_srv.base_url]), 1)
                self.assertEqual(verify_live.main(["--url", cand_srv.base_url]), 0)
                # Partial asset coverage (max-assets=1 when 2 assets exist) must not pass cleanly.
                self.assertEqual(verify_live.main(["--url", cand_srv.base_url, "--max-assets", "1"]), 1)

            buf = io.StringIO()
            with redirect_stdout(buf):
                rc = verify_live.main(["--url", live_srv.base_url, "--compare", cand_srv.base_url, "--json"])
            self.assertEqual(rc, 0)
            payload = json.loads(buf.getvalue())
            self.assertEqual(payload["comparison"]["verdict"], "candidate_healthier")
            self.assertEqual(payload["comparison"]["broken_on_live_ok_on_candidate"], ["/app.css", "/bad.js"])

            buf_inc = io.StringIO()
            with redirect_stdout(buf_inc):
                rc_inc = verify_live.main(["--url", live_srv.base_url, "--compare", cand_srv.base_url, "--max-assets", "1", "--json"])
            self.assertEqual(rc_inc, 0)
            payload_inc = json.loads(buf_inc.getvalue())
            self.assertEqual(payload_inc["comparison"]["verdict"], "incomplete_coverage")

    def test_verify_live_hardening_cross_origin_base_srcset_extensionless_and_queries(self) -> None:
        live_routes = {
            "/": (
                200,
                {"Content-Type": "text/html; charset=utf-8"},
                b"<!doctype html><base href='/static/'><picture><source srcset='hero.webp 2x'></picture>"
                b"<script src='/bundle'></script><script src='/app.js?v=1'></script><script src='/app.js?v=2'></script>",
            ),
            "/redirect-dead": (302, {"Content-Type": "text/html"}, b""),
            "/static/hero.webp": (200, {"Content-Type": "image/webp"}, b"RIFF"),
            "/bundle": (200, {"Content-Type": "text/html"}, b"<h1>not js</h1>"),
            "/app.js?v=1": (404, {"Content-Type": "text/html"}, b"404"),
            "/app.js?v=2": (200, {"Content-Type": "application/javascript"}, b"console.log(2)"),
        }
        with _StubServer(live_routes) as live_srv:
            # Candidate server redirects cross-origin to live_srv!
            cand_routes = {
                "/": (302, {"Location": live_srv.base_url + "/", "Content-Type": "text/html"}, b""),
            }
            with _StubServer(cand_routes) as cand_srv:
                live_report = verify_live.inspect_site_url(live_srv.base_url, ["/redirect-dead"])
                err_codes = {e["code"] for e in live_report["errors"]}
                self.assertIn("route_http_error", err_codes)
                self.assertIn("asset_check_failed", err_codes)
                checked_paths = {a["path"]: a for a in live_report["assets"]}
                self.assertTrue(checked_paths["/static/hero.webp"]["ok"])
                self.assertFalse(checked_paths["/bundle"]["ok"])
                self.assertFalse(checked_paths["/app.js?v=1"]["ok"])
                self.assertTrue(checked_paths["/app.js?v=2"]["ok"])

                cand_report = verify_live.inspect_site_url(cand_srv.base_url, [], enforce_same_origin=True)
                self.assertFalse(cand_report["ok"])
                self.assertEqual(cand_report["errors"][0]["code"], "cross_origin_redirect")


if __name__ == "__main__":
    unittest.main()
