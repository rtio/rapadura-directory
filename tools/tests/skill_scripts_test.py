"""Unit tests for the three Rapadura workflow skill scripts."""

from __future__ import annotations

from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import importlib.util
import json
from pathlib import Path
import sys
import tempfile
import threading
import unittest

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
                path = inner_self.path.split("?", 1)[0]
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

            buf = io.StringIO()
            with redirect_stdout(buf):
                rc = verify_live.main(["--url", live_srv.base_url, "--compare", cand_srv.base_url, "--json"])
            self.assertEqual(rc, 0)
            payload = json.loads(buf.getvalue())
            self.assertEqual(payload["comparison"]["verdict"], "candidate_healthier")
            self.assertEqual(payload["comparison"]["broken_on_live_ok_on_candidate"], ["/app.css", "/bad.js"])


if __name__ == "__main__":
    unittest.main()
