"""Unit tests for the three Rapadura workflow skill scripts."""

from __future__ import annotations

import codecs
from contextlib import ExitStack, redirect_stdout
import hashlib
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import importlib.util
import io
import json
import os
from pathlib import Path
import shlex
import socket
import stat
import subprocess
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


def _server_thread(server: ThreadingHTTPServer) -> threading.Thread:
    # The default 500 ms poll delays each fixture's shutdown. This interval
    # controls only how often the idle server checks for a shutdown request.
    return threading.Thread(target=server.serve_forever, kwargs={"poll_interval": 0.005}, daemon=True)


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
        self.thread = _server_thread(self.httpd)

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
            site = Path(tmp) / "missing_idx"
            site.mkdir()
            (site / "logo.png").write_bytes(b"\x89PNG\r\n\x1a\n" + b"0" * 64)
            (site / "about.html").write_text("<p>hi</p>", encoding="utf-8")

            report = preflight.audit_site(site)
            self.assertFalse(report["ok"])
            codes = {err["code"] for err in report["errors"]}
            self.assertIn("missing_root_index", codes)
            self.assertEqual(report["transport_recommendation"]["mode"], "unavailable")

            ok_site = Path(tmp) / "binary_ok"
            ok_site.mkdir()
            (ok_site / "index.html").write_text('<!doctype html><img src="logo.png">', encoding="utf-8")
            (ok_site / "logo.png").write_bytes(b"\x89PNG\r\n\x1a\n" + b"0" * 64)
            ok_report = preflight.audit_site(ok_site)
            self.assertTrue(ok_report["ok"], ok_report)
            self.assertEqual(ok_report["transport_recommendation"]["mode"], "cli_or_stdio")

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

    def test_preflight_chunk_word_boundary_speed_base_href_malformed_url_binary_quoting_and_symlink(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            # 1. Chunk-edge word-boundary test + 512 KiB multiline split speed test.
            site = root / "My Site"
            assets_dir = site / "assets"
            assets_dir.mkdir(parents=True)
            (assets_dir / "app.js").write_text("console.log('app');", encoding="utf-8")
            (assets_dir / "hero.png").write_text("placeholder", encoding="utf-8")
            (site / "index.html").write_text(
                '<!doctype html><base href="/assets/">'
                '<script src="app.js"></script>'
                '<a href="https://[example.com/x">Bad URL</a>',
                encoding="utf-8",
            )
            ext_dir = site / "ext"
            ext_dir.mkdir()
            (ext_dir / "index.html").write_text(
                '<!doctype html><base href="https://cdn.example.com/v1/">'
                '<a href="guide">Guide</a>'
                '<script src="http://localhost:3000/dev.js"></script>',
                encoding="utf-8",
            )
            # Non-UTF-8 .zip asset should force cli_or_stdio even below inline threshold.
            (site / "archive.zip").write_bytes(b"PK\x03\x04\x00\xff\xfe")

            # Construct single-line JS across chunks (2 * SECRET_SCAN_CHUNK_BYTES) where a separator + token prefix ends
            # at the exact chunk 2 read edge followed by '_not_a_secret' in chunk 3 -> must NOT false-positive.
            prefix_token = "gh" + "p_" + ("a" * 20)
            edge_prefix = ("x" * (2 * preflight.SECRET_SCAN_CHUNK_BYTES - len(prefix_token) - 1)) + ";" + prefix_token
            (site / "harmless_edge.js").write_text(edge_prefix + "_not_a_secret" + ("x" * 1024), encoding="utf-8")

            # Multi-line 512 KiB file should split linearly and finish quickly.
            (site / "many_lines.js").write_text("x\n" * 262144, encoding="utf-8")

            t0 = time.monotonic()
            report = preflight.audit_site(site)
            elapsed = time.monotonic() - t0
            self.assertLess(elapsed, 2.0)

            err_codes_by_path = {(e.get("path", ""), e["code"]) for e in report["errors"]}
            self.assertNotIn(("harmless_edge.js", "secret_detected"), err_codes_by_path)
            self.assertNotIn(("index.html", "broken_local_reference"), err_codes_by_path)
            self.assertIn(("index.html", "malformed_url"), err_codes_by_path)
            self.assertNotIn(("ext/index.html", "broken_local_reference"), err_codes_by_path)
            self.assertIn(("ext/index.html", "localhost_reference"), err_codes_by_path)

            # Errored site reports unavailable transport; clean spaced site with .zip quotes path & recommends cli_or_stdio.
            self.assertEqual(report["transport_recommendation"]["mode"], "unavailable")
            clean_spaced = root / "My Clean Site"
            clean_spaced.mkdir()
            (clean_spaced / "index.html").write_text("<h1>OK</h1>", encoding="utf-8")
            (clean_spaced / "archive.zip").write_bytes(b"PK\x03\x04\x00\xff\xfe")
            clean_rep = preflight.audit_site(clean_spaced)
            self.assertTrue(clean_rep["ok"])
            self.assertEqual(clean_rep["transport_recommendation"]["mode"], "cli_or_stdio")
            expected_quoted = shlex.quote(str(clean_spaced))
            self.assertIn(expected_quoted, clean_rep["transport_recommendation"]["command"])
            pref_warns = [w for w in clean_rep["warnings"] if w["code"] == "prefer_cli_or_stdio_transport"]
            self.assertEqual(len(pref_warns), 1)
            self.assertIn(expected_quoted, pref_warns[0]["message"])

            # Verify a real token ending at chunk 2 boundary followed by ';' in chunk 3 IS still detected.
            real_tok_file = root / "real_edge.js"
            real_edge_prefix = ("y" * (2 * preflight.SECRET_SCAN_CHUNK_BYTES - len(prefix_token) - 1)) + ";" + prefix_token
            real_tok_file.write_text(real_edge_prefix + ";" + ("z" * 1024) + "\n", encoding="utf-8")
            tok_errors: list = []
            tok_warnings: list = []
            is_utf8 = preflight._scan_file_secrets(real_tok_file, "real_edge.js", ".js", tok_errors, tok_warnings)
            self.assertTrue(is_utf8)
            self.assertEqual([e.code for e in tok_errors], ["secret_detected"])

            # CLI emits JSON even when malformed HTML URL is present.
            buf = io.StringIO()
            with redirect_stdout(buf):
                rc = preflight.main([str(site), "--json"])
            self.assertEqual(rc, 1)
            cli_payload = json.loads(buf.getvalue())
            self.assertIn("malformed_url", {e["code"] for e in cli_payload["errors"]})

            # Symlink passed to CLI without --detect must still fail symlink_forbidden.
            clean_dir = root / "clean_dist"
            clean_dir.mkdir()
            (clean_dir / "index.html").write_text("<h1>OK</h1>", encoding="utf-8")
            sym_dir = root / "dist_link"
            try:
                os.symlink(clean_dir, sym_dir)
            except OSError:
                sym_dir = None
            if sym_dir is not None:
                sym_buf = io.StringIO()
                with redirect_stdout(sym_buf):
                    sym_rc = preflight.main([str(sym_dir), "--json"])
                self.assertEqual(sym_rc, 1)
                sym_payload = json.loads(sym_buf.getvalue())
                self.assertIn("symlink_forbidden", {e["code"] for e in sym_payload["errors"]})

    def test_preflight_round3_base_fragments_walk_errors_fifo_oversized_deferred_and_link_parent(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)

            # 1. Empty first <base href=""> wins over later <base href="/assets/">;
            #    docs/page.html with <base href=".."> and /docs/.. resolve to root;
            #    fragment-only link with <base href="/missing.html"> checks missing.html.
            site = root / "base_site"
            (site / "assets").mkdir(parents=True)
            (site / "docs").mkdir(parents=True)
            (site / "index.html").write_text(
                '<!doctype html><base href=""><base href="/assets/"><script src="root.js"></script><a href="#top">Top</a>',
                encoding="utf-8",
            )
            (site / "root.js").write_text("console.log('root');", encoding="utf-8")
            (site / "docs" / "dotdot.html").write_text(
                '<!doctype html><base href=".."><script src="root.js"></script>',
                encoding="utf-8",
            )
            (site / "docs" / "rootdotdot.html").write_text(
                '<!doctype html><base href="/docs/.."><script src="root.js"></script>',
                encoding="utf-8",
            )
            base_ok = preflight.audit_site(site)
            self.assertTrue(base_ok["ok"], base_ok)

            (site / "docs" / "frag.html").write_text(
                '<!doctype html><base href="/missing.html"><a href="#sec">Jump</a>',
                encoding="utf-8",
            )
            base_frag = preflight.audit_site(site)
            self.assertFalse(base_frag["ok"])
            self.assertEqual(
                [(e["path"], e["code"]) for e in base_frag["errors"]],
                [("docs/frag.html", "broken_local_reference")],
            )

            # 2. Symlink root stops immediately without walking target contents.
            sym_root = root / "sym_site"
            os.symlink(site, sym_root)
            sym_rep = preflight.audit_site(sym_root)
            self.assertFalse(sym_rep["ok"])
            self.assertEqual(sym_rep["summary"]["file_count"], 0)
            self.assertEqual([e["code"] for e in sym_rep["errors"]], ["symlink_forbidden"])

            # 3. Path ending with '/..' through a symlinked child audits the OS-resolved parent ('project'), not cwd.
            project = root / "project"
            dist = project / "dist"
            dist.mkdir(parents=True)
            (project / "index.html").write_text("<h1>Project Root</h1>", encoding="utf-8")
            (dist / "index.html").write_text("<h1>Dist</h1>", encoding="utf-8")
            parent_link = root / "dist_sym_for_parent"
            os.symlink(dist, parent_link)
            p_buf = io.StringIO()
            with redirect_stdout(p_buf):
                p_rc = preflight.main([f"{parent_link}/..", "--json"])
            self.assertEqual(p_rc, 0, p_buf.getvalue())
            self.assertEqual(Path(json.loads(p_buf.getvalue())["site_dir"]).resolve(), project.resolve())

            # 4. Walk errors (unreadable subdirectory) must fail preflight via onerror.
            walk_site = root / "walk_site"
            walk_site.mkdir()
            (walk_site / "index.html").write_text("<h1>OK</h1>", encoding="utf-8")

            def _walk_with_perm_err(top, topdown=True, onerror=None, followlinks=False):
                if onerror is not None:
                    onerror(PermissionError(13, "Permission denied", str(walk_site / "secret_dir")))
                yield str(walk_site), [], ["index.html"]

            with mock.patch.object(preflight.os, "walk", side_effect=_walk_with_perm_err):
                walk_rep = preflight.audit_site(walk_site)
            self.assertFalse(walk_rep["ok"])
            self.assertIn("unreadable_directory", {e["code"] for e in walk_rep["errors"]})

            # 5. Non-regular files (FIFO) are rejected via lstat before ever opening them.
            fifo_site = root / "fifo_site"
            fifo_site.mkdir()
            (fifo_site / "index.html").write_text("<h1>OK</h1>", encoding="utf-8")
            fifo_path = fifo_site / "pipe.js"
            fifo_path.write_text("", encoding="utf-8")
            real_lstat = os.lstat

            def _fake_lstat(p, *args, **kwargs):
                st = real_lstat(p, *args, **kwargs)
                if Path(p) == fifo_path:
                    return os.stat_result((stat.S_IFIFO | 0o600, *st[1:]))
                return st

            with (
                mock.patch.object(preflight.os, "lstat", side_effect=_fake_lstat),
                mock.patch.object(preflight, "_scan_file_secrets", wraps=preflight._scan_file_secrets) as scan_spy,
            ):
                fifo_rep = preflight.audit_site(fifo_site)
            self.assertFalse(fifo_rep["ok"])
            self.assertIn("non_regular_file_forbidden", {e["code"] for e in fifo_rep["errors"]})
            scanned_rels = [call.args[1] for call in scan_spy.call_args_list]
            self.assertNotIn("pipe.js", scanned_rels)

            # 6. Oversized rejected files are not scanned or read after failing size check.
            big_site = root / "big_site"
            big_site.mkdir()
            (big_site / "index.html").write_text("<h1>Big</h1>", encoding="utf-8")
            (big_site / "_redirects").write_text("/old /new 301\n", encoding="utf-8")
            with mock.patch.object(preflight, "_scan_file_secrets") as mock_scan:
                big_rep = preflight.audit_site(big_site, max_file_mb=0)
            self.assertFalse(big_rep["ok"])
            mock_scan.assert_not_called()
            self.assertTrue(all(e["code"] == "file_too_large" for e in big_rep["errors"]))

            # 7. Max-width GitHub token deferred at chunk 2 edge is preserved if valid and skipped if extended by '_'.
            long_pat = "github_" + "pat_" + ("a" * 244)
            assert len(long_pat) == 255
            edge_pad = "x" * (2 * preflight.SECRET_SCAN_CHUNK_BYTES - len(long_pat) - 1)
            pat_valid = root / "pat_valid.js"
            pat_valid.write_text(edge_pad + ";" + long_pat + ";" + ("z" * 1024), encoding="utf-8")
            pat_errs: list = []
            preflight._scan_file_secrets(pat_valid, "pat_valid.js", ".js", pat_errs, [])
            self.assertEqual([e.code for e in pat_errs], ["secret_detected"])

            pat_id = root / "pat_ident.js"
            pat_id.write_text(edge_pad + ";" + long_pat + "_not_secret" + ("z" * 1024), encoding="utf-8")
            pat_id_errs: list = []
            preflight._scan_file_secrets(pat_id, "pat_ident.js", ".js", pat_id_errs, [])
            self.assertEqual(pat_id_errs, [])

            # 8. Query-bearing redirect self-loop & cycle detection in preflight parser; reject protocol-relative target.
            q_redirects = preflight.parse_redirects_text(
                "/a /a?x=1 302\n/b /c?y=2 302\n/c /b 302\n/ext //example.org/ext 302\n"
            )
            q_codes = {e.code for e in q_redirects.errors}
            self.assertIn("redirect_self_loop", q_codes)
            self.assertIn("redirect_cycle", q_codes)
            self.assertIn("invalid_redirect_target", q_codes)

    def test_preflight_round4_dir_links_hash_paths_bad_url_presence_loop_and_data_base(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            site = root / "site_r4"
            docs = site / "docs"
            hashed_dir = site / "docs#archive"
            docs.mkdir(parents=True)
            hashed_dir.mkdir(parents=True)
            (site / "index.html").write_text(
                '<!doctype html><a href="/docs/">Docs</a><script src="docs.js"></script>',
                encoding="utf-8",
            )
            (docs / "index.html").write_text("<h1>Docs</h1>", encoding="utf-8")
            (site / "docs.js").write_text("console.log(1);", encoding="utf-8")
            (hashed_dir / "index.html").write_text(
                '<!doctype html><base href="data:text/plain,hello"><script src="app.js"></script><a href="#frag">Frag</a>',
                encoding="utf-8",
            )
            (hashed_dir / "app.js").write_text("console.log('sib');", encoding="utf-8")

            ok_rep = preflight.audit_site(site)
            self.assertTrue(ok_rep["ok"], ok_rep)

            # ////[bad passes initial urlsplit and must complete JSON reporting without raising ValueError during join;
            # and ValueError raised during urljoin must also report a located malformed_url.
            (site / "index.html").write_text(
                '<!doctype html><a href="/docs/">Docs</a><a href="////[bad">Bad</a>',
                encoding="utf-8",
            )
            bad_url_rep = preflight.audit_site(site)
            self.assertFalse(bad_url_rep["ok"])
            self.assertEqual([(e.get("path"), e["code"]) for e in bad_url_rep["errors"]], [("index.html", "broken_local_reference")])

            (site / "index.html").write_text(
                '<!doctype html><a href="/docs/">Docs</a><a href="/weird">Weird</a>',
                encoding="utf-8",
            )
            with mock.patch.object(preflight, "urljoin", side_effect=ValueError("Invalid IPv6 URL")):
                join_err_rep = preflight.audit_site(site)
            self.assertFalse(join_err_rep["ok"])
            self.assertIn(("index.html", "malformed_url"), [(e.get("path"), e["code"]) for e in join_err_rep["errors"]])

            # Oversized _redirects & HTML must still record presence/counts while skipping reads.
            oversized_site = root / "oversized_presence"
            oversized_site.mkdir()
            (oversized_site / "index.html").write_text("<!doctype html><h1>Hi</h1>", encoding="utf-8")
            (oversized_site / "_redirects").write_text("/old /new 301\n", encoding="utf-8")
            ov_rep = preflight.audit_site(oversized_site, max_file_mb=0)
            self.assertTrue(ov_rep["summary"]["has_redirects"])
            self.assertEqual(ov_rep["summary"]["html_count"], 1)
            self.assertTrue(all(e["code"] == "file_too_large" for e in ov_rep["errors"]))

            # Symlink loop path in main() emits JSON error and exits 1 (handles both Python 3.9 RuntimeError and 3.10+ ELOOP).
            loop_link = root / "loop_a"
            loop_link_b = root / "loop_b"
            os.symlink(loop_link_b, loop_link)
            os.symlink(loop_link, loop_link_b)
            loop_buf = io.StringIO()
            with redirect_stdout(loop_buf):
                loop_rc = preflight.main([str(loop_link / "dist"), "--json"])
            self.assertEqual(loop_rc, 1)
            loop_payload = json.loads(loop_buf.getvalue())
            self.assertFalse(loop_payload["ok"])
            self.assertIn(loop_payload["errors"][0]["code"], {"invalid_directory_path", "missing_directory"})

            res_err_buf = io.StringIO()
            with (
                mock.patch.object(Path, "is_symlink", return_value=False),
                mock.patch.object(Path, "resolve", side_effect=RuntimeError("Symlink loop from 3.9")),
                redirect_stdout(res_err_buf),
            ):
                res_err_rc = preflight.main([str(root / "whatever"), "--json"])
            self.assertEqual(res_err_rc, 1)
            self.assertEqual(json.loads(res_err_buf.getvalue())["errors"][0]["code"], "invalid_directory_path")

    def test_preflight_round5_non_utf8_opaque_base_encoded_dots_detect_symlink_and_srcset(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)

            # 1. Non-UTF-8 filename reports invalid_filename_encoding without aborting audit or JSON/human output.
            enc_site = root / "enc_site"
            enc_site.mkdir()
            (enc_site / "index.html").write_text('<!doctype html><a href="/café.html">Cafe</a>', encoding="utf-8")
            (enc_site / "café.html").write_text("<h1>Cafe</h1>", encoding="utf-8")
            (enc_site / "broken.html").write_text('<!doctype html><script src="/missing.js"></script>', encoding="utf-8")
            orig_lstat = preflight.os.lstat
            index_stat = orig_lstat(enc_site / "index.html")
            bad_name = "bad\udcff.html"

            def _fake_walk(top, *args, **kwargs):
                yield str(enc_site), [], [bad_name, "broken.html", "café.html", "index.html"]

            def _fake_lstat(path, *args, **kwargs):
                if Path(path).name == bad_name:
                    return index_stat
                return orig_lstat(path, *args, **kwargs)

            with (
                mock.patch.object(preflight.os, "walk", side_effect=_fake_walk),
                mock.patch.object(preflight.os, "lstat", side_effect=_fake_lstat),
            ):
                enc_rep = preflight.audit_site(enc_site)
            self.assertFalse(enc_rep["ok"])
            enc_codes = [(e.get("path"), e["code"]) for e in enc_rep["errors"]]
            self.assertIn(("bad\\xff.html", "invalid_filename_encoding"), enc_codes)
            self.assertIn(("broken.html", "broken_local_reference"), enc_codes)
            json.dumps(enc_rep, ensure_ascii=False).encode("utf-8")
            preflight._format_human(enc_rep).encode("utf-8")

            # Defense in depth: UnicodeEncodeError in html_files loop also reports invalid_filename_encoding and continues.
            orig_doc_url = preflight._doc_url_for_rel_path
            def _boom_on_bad(rel_path: str) -> str:
                if rel_path == "café.html":
                    raise UnicodeEncodeError("utf-8", rel_path, 0, 1, "surrogates not allowed")
                return orig_doc_url(rel_path)

            with mock.patch.object(preflight, "_doc_url_for_rel_path", side_effect=_boom_on_bad):
                loop_guard_rep = preflight.audit_site(enc_site)
            guard_codes = [(e.get("path"), e["code"]) for e in loop_guard_rep["errors"]]
            self.assertIn(("café.html", "invalid_filename_encoding"), guard_codes)
            self.assertIn(("broken.html", "broken_local_reference"), guard_codes)

            # 2. Opaque <base href> fails unresolvable relative refs with located error while data:/javascript: keep doc fallback.
            opaque_site = root / "opaque_site"
            opaque_site.mkdir()
            (opaque_site / "app.js").write_text("console.log(1);", encoding="utf-8")
            (opaque_site / "index.html").write_text(
                '<!doctype html><base href="mailto:someone@example.test"><script src="app.js"></script><a href="#top">Top</a>',
                encoding="utf-8",
            )
            opaque_rep = preflight.audit_site(opaque_site)
            self.assertFalse(opaque_rep["ok"])
            self.assertEqual(
                [(e.get("path"), e["code"], e.get("line")) for e in opaque_rep["errors"]],
                [("index.html", "unresolvable_opaque_base", 1)],
            )

            (opaque_site / "index.html").write_text(
                '<!doctype html><base href="mailto:someone@example.test"><a href="#top">Top</a><a href="https://example.org/x">Ext</a>',
                encoding="utf-8",
            )
            self.assertTrue(preflight.audit_site(opaque_site)["ok"])

            for base_val in ("data:text/html,hi", "javascript:void(0)"):
                (opaque_site / "index.html").write_text(
                    f'<!doctype html><base href="{base_val}"><script src="app.js"></script>',
                    encoding="utf-8",
                )
                self.assertTrue(preflight.audit_site(opaque_site)["ok"], base_val)

            # 3. Encoded dot segments normalize in base and refs without decoding %2f.
            dots_site = root / "dots_site"
            (dots_site / "docs").mkdir(parents=True)
            (dots_site / "sub").mkdir(parents=True)
            (dots_site / "app.js").write_text("console.log(1);", encoding="utf-8")
            (dots_site / "index.html").write_text(
                '<!doctype html><a href="/docs/%2e/">Docs</a><script src="app.js"></script>',
                encoding="utf-8",
            )
            (dots_site / "docs" / "index.html").write_text(
                '<!doctype html><base href="/docs/%2e%2e/"><script src="app.js"></script>',
                encoding="utf-8",
            )
            (dots_site / "sub" / "page.html").write_text(
                '<!doctype html><script src="/docs/%2e%2e/app.js"></script><script src="%2E%2E/app.js"></script>',
                encoding="utf-8",
            )
            self.assertTrue(preflight.audit_site(dots_site)["ok"])

            (dots_site / "index.html").write_text(
                '<!doctype html><script src="/docs/%2e%2e%2fapp.js"></script><script src="/%2e%2e/app.js"></script>',
                encoding="utf-8",
            )
            dots_err_rep = preflight.audit_site(dots_site)
            self.assertFalse(dots_err_rep["ok"])
            self.assertEqual(
                {e["code"] for e in dots_err_rep["errors"]},
                {"broken_local_reference", "path_traversal"},
            )

            # 4. Direct symlink passed with --detect is rejected before framework detection.
            vite_proj = root / "vite_proj"
            (vite_proj / "dist").mkdir(parents=True)
            (vite_proj / "vite.config.ts").write_text("export default {};\n", encoding="utf-8")
            (vite_proj / "dist" / "index.html").write_text("<h1>Vite</h1>", encoding="utf-8")
            sym_vite = root / "sym_vite"
            os.symlink(vite_proj, sym_vite)

            sym_buf = io.StringIO()
            with redirect_stdout(sym_buf):
                sym_rc = preflight.main([str(sym_vite), "--detect", "--json"])
            self.assertEqual(sym_rc, 1)
            self.assertEqual(json.loads(sym_buf.getvalue())["errors"][0]["code"], "symlink_forbidden")

            real_buf = io.StringIO()
            with redirect_stdout(real_buf):
                real_rc = preflight.main([str(vite_proj), "--detect", "--json"])
            self.assertEqual(real_rc, 0)
            self.assertEqual(json.loads(real_buf.getvalue())["detected_framework"], "Vite")

            # 5. Responsive img/source srcset candidates are validated, including 4301-digit descriptors without crashing.
            srcset_site = root / "srcset_site"
            srcset_site.mkdir()
            (srcset_site / "ok.png").write_bytes(b"PNG")
            (srcset_site / "ok-2x.png").write_bytes(b"PNG")
            (srcset_site / "index.html").write_text(
                f'<!doctype html><img src="/ok.png" srcset="/ok.png 1x, /ok-2x.png {"9" * 4301}w">'
                '<picture><source srcset="/ok-2x.png 2x"></picture>',
                encoding="utf-8",
            )
            self.assertTrue(preflight.audit_site(srcset_site)["ok"])

            (srcset_site / "index.html").write_text(
                '<!doctype html><img srcset="/missing.png 1x"><picture><source srcset="/ok-2x.png 2x, /missing.webp 1x"></picture>',
                encoding="utf-8",
            )
            srcset_fail = preflight.audit_site(srcset_site)
            self.assertFalse(srcset_fail["ok"])
            self.assertEqual([e["code"] for e in srcset_fail["errors"]], ["broken_local_reference", "broken_local_reference"])

    def test_preflight_round6_srcset_parens_nbsp_https_base_inline_cap_and_root_dir(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)

            # 1. Non-nesting parenthesis state in srcset discovers missing.png after "bad.png ((x), missing.png 2x".
            paren_site = root / "paren_site"
            paren_site.mkdir()
            (paren_site / "bad.png").write_bytes(b"PNG")
            (paren_site / "index.html").write_text(
                '<!doctype html><img src="/bad.png" srcset="/bad.png ((x), /missing.png 2x">',
                encoding="utf-8",
            )
            paren_rep = preflight.audit_site(paren_site)
            self.assertFalse(paren_rep["ok"])
            self.assertEqual([e["code"] for e in paren_rep["errors"]], ["broken_local_reference"])
            self.assertIn("/missing.png", paren_rep["errors"][0]["message"])

            # 2. NBSP in srcset is preserved as part of the URL, not stripped as Unicode whitespace.
            nbsp_site = root / "nbsp_site"
            nbsp_site.mkdir()
            (nbsp_site / "hero.png").write_bytes(b"PNG")
            (nbsp_site / "index.html").write_text(
                '<!doctype html><img src="/hero.png" srcset="&#160;hero.png 1x">',
                encoding="utf-8",
            )
            nbsp_fail = preflight.audit_site(nbsp_site)
            self.assertFalse(nbsp_fail["ok"])
            self.assertEqual([e["code"] for e in nbsp_fail["errors"]], ["broken_local_reference"])

            (nbsp_site / "\u00a0hero.png").write_bytes(b"PNG")
            self.assertTrue(preflight.audit_site(nbsp_site)["ok"])
            (nbsp_site / "index.html").write_text(
                '<!doctype html><img src="/hero.png" srcset="/%C2%A0hero.png 1x">',
                encoding="utf-8",
            )
            self.assertTrue(preflight.audit_site(nbsp_site)["ok"])

            # 3. Same-scheme relative HTTPS <base href> ("https:assets/") resolves relative to document origin.
            base_site = root / "base_site"
            (base_site / "assets").mkdir(parents=True)
            (base_site / "docs" / "assets").mkdir(parents=True)
            (base_site / "assets" / "app.js").write_text("console.log(1);", encoding="utf-8")
            (base_site / "docs" / "assets" / "app.js").write_text("console.log(2);", encoding="utf-8")
            (base_site / "index.html").write_text(
                '<!doctype html><base href="https:assets/"><script src="app.js"></script>',
                encoding="utf-8",
            )
            (base_site / "docs" / "page.html").write_text(
                '<!doctype html><base href="https:assets/"><script src="app.js"></script>',
                encoding="utf-8",
            )
            self.assertTrue(preflight.audit_site(base_site)["ok"])

            (base_site / "index.html").write_text(
                '<!doctype html><base href="https://"><script src="app.js"></script>',
                encoding="utf-8",
            )
            mal_base_rep = preflight.audit_site(base_site)
            self.assertFalse(mal_base_rep["ok"])
            self.assertIn("malformed_url", {e["code"] for e in mal_base_rep["errors"]})

            # 4. Document base normalization runs once per HTML page (not once per reference).
            perf_site = root / "perf_site"
            (perf_site / "docs").mkdir(parents=True)
            (perf_site / "app.js").write_text("console.log(1);", encoding="utf-8")
            links = "".join('<script src="app.js"></script>' for _ in range(10))
            (perf_site / "index.html").write_text("<h1>Home</h1>", encoding="utf-8")
            (perf_site / "docs" / "many.html").write_text(
                f'<!doctype html><base href="/docs/%2e%2e/">{links}',
                encoding="utf-8",
            )
            seen_norm_paths: list[str] = []
            orig_norm = preflight._normalize_encoded_dot_segments

            def _spy_norm(p: str) -> str:
                seen_norm_paths.append(p)
                return orig_norm(p)

            with mock.patch.object(preflight, "_normalize_encoded_dot_segments", side_effect=_spy_norm):
                perf_rep = preflight.audit_site(perf_site)
            self.assertTrue(perf_rep["ok"])
            self.assertEqual(seen_norm_paths.count("/docs/%2e%2e/"), 1)

            # 5. JSON-encoded MCP payload size triggers cli_or_stdio even when raw text bytes < 512 KiB.
            quote_site = root / "quote_site"
            quote_site.mkdir()
            (quote_site / "index.html").write_text("<h1>OK</h1>", encoding="utf-8")
            # 300 KiB of ASCII quotes encodes to > 600 KiB as JSON-escaped string.
            (quote_site / "data.txt").write_text('"' * (300 * 1024), encoding="utf-8")
            quote_rep = preflight.audit_site(quote_site)
            self.assertTrue(quote_rep["ok"])
            self.assertEqual(quote_rep["transport_recommendation"]["mode"], "cli_or_stdio")
            self.assertIn("encoded MCP payload", quote_rep["transport_recommendation"]["reason"])
            self.assertIn("prefer_cli_or_stdio_transport", {w["code"] for w in quote_rep["warnings"]})

            # 6. Non-UTF-8 audited root directory emits invalid_directory_encoding and keeps real site_dir in JSON.
            backing_dir = root / "backing_site"
            backing_dir.mkdir()
            (backing_dir / "index.html").write_text("<!doctype html><h1>OK</h1>", encoding="utf-8")
            bad_root = root / "My\udcffSite"
            bad_root_str = str(bad_root)
            orig_is_symlink = Path.is_symlink
            orig_exists = Path.exists
            orig_is_dir = Path.is_dir
            orig_stat = Path.stat
            orig_read_text = Path.read_text
            orig_lstat = preflight.os.lstat
            index_stat = orig_lstat(backing_dir / "index.html")

            def _map_path(p: Path) -> Path:
                s = str(p)
                if s == bad_root_str:
                    return backing_dir
                if s.startswith(bad_root_str + "/"):
                    return backing_dir / s[len(bad_root_str) + 1 :]
                return p

            with (
                mock.patch.object(Path, "is_symlink", autospec=True, side_effect=lambda p: False if str(p) == bad_root_str else orig_is_symlink(p)),
                mock.patch.object(Path, "exists", autospec=True, side_effect=lambda p: orig_exists(_map_path(p))),
                mock.patch.object(Path, "is_dir", autospec=True, side_effect=lambda p: orig_is_dir(_map_path(p))),
                mock.patch.object(Path, "stat", autospec=True, side_effect=lambda p, *a, **kw: orig_stat(_map_path(p), *a, **kw)),
                mock.patch.object(Path, "read_text", autospec=True, side_effect=lambda p, *a, **kw: orig_read_text(_map_path(p), *a, **kw)),
                mock.patch.object(preflight.os, "walk", return_value=iter([(bad_root_str, [], ["index.html"])])),
                mock.patch.object(preflight.os, "lstat", side_effect=lambda p: index_stat if str(p) == f"{bad_root_str}/index.html" else orig_lstat(p)),
            ):
                bad_root_rep = preflight.audit_site(bad_root)
            self.assertFalse(bad_root_rep["ok"])
            self.assertEqual(bad_root_rep["site_dir"], bad_root_str)
            self.assertEqual([e["code"] for e in bad_root_rep["errors"]], ["invalid_directory_encoding"])
            self.assertEqual(bad_root_rep["transport_recommendation"]["mode"], "unavailable")
            json.dumps(bad_root_rep)
            preflight._format_human(bad_root_rep).encode("utf-8")

    def test_preflight_round7_http_authority_colon_base_crlf_inline_and_blocker_skip(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)

            # 1. Invalid shorthand HTTP authority ("http:example.test:bad/") reports malformed_url and checks relative refs.
            bad_auth = root / "bad_auth"
            bad_auth.mkdir()
            (bad_auth / "index.html").write_text(
                '<!doctype html><base href="http:example.test:bad/"><script src="app.js"></script>',
                encoding="utf-8",
            )
            bad_auth_rep = preflight.audit_site(bad_auth)
            self.assertFalse(bad_auth_rep["ok"])
            self.assertEqual({e["code"] for e in bad_auth_rep["errors"]}, {"malformed_url", "broken_local_reference"})

            # Valid shorthand external authority skips relative scripts; user@localhost and [::1] flag localhost_reference.
            ext_auth = root / "ext_auth"
            ext_auth.mkdir()
            (ext_auth / "index.html").write_text(
                '<!doctype html><base href="http:example.test/"><script src="app.js"></script>',
                encoding="utf-8",
            )
            self.assertTrue(preflight.audit_site(ext_auth)["ok"])

            for local_base in ("http:user@localhost/assets/", "http:[::1]/assets/"):
                (ext_auth / "index.html").write_text(
                    f'<!doctype html><base href="{local_base}"><script src="app.js"></script>',
                    encoding="utf-8",
                )
                local_rep = preflight.audit_site(ext_auth)
                self.assertFalse(local_rep["ok"], local_base)
                self.assertIn("localhost_reference", {e["code"] for e in local_rep["errors"]})

            # 2. Same-scheme relative base containing colons ("https:assets:2026/") resolves locally.
            colon_dir = root / "colon_site" / "assets:2026"
            colon_dir.mkdir(parents=True)
            (colon_dir / "app.js").write_text("console.log(1);", encoding="utf-8")
            (root / "colon_site" / "index.html").write_text(
                '<!doctype html><base href="https:assets:2026/"><script src="app.js"></script>',
                encoding="utf-8",
            )
            self.assertTrue(preflight.audit_site(root / "colon_site")["ok"])

            # 3. CRLF newlines are preserved in inline JSON-RPC payload estimation (unlike LF-only).
            crlf_site = root / "crlf_site"
            crlf_site.mkdir()
            (crlf_site / "index.html").write_text("<h1>OK</h1>", encoding="utf-8")
            (crlf_site / "crlf.txt").write_bytes(b"\r\n" * 153600)
            crlf_rep = preflight.audit_site(crlf_site)
            self.assertTrue(crlf_rep["ok"])
            self.assertEqual(crlf_rep["transport_recommendation"]["mode"], "cli_or_stdio")
            self.assertIn("encoded MCP payload", crlf_rep["transport_recommendation"]["reason"])

            (crlf_site / "crlf.txt").write_bytes(b"\n" * 153600)
            lf_rep = preflight.audit_site(crlf_site)
            self.assertTrue(lf_rep["ok"])
            self.assertEqual(lf_rep["transport_recommendation"]["mode"], "hosted_inline_ok")

            # 4. Blocking errors skip _estimate_inline_mcp_request_bytes and return unavailable transport.
            blocked_site = root / "blocked_site"
            blocked_site.mkdir()
            (blocked_site / "index.html").write_bytes(b"x")
            with mock.patch.object(preflight, "_estimate_inline_mcp_request_bytes", wraps=preflight._estimate_inline_mcp_request_bytes) as est_spy:
                blk_rep = preflight.audit_site(blocked_site, max_file_mb=0)
            self.assertFalse(blk_rep["ok"])
            self.assertEqual([e["code"] for e in blk_rep["errors"]], ["file_too_large"])
            self.assertEqual(blk_rep["summary"]["file_count"], 1)
            self.assertEqual(blk_rep["transport_recommendation"]["mode"], "unavailable")
            est_spy.assert_not_called()

    def test_preflight_round8_backslash_base_hosted_cap_reasons_and_shell_slug(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)

            # 1. Backslash special-scheme <base href> normalization + validation.
            bs_ext = root / "bs_ext"
            bs_ext.mkdir()
            (bs_ext / "index.html").write_text(
                '<!doctype html><base href="http:example.test:8080\\assets/"><script src="app.js"></script>',
                encoding="utf-8",
            )
            self.assertTrue(preflight.audit_site(bs_ext)["ok"])

            (bs_ext / "index.html").write_text(
                '<!doctype html><base href="http:example.test:bad\\assets/"><script src="app.js"></script>',
                encoding="utf-8",
            )
            bs_bad = preflight.audit_site(bs_ext)
            self.assertFalse(bs_bad["ok"])
            self.assertEqual({e["code"] for e in bs_bad["errors"]}, {"malformed_url", "broken_local_reference"})

            (bs_ext / "index.html").write_text(
                '<!doctype html><base href="http:localhost:8080\\assets/"><script src="app.js"></script>',
                encoding="utf-8",
            )
            bs_local = preflight.audit_site(bs_ext)
            self.assertFalse(bs_local["ok"])
            self.assertIn("localhost_reference", {e["code"] for e in bs_local["errors"]})

            bs_rel = root / "bs_rel"
            (bs_rel / "assets" / "sub").mkdir(parents=True)
            (bs_rel / "assets" / "sub" / "app.js").write_text("console.log(1);", encoding="utf-8")
            (bs_rel / "index.html").write_text(
                '<!doctype html><base href="https:assets\\sub/"><script src="app.js"></script>',
                encoding="utf-8",
            )
            self.assertTrue(preflight.audit_site(bs_rel)["ok"])

            # 2. Hosted 512 KiB cap overrides higher --inline-threshold-kb while preserving lower overrides.
            big_inline = root / "big_inline"
            big_inline.mkdir()
            (big_inline / "index.html").write_text("<h1>OK</h1>", encoding="utf-8")
            (big_inline / "big.txt").write_bytes(b"a" * (600 * 1024))
            capped_rep = preflight.audit_site(big_inline, inline_threshold_kb=1024)
            self.assertTrue(capped_rep["ok"])
            self.assertEqual(capped_rep["transport_recommendation"]["mode"], "cli_or_stdio")
            self.assertIn("512 KiB", capped_rep["transport_recommendation"]["reason"])

            small_cap = root / "small_cap"
            small_cap.mkdir()
            (small_cap / "index.html").write_text("<h1>OK</h1>", encoding="utf-8")
            (small_cap / "data.txt").write_bytes(b"a" * (12 * 1024))
            low_rep = preflight.audit_site(small_cap, inline_threshold_kb=10)
            self.assertTrue(low_rep["ok"])
            self.assertEqual(low_rep["transport_recommendation"]["mode"], "cli_or_stdio")
            self.assertIn("10 KiB", low_rep["transport_recommendation"]["reason"])

            # 3. 51-file limit or binary asset skips JSON estimation without reporting UTF-8 encoding failure.
            many_files = root / "many_files"
            many_files.mkdir()
            (many_files / "index.html").write_text("<h1>51</h1>", encoding="utf-8")
            for idx in range(50):
                (many_files / f"f{idx:02d}.txt").write_text("ok", encoding="utf-8")
            many_rep = preflight.audit_site(many_files)
            self.assertTrue(many_rep["ok"])
            self.assertEqual(many_rep["transport_recommendation"]["mode"], "cli_or_stdio")
            self.assertIn("51 files > 50", many_rep["transport_recommendation"]["reason"])
            self.assertNotIn("could not encode", many_rep["transport_recommendation"]["reason"])
            many_warn = [w for w in many_rep["warnings"] if w["code"] == "prefer_cli_or_stdio_transport"]
            self.assertEqual(len(many_warn), 1)
            self.assertIn("51 files > 50", many_warn[0]["message"])
            self.assertNotIn("could not encode", many_warn[0]["message"])

            bin_only = root / "bin_only"
            bin_only.mkdir()
            (bin_only / "index.html").write_text("<h1>Bin</h1>", encoding="utf-8")
            (bin_only / "img.png").write_bytes(b"\x89PNG\r\n\x1a\n\x00\xff")
            bin_rep = preflight.audit_site(bin_only)
            self.assertTrue(bin_rep["ok"])
            self.assertEqual(bin_rep["transport_recommendation"]["mode"], "cli_or_stdio")
            self.assertIn("binary or non-UTF-8", bin_rep["transport_recommendation"]["reason"])
            self.assertNotIn("could not encode", bin_rep["transport_recommendation"]["reason"])

            # 4. Recommended command uses shell-safe SITE_SLUG placeholder and preserves spaced directories.
            spaced = root / "My Spaced Site"
            spaced.mkdir()
            (spaced / "index.html").write_text("<h1>Spaced</h1>", encoding="utf-8")
            (spaced / "img.png").write_bytes(b"\x89PNG\r\n\x1a\n\x00\xff")
            spaced_rep = preflight.audit_site(spaced)
            self.assertTrue(spaced_rep["ok"])
            transport = spaced_rep["transport_recommendation"]
            cmd = transport["command"]
            self.assertIn('--site "${SITE_SLUG:?set SITE_SLUG}"', cmd)
            self.assertNotIn("<slug>", cmd)
            self.assertIn("SITE_SLUG", transport["command_env_hint"])
            spaced_warn = [w for w in spaced_rep["warnings"] if w["code"] == "prefer_cli_or_stdio_transport"][0]
            self.assertIn("SITE_SLUG", spaced_warn["message"])

            bin_dir = root / "fake_bin"
            bin_dir.mkdir()
            stub = bin_dir / "rapadura"
            stub.write_text(
                f"#!/bin/sh\nexec {shlex.quote(sys.executable)} -c 'import json, sys; print(json.dumps(sys.argv[1:]))' \"$@\"\n",
                encoding="utf-8",
            )
            os.chmod(stub, 0o755)

            base_env = {"PATH": f"{bin_dir}:{os.environ.get('PATH', '/usr/bin:/bin')}"}
            missing_slug = subprocess.run(["/bin/sh", "-c", cmd], env=base_env, capture_output=True, text=True)
            self.assertNotEqual(missing_slug.returncode, 0)
            self.assertIn("set SITE_SLUG", missing_slug.stderr)

            with_slug = subprocess.run(
                ["/bin/sh", "-c", cmd],
                env={**base_env, "SITE_SLUG": "demo-site"},
                capture_output=True,
                text=True,
            )
            self.assertEqual(with_slug.returncode, 0, with_slug.stderr)
            self.assertEqual(json.loads(with_slug.stdout), ["publish", str(spaced), "--site", "demo-site", "--json"])

    def test_preflight_round9_mixed_authority_slashes(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)

            # 1. Mixed/surplus slashes in external HTTP(S) authority preserve the host cleanly.
            ext = root / "ext"
            ext.mkdir()
            for base_val in (r"https://\cdn.example.test/assets/", "///cdn.example.test/assets/", r"http:\\\example.test:8080\assets/"):
                (ext / "index.html").write_text(
                    f'<!doctype html><base href="{base_val}"><script src="app.js"></script>',
                    encoding="utf-8",
                )
                rep = preflight.audit_site(ext)
                self.assertTrue(rep["ok"], (base_val, rep["errors"]))

            # 2. Scheme-less multi-slash authority with localhost (\\\localhost/assets/) must NOT resolve locally.
            local_trap = root / "local_trap"
            (local_trap / "localhost" / "assets").mkdir(parents=True)
            (local_trap / "localhost" / "assets" / "app.js").write_text("console.log(1);", encoding="utf-8")
            (local_trap / "index.html").write_text(
                r'<!doctype html><base href="\\\localhost/assets/"><script src="app.js"></script>',
                encoding="utf-8",
            )
            trap_rep = preflight.audit_site(local_trap)
            self.assertFalse(trap_rep["ok"])
            self.assertIn("localhost_reference", {e["code"] for e in trap_rep["errors"]})

            # 3. Single leading backslash (\assets/ and https:\assets/) on a nested page resolves to root assets/.
            single_slash = root / "single_slash"
            (single_slash / "assets").mkdir(parents=True)
            (single_slash / "docs").mkdir(parents=True)
            (single_slash / "index.html").write_text("<h1>Root</h1>", encoding="utf-8")
            nested_page = single_slash / "docs" / "page.html"
            for rel_base in (r"\assets/", r"https:\assets/"):
                (single_slash / "assets" / "app.js").write_text("console.log(1);", encoding="utf-8")
                nested_page.write_text(
                    f'<!doctype html><base href="{rel_base}"><script src="app.js"></script>',
                    encoding="utf-8",
                )
                self.assertTrue(preflight.audit_site(single_slash)["ok"], rel_base)
                (single_slash / "assets" / "app.js").unlink()
                missing_rep = preflight.audit_site(single_slash)
                self.assertFalse(missing_rep["ok"], rel_base)
                self.assertIn("broken_local_reference", {e["code"] for e in missing_rep["errors"]}, rel_base)

            # 4. Empty-host authority prefixes fail as malformed_url.
            empty_auth = root / "empty_auth"
            empty_auth.mkdir()
            for bad_base in (r"https://\\", "///", "http:///", "///?q=1"):
                (empty_auth / "index.html").write_text(
                    f'<!doctype html><base href="{bad_base}"><h1>X</h1>',
                    encoding="utf-8",
                )
                bad_rep = preflight.audit_site(empty_auth)
                self.assertFalse(bad_rep["ok"], bad_base)
                self.assertIn("malformed_url", {e["code"] for e in bad_rep["errors"]}, bad_base)

            # 5. Tabs/newlines in scheme & slash runs are stripped and decoded hostnames are validated.
            tab_auth = root / "tab_auth"
            tab_auth.mkdir()
            for valid_tab_base in (
                "ht&#9;tp:cdn.example.test/assets/",
                "https://&#9;/cdn.example.test/assets/",
            ):
                (tab_auth / "index.html").write_text(
                    f'<!doctype html><base href="{valid_tab_base}"><script src="app.js"></script>',
                    encoding="utf-8",
                )
                valid_tab_rep = preflight.audit_site(tab_auth)
                self.assertTrue(valid_tab_rep["ok"], valid_tab_base)
                self.assertEqual({w["code"] for w in valid_tab_rep["warnings"]}, {"missing_404_page"}, valid_tab_base)

            for idn_base in (
                f"https://{'ß' * 32}.example/assets/",
                "https://caf%C3%A9.example/assets/",
                "https://a\u200db.example/assets/",
                "https://café.example/assets/",
                "https://café.1../assets/",
                "https://café.0xzz/assets/",
                "https://ＸＮ－－ｃａｆ－ｄｍａ.example/assets/",
                "https://café.xn--9ca.example/assets/",
                "https://a\u0307.example/assets/",
                f"https://café.xn--9c{'a' * 1024}.example/assets/",
                f"https://café.xn--{codecs.encode(''.join(chr(0x4e00 + i) for i in range(200)), 'punycode').decode('ascii')}.example/assets/",
                f"https://café.{'xn--caf-dma.' * 60}example/assets/",
                f"https://café.{'xn--9caa.' * 64}example/assets/",
                f"https://café.xn--9c%F0%9C%B3%96{'a' * 122}.example/assets/",
                "https://café.xn--9c%F0%9C%B3%96a.example/assets/",
                "https://café.xn--9c%F0%9C%B3%96.example/assets/",
                "https://café.xn--9c\U0003ff00a.example/assets/",
                "https://café.xn---9ca.example/assets/",
                "https://ca&#xA7F1;e.example/assets/",
                "https://\U0001ccd6.example/assets/",
                "https://\U0001ccf1.\U0001ccf2.\U0001ccf3.\U0001ccf4/assets/",
            ):
                (tab_auth / "index.html").write_text(
                    f'<!doctype html><base href="{idn_base}"><script src="app.js"></script>',
                    encoding="utf-8",
                )
                idn_rep = preflight.audit_site(tab_auth)
                self.assertTrue(idn_rep["ok"], idn_base)
                self.assertEqual(idn_rep["errors"], [], idn_base)
                idn_warnings = [w for w in idn_rep["warnings"] if w["code"] == "unvalidated_idn_base_host"]
                self.assertEqual(len(idn_warnings), 1, idn_base)
                idn_warn = idn_warnings[0]
                self.assertEqual(idn_warn["path"], "index.html", idn_base)
                self.assertEqual(idn_warn["line"], 1, idn_base)
                self.assertTrue(idn_warn["message"].isascii(), idn_base)
                self.assertLess(len(idn_warn["message"]), 512, idn_base)

            for prefix_count in (4096, 16384):
                ipv4_prefix = "\U0001ccf0" * prefix_count
                (tab_auth / "index.html").write_text(
                    f'<!doctype html><base href="https://{ipv4_prefix}1.2.3.4/assets/"><script src="app.js"></script>',
                    encoding="utf-8",
                )
                bounded_rep = preflight.audit_site(tab_auth)
                self.assertTrue(bounded_rep["ok"], prefix_count)
                self.assertEqual(bounded_rep["errors"], [], prefix_count)
                bounded_warns = [w for w in bounded_rep["warnings"] if w["code"] == "unvalidated_idn_base_host"]
                self.assertEqual(len(bounded_warns), 1, prefix_count)
                bounded_warn = bounded_warns[0]
                self.assertEqual(bounded_warn["path"], "index.html", prefix_count)
                self.assertEqual(bounded_warn["line"], 1, prefix_count)
                self.assertTrue(bounded_warn["message"].isascii(), prefix_count)
                self.assertLess(len(bounded_warn["message"]), 512, prefix_count)
                self.assertIn(f"... (truncated, {prefix_count + 7} chars)", bounded_warn["message"], prefix_count)

            self.assertEqual(
                preflight._format_idn_host_preview("\U0001ccf0" * 13),
                "'" + "\\U0001ccf0" * 12 + "'... (truncated, 13 chars)",
            )
            mixed_preview = preflight._format_idn_host_preview("'" * 61 + '"' + "é")
            self.assertTrue(mixed_preview.isascii())
            self.assertLess(len(mixed_preview), 200)
            self.assertIn("... (truncated, 63 chars)", mixed_preview)

            short_idn_html = '<!doctype html><base href="https://ca&#xA7F1;e.example/assets/"><script src="app.js"></script>'
            (tab_auth / "index.html").write_text(short_idn_html, encoding="utf-8")
            short_idn_rep = preflight.audit_site(tab_auth)
            self.assertTrue(short_idn_rep["ok"])
            short_idn_warns = [w for w in short_idn_rep["warnings"] if w["code"] == "unvalidated_idn_base_host"]
            self.assertEqual(len(short_idn_warns), 1)
            self.assertIn("'ca\\ua7f1e.example'", short_idn_warns[0]["message"])
            self.assertNotIn("(truncated,", short_idn_warns[0]["message"])
            with ExitStack() as stack:
                ascii_site_dir: Path | None = tab_auth if str(tab_auth.resolve()).isascii() else None
                if ascii_site_dir is None:
                    candidates: list[str] = ["/tmp", "/var/tmp"]
                    system_root = os.environ.get("SystemRoot")
                    if system_root:
                        candidates.append(os.path.join(system_root, "Temp"))
                    candidates.append(str(ROOT))
                    for cand in candidates:
                        try:
                            resolved_cand = Path(cand).resolve()
                            if not resolved_cand.is_dir() or not str(resolved_cand).isascii():
                                continue
                            ascii_tmp = stack.enter_context(
                                tempfile.TemporaryDirectory(prefix="rapadura_ascii_", dir=str(resolved_cand))
                            )
                        except OSError:
                            continue
                        cand_path = Path(ascii_tmp)
                        if str(cand_path.resolve()).isascii():
                            (cand_path / "index.html").write_text(short_idn_html, encoding="utf-8")
                            ascii_site_dir = cand_path
                            break
                if ascii_site_dir is None:
                    self.fail("Could not create an ASCII-resolvable fixture directory for ASCII stdout CLI test")
                proc = subprocess.run(
                    [
                        sys.executable,
                        str(ROOT / "skills" / "rapadura-deploy-site" / "scripts" / "preflight_static_site.py"),
                        str(ascii_site_dir),
                    ],
                    env={**os.environ, "PYTHONIOENCODING": "ascii"},
                    capture_output=True,
                    check=False,
                )
                self.assertEqual(proc.returncode, 0, proc.stderr)
                self.assertEqual(proc.stderr, b"")
                stdout_text = proc.stdout.decode("ascii")
                self.assertIn("[unvalidated_idn_base_host]", stdout_text)
                self.assertIn("index.html:1", stdout_text)
                self.assertIn("'ca\\ua7f1e.example'", stdout_text)

            for local_dec_base in (
                "ht&#9;tp:localhost/assets/",
                "https:///%6cocalhost/assets/",
                "https://%3127.0.0.1/assets/",
                "https://127.1/assets/",
                "https://0x7f.1/assets/",
                "https://0177.0.0.1/assets/",
                "https://2130706433/assets/",
                "https://0/assets/",
                "https://0x/assets/",
                "https://127.0.0.1./assets/",
                "https://127.0.0.2/assets/",
                "https://ｌｏｃａｌｈｏｓｔ/",
                "https://ＬＯＣＡＬＨＯＳＴ。/",
                "https://loc&#x200b;alhost/",
                "https://localho\u017ft/",
                "https://１２７。１/",
                "https://127.\u00b2/",
                "https://loc\u3164alhost/",
                "https://\U0001ccf1\U0001ccf2\U0001ccf7.1/",
                "https://localho\ua7f1t/",
            ):
                (tab_auth / "index.html").write_text(
                    f'<!doctype html><base href="{local_dec_base}"><script src="app.js"></script>',
                    encoding="utf-8",
                )
                local_dec_rep = preflight.audit_site(tab_auth)
                self.assertFalse(local_dec_rep["ok"], local_dec_base)
                self.assertIn("localhost_reference", {e["code"] for e in local_dec_rep["errors"]}, local_dec_base)

            for bad_host_base in (
                "https://%2F/assets/",
                "https://caf%FF.example/assets/",
                "https://256.1.1.1/assets/",
                "https://1.2.3.4.5/assets/",
                "https://1.2.3.08/assets/",
                "https://0x100000000/assets/",
                "https://foo.123/assets/",
                "https://1..2/assets/",
                "https://%EF%BF%BD.example/",
                "https://foo%C2%A0bar.example/",
                "https://\uff0f/",
                "https://\u200b/",
                "https://a\u202eb.example/",
                "https://２５６．１．１．１/",
                "https://a\u2024b.example/",
                "https://ｘｎ－－/",
                "https://x\u200bn--/",
                "https://ｘｎ－－a/",
                "https://ｘｎ－－abc-/",
                "https://ｘｎ－－9999999999/",
                "https://café.xn--/",
                "https://xn--café.example/",
                "https://café.xn--a-8bb.example/",
                "https://\u0307a.example/",
                "https://\u200b\u0307a.example/",
                "https://xn--127.0.0.1/",
                "https://café.1/",
                "https://café.１/",
                "https://café.1./",
                "https://café.08/",
                "https://café.0x1/",
                "https://café.0x/",
                "https://café.\u00b2/",
                "https://\u212a.xn--.example/",
                "https://%E2%84%AA.xn--.example/",
                f"https://café.{'xn--9caa.' * 64}xn--.example/",
                f"https://café.xn--{'a' * 200}-.example/",
                f"https://café.xn--{'a' * 200}_.example/",
                f"https://café.{'xn--9caa.' * 64}xn--9.example/",
                "https://café.xn--9.example/",
                "https://café.xn----9ca.example/",
                "https://café.xn--e-xbb.example/",
                f"https://café.xn--9c%F0%9C%B3%96{'a' * 122}9.example/",
                "https://café.xn--9c%F0%9C%B3%96_.example/",
                "https://café.xn--9c%F0%9C%B3%96_a.example/",
                "https://café.xn--9c_%F0%9C%B3%96.example/",
                "https://café.xn--9c\U0003ff00_.example/",
                "https://\U0001ccf2\U0001ccf5\U0001ccf6.1.1.1/",
            ):
                (tab_auth / "index.html").write_text(
                    f'<!doctype html><base href="{bad_host_base}"><script src="app.js"></script>',
                    encoding="utf-8",
                )
                bad_host_rep = preflight.audit_site(tab_auth)
                self.assertFalse(bad_host_rep["ok"], bad_host_base)
                bad_codes = {e["code"] for e in bad_host_rep["errors"]}
                self.assertIn("malformed_url", bad_codes, bad_host_base)
                self.assertIn("broken_local_reference", bad_codes, bad_host_base)

            for public_ipv4_or_domain_base in (
                "https://93.184.216.34/assets/",
                "https://1.2.3.0x10/assets/",
                "https://127.0.0.1.example/assets/",
                "https://ｅｘａｍｐｌｅ.com/assets/",
                "https://xn--/",
                "https://%78n--/",
                "https://xn--caf-dma.example/assets/",
                "https://xn--a-8bb.example/assets/",
                "https://k.xn--.example/assets/",
                "https://\u212a.example/assets/",
            ):
                (tab_auth / "index.html").write_text(
                    f'<!doctype html><base href="{public_ipv4_or_domain_base}"><script src="app.js"></script>',
                    encoding="utf-8",
                )
                ok_num_rep = preflight.audit_site(tab_auth)
                self.assertTrue(ok_num_rep["ok"], public_ipv4_or_domain_base)
                self.assertEqual({w["code"] for w in ok_num_rep["warnings"]}, {"missing_404_page"}, public_ipv4_or_domain_base)


class RedirectsAndLiveTests(unittest.TestCase):
    def setUp(self) -> None:
        super().setUp()
        for var in ("no_proxy", "NO_PROXY"):
            prev = os.environ.get(var)
            if prev is None:
                self.addCleanup(os.environ.pop, var, None)
            else:
                self.addCleanup(os.environ.__setitem__, var, prev)
            existing = [part.strip() for part in (prev or "").split(",") if part.strip()]
            for host in ("127.0.0.1", "localhost", "::1"):
                if host not in existing:
                    existing.append(host)
            os.environ[var] = ",".join(existing)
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

            with mock.patch.object(Path, "is_file", side_effect=PermissionError("unsearchable parent")):
                unsearchable = redirects_dns.validate_redirects_file(r_file)
                self.assertIn("unreadable_redirects_file", {e.code for e in unsearchable.errors})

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

        # Missing DNS tools must fail when verify_token is requested, and only warn otherwise.
        single_ip = [(2, 1, 6, "", ("192.0.2.10", 443))]
        with (
            mock.patch.object(redirects_dns.socket, "getaddrinfo", return_value=single_ip),
            mock.patch.object(redirects_dns, "_lookup_txt_records", return_value=(None, "dns_tool_unavailable")),
            mock.patch.object(redirects_dns, "_single_probe", return_value=(200, {}, b"ok")),
        ):
            res_req = redirects_dns.check_custom_domain("www.example.com", expected_ip="192.0.2.10", verify_token="abc")
            self.assertIn("verify_txt_unverified", {e["code"] for e in res_req["errors"]})
            res_opt = redirects_dns.check_custom_domain("www.example.com", expected_ip="192.0.2.10", verify_token=None)
            self.assertEqual(res_opt["errors"], [])
            self.assertIn("dns_tool_unavailable", {w["code"] for w in res_opt["warnings"]})

        # HTTP downgrade and missing Location in HTTPS redirects must both report errors while keeping tls_ok=True.
        with (
            mock.patch.object(redirects_dns.socket, "getaddrinfo", return_value=single_ip),
            mock.patch.object(redirects_dns, "_lookup_txt_records", return_value=(["rapadura-verify=abc"], None)),
            mock.patch.object(
                redirects_dns,
                "_single_probe",
                side_effect=[(301, {"location": "http://www.example.com/"}, b"")],
            ),
        ):
            downgrade = redirects_dns.check_custom_domain("www.example.com", expected_ip="192.0.2.10", verify_token="abc")
            self.assertTrue(downgrade["tls_ok"])
            self.assertIn("https_redirect_downgrade", {e["code"] for e in downgrade["errors"]})

        with (
            mock.patch.object(redirects_dns.socket, "getaddrinfo", return_value=single_ip),
            mock.patch.object(redirects_dns, "_lookup_txt_records", return_value=(["rapadura-verify=abc"], None)),
            mock.patch.object(redirects_dns, "_single_probe", return_value=(302, {}, b"")),
        ):
            no_loc = redirects_dns.check_custom_domain("www.example.com", expected_ip="192.0.2.10", verify_token="abc")
            self.assertTrue(no_loc["tls_ok"])
            self.assertIn("https_redirect_missing_location", {e["code"] for e in no_loc["errors"]})

    def test_redirects_and_dns_round3_hardening(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            site = Path(tmp)
            (site / "index.html").write_text("<h1>SPA</h1>", encoding="utf-8")
            r_file = site / "_redirects"
            r_file.write_text("/a /a?x=1 302\n/b /c?y=2 302\n/c /b 302\n", encoding="utf-8")
            val = redirects_dns.validate_redirects_file(r_file, site_dir=site)
            codes = {e.code for e in val.errors}
            self.assertIn("redirect_self_loop", codes)
            self.assertIn("redirect_cycle", codes)

            # os.walk permission failure propagates into unreadable_site_dir.
            def _walk_err(top, topdown=True, onerror=None, followlinks=False):
                if onerror is not None:
                    onerror(PermissionError(13, "denied", str(site / "secret")))
                yield str(site), [], ["index.html"]

            with mock.patch.object(redirects_dns.os, "walk", side_effect=_walk_err):
                walk_val = redirects_dns.validate_redirects_file(r_file, site_dir=site)
            self.assertIn("unreadable_site_dir", {e.code for e in walk_val.errors})

        # TXT lookup distinguishes tool OSError fallback, failed query vs missing tools, and nonzero nslookup exit.
        with (
            mock.patch.object(redirects_dns.shutil, "which", side_effect=lambda name: f"/usr/bin/{name}"),
            mock.patch.object(
                redirects_dns.subprocess,
                "run",
                side_effect=[
                    OSError("Exec format error"),
                    subprocess.CompletedProcess(["nslookup"], 0, stdout='text = "rapadura-verify=ok"\n', stderr=""),
                ],
            ),
        ):
            vals, warn = redirects_dns._lookup_txt_records("_rapadura-verify.example.com", 2.0)
            self.assertEqual(vals, ["rapadura-verify=ok"])
            self.assertIsNone(warn)

        with (
            mock.patch.object(redirects_dns.shutil, "which", side_effect=lambda name: "/usr/bin/dig" if name == "dig" else None),
            mock.patch.object(redirects_dns.subprocess, "run", side_effect=subprocess.TimeoutExpired(["dig"], 2.0)),
        ):
            vals_to, warn_to = redirects_dns._lookup_txt_records("_rapadura-verify.example.com", 2.0)
            self.assertIsNone(vals_to)
            self.assertEqual(warn_to, "txt_lookup_failed")

        with (
            mock.patch.object(redirects_dns.shutil, "which", side_effect=lambda name: "/usr/bin/nslookup" if name == "nslookup" else None),
            mock.patch.object(
                redirects_dns.subprocess,
                "run",
                return_value=subprocess.CompletedProcess(["nslookup"], 2, stdout="", stderr="connection timed out"),
            ),
        ):
            vals_ns, warn_ns = redirects_dns._lookup_txt_records("_rapadura-verify.example.com", 2.0)
            self.assertIsNone(vals_ns)
            self.assertEqual(warn_ns, "txt_lookup_failed")

        single_ip = [(2, 1, 6, "", ("192.0.2.10", 443))]
        with (
            mock.patch.object(redirects_dns.socket, "getaddrinfo", return_value=single_ip),
            mock.patch.object(redirects_dns, "_lookup_txt_records", return_value=(None, "txt_lookup_failed")),
            mock.patch.object(redirects_dns, "_single_probe", return_value=(200, {}, b"ok")),
        ):
            failed_q = redirects_dns.check_custom_domain("www.example.com", expected_ip="192.0.2.10", verify_token="abc")
            self.assertEqual(failed_q["errors"][0]["code"], "verify_txt_unverified")
            self.assertNotIn("neither", failed_q["errors"][0]["message"].lower())

        # Live raw redirect opener handles malformed Location without urllib raising before handler catches it.
        with _StubServer({"/": (302, {"Location": "https://[bad/"}, b"")}) as srv:
            opener = redirects_dns._build_no_redirect_opener()
            status, hdrs, _ = redirects_dns._single_probe(opener, srv.base_url + "/", 2.0)
            self.assertEqual(status, 302)
            self.assertEqual(hdrs["location"], "https://[bad/")

        # 300 with Location checks HTTP downgrade; 300 without Location succeeds; Unicode Location encodes cleanly.
        with (
            mock.patch.object(redirects_dns.socket, "getaddrinfo", return_value=single_ip),
            mock.patch.object(redirects_dns, "_lookup_txt_records", return_value=(["rapadura-verify=abc"], None)),
            mock.patch.object(redirects_dns, "_single_probe", return_value=(300, {"location": "http://www.example.com/"}, b"")),
        ):
            r300_http = redirects_dns.check_custom_domain("www.example.com", expected_ip="192.0.2.10", verify_token="abc")
            self.assertIn("https_redirect_downgrade", {e["code"] for e in r300_http["errors"]})

        with (
            mock.patch.object(redirects_dns.socket, "getaddrinfo", return_value=single_ip),
            mock.patch.object(redirects_dns, "_lookup_txt_records", return_value=(["rapadura-verify=abc"], None)),
            mock.patch.object(redirects_dns, "_single_probe", return_value=(300, {}, b"")),
        ):
            r300_empty = redirects_dns.check_custom_domain("www.example.com", expected_ip="192.0.2.10", verify_token="abc")
            self.assertEqual(r300_empty["errors"], [])

        seen_probe_urls: list[str] = []

        def _unicode_redir_probe(opener, url, timeout):
            seen_probe_urls.append(url)
            if url == "https://www.example.com/":
                return (302, {"location": "/caf\u00e9"}, b"")
            return (200, {}, b"ok")

        with (
            mock.patch.object(redirects_dns.socket, "getaddrinfo", return_value=single_ip),
            mock.patch.object(redirects_dns, "_lookup_txt_records", return_value=(["rapadura-verify=abc"], None)),
            mock.patch.object(redirects_dns, "_single_probe", side_effect=_unicode_redir_probe),
        ):
            r_uni = redirects_dns.check_custom_domain("www.example.com", expected_ip="192.0.2.10", verify_token="abc")
            self.assertEqual(r_uni["errors"], [])
            self.assertEqual(seen_probe_urls, ["https://www.example.com/", "https://www.example.com/caf%C3%A9"])

    def test_redirects_and_dns_round4_protocol_relative_nobody_read_and_dig_servfail(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            r_file = Path(tmp) / "_redirects"
            r_file.write_text("/old //other.example/old 302\n", encoding="utf-8")
            val = redirects_dns.validate_redirects_file(r_file)
            self.assertEqual([e.code for e in val.errors], ["invalid_redirect_target"])

        # _single_probe returns redirect headers without calling resp.read() on GET fallback body.
        import http.client as _hc

        with _StubServer({"/": (302, {"Location": "/next"}, b"ignored redirect body")}) as srv:
            opener = redirects_dns._build_no_redirect_opener()
            with mock.patch.object(_hc.HTTPResponse, "read", autospec=True, wraps=_hc.HTTPResponse.read) as read_spy:
                st, hdrs, body = redirects_dns._single_probe(opener, srv.base_url + "/", 2.0)
            self.assertEqual(st, 302)
            self.assertEqual(hdrs["location"], "/next")
            self.assertEqual(body, b"")
            read_spy.assert_not_called()

        # dig exit 0 with SERVFAIL must fall through to nslookup / txt_lookup_failed; NOERROR parses TXT; NXDOMAIN returns [].
        servfail_out = ";; Got answer:\n;; ->>HEADER<<- opcode: QUERY, status: SERVFAIL, id: 1\n"
        noerror_out = (
            ";; Got answer:\n"
            ";; ->>HEADER<<- opcode: QUERY, status: NOERROR, id: 2\n\n"
            ";; ANSWER SECTION:\n"
            '_rapadura-verify.example.com. 60 IN TXT "rapadura-verify=tok1"\n'
        )
        nxdomain_out = ";; Got answer:\n;; ->>HEADER<<- opcode: QUERY, status: NXDOMAIN, id: 3\n"

        with (
            mock.patch.object(redirects_dns.shutil, "which", side_effect=lambda name: "/usr/bin/dig" if name == "dig" else None),
            mock.patch.object(
                redirects_dns.subprocess,
                "run",
                return_value=subprocess.CompletedProcess(["dig"], 0, stdout=servfail_out, stderr=""),
            ),
        ):
            vals_sf, err_sf = redirects_dns._lookup_txt_records("_rapadura-verify.example.com", 2.0)
            self.assertIsNone(vals_sf)
            self.assertEqual(err_sf, "txt_lookup_failed")

        with (
            mock.patch.object(redirects_dns.shutil, "which", side_effect=lambda name: "/usr/bin/dig" if name == "dig" else None),
            mock.patch.object(
                redirects_dns.subprocess,
                "run",
                return_value=subprocess.CompletedProcess(["dig"], 0, stdout=noerror_out, stderr=""),
            ),
        ):
            vals_ok, err_ok = redirects_dns._lookup_txt_records("_rapadura-verify.example.com", 2.0)
            self.assertEqual(vals_ok, ["rapadura-verify=tok1"])
            self.assertIsNone(err_ok)

        with (
            mock.patch.object(redirects_dns.shutil, "which", side_effect=lambda name: "/usr/bin/dig" if name == "dig" else None),
            mock.patch.object(
                redirects_dns.subprocess,
                "run",
                return_value=subprocess.CompletedProcess(["dig"], 0, stdout=nxdomain_out, stderr=""),
            ),
        ):
            vals_nx, err_nx = redirects_dns._lookup_txt_records("_rapadura-verify.example.com", 2.0)
            self.assertEqual(vals_nx, [])
            self.assertIsNone(err_nx)

    def test_redirects_and_dns_round5_nslookup_txt_containing_error_keywords(self) -> None:
        ns_ok_with_keywords = (
            "Server:\t\t127.0.0.53\n"
            "Address:\t127.0.0.53#53\n\n"
            "Non-authoritative answer:\n"
            '_rapadura-verify.example.com\ttext = "rapadura-verify=abc"\n'
            '_rapadura-verify.example.com\ttext = "refused"\n'
            '_rapadura-verify.example.com\ttext = "servfail"\n'
            '_rapadura-verify.example.com\ttext = "timed out"\n'
        )
        single_ip = [(2, 1, 6, "", ("192.0.2.10", 443))]
        with (
            mock.patch.object(redirects_dns.shutil, "which", side_effect=lambda name: "/usr/bin/nslookup" if name == "nslookup" else None),
            mock.patch.object(
                redirects_dns.subprocess,
                "run",
                return_value=subprocess.CompletedProcess(["nslookup"], 0, stdout=ns_ok_with_keywords, stderr=""),
            ),
            mock.patch.object(redirects_dns.socket, "getaddrinfo", return_value=single_ip),
            mock.patch.object(redirects_dns, "_single_probe", return_value=(200, {}, b"ok")),
        ):
            vals, err = redirects_dns._lookup_txt_records("_rapadura-verify.example.com", 2.0)
            self.assertIsNone(err)
            self.assertEqual(vals, ["rapadura-verify=abc", "refused", "servfail", "timed out"])
            dom_rep = redirects_dns.check_custom_domain("www.example.com", expected_ip="192.0.2.10", verify_token="abc")
            self.assertEqual(dom_rep["errors"], [])
            self.assertTrue(dom_rep["tls_ok"])
            self.assertEqual(dom_rep["txt_values"], ["rapadura-verify=abc", "refused", "servfail", "timed out"])

        for rc_code, fail_out, fail_err in (
            (0, "** server can't find _rapadura-verify.example.com: REFUSED\n", ""),
            (0, "** server can't find _rapadura-verify.example.com: SERVFAIL\n", ""),
            (0, ";; connection timed out; no servers could be reached\n", ""),
            (0, "", ";; communications error to 127.0.0.1#53: timed out\n"),
            (0, "", ";; communications error to 127.0.0.1#53: timed out\n;; no servers could be reached\n"),
            (1, "", ";; communications error to 127.0.0.1#53: timed out\n"),
        ):
            with (
                mock.patch.object(redirects_dns.shutil, "which", side_effect=lambda name: "/usr/bin/nslookup" if name == "nslookup" else None),
                mock.patch.object(
                    redirects_dns.subprocess,
                    "run",
                    return_value=subprocess.CompletedProcess(["nslookup"], rc_code, stdout=fail_out, stderr=fail_err),
                ),
                mock.patch.object(redirects_dns.socket, "getaddrinfo", return_value=single_ip),
                mock.patch.object(redirects_dns, "_single_probe", return_value=(200, {}, b"ok")),
            ):
                vals_f, err_f = redirects_dns._lookup_txt_records("_rapadura-verify.example.com", 2.0)
                self.assertIsNone(vals_f)
                self.assertEqual(err_f, "txt_lookup_failed")
                fail_dom = redirects_dns.check_custom_domain("www.example.com", expected_ip="192.0.2.10", verify_token="abc")
                self.assertIn("verify_txt_unverified", {e["code"] for e in fail_dom["errors"]})

    def test_redirects_and_dns_round6_nslookup_transient_timeout_and_retry(self) -> None:
        single_ip = [(2, 1, 6, "", ("192.0.2.10", 443))]
        retry_comm_out = (
            ";; communications error to 127.0.0.1#53: timed out\n"
            "Server:\t\t127.0.0.53\n"
            "Non-authoritative answer:\n"
            '_rapadura-verify.example.com\ttext = "rapadura-verify=abc"\n'
        )
        retry_timeout_out = (
            "DNS request timed out.\n"
            "    timeout was 2 seconds.\n"
            '_rapadura-verify.example.com\ttext = "rapadura-verify=abc"\n'
        )
        for ok_out in (retry_comm_out, retry_timeout_out):
            with (
                mock.patch.object(redirects_dns.shutil, "which", side_effect=lambda name: "/usr/bin/nslookup" if name == "nslookup" else None),
                mock.patch.object(
                    redirects_dns.subprocess,
                    "run",
                    return_value=subprocess.CompletedProcess(["nslookup"], 0, stdout=ok_out, stderr=""),
                ),
                mock.patch.object(redirects_dns.socket, "getaddrinfo", return_value=single_ip),
                mock.patch.object(redirects_dns, "_single_probe", return_value=(200, {}, b"ok")),
            ):
                vals, err = redirects_dns._lookup_txt_records("_rapadura-verify.example.com", 2.0)
                self.assertIsNone(err)
                self.assertEqual(vals, ["rapadura-verify=abc"])
                dom_rep = redirects_dns.check_custom_domain("www.example.com", expected_ip="192.0.2.10", verify_token="abc")
                self.assertEqual(dom_rep["errors"], [])

        with (
            mock.patch.object(redirects_dns.shutil, "which", side_effect=lambda name: "/usr/bin/nslookup" if name == "nslookup" else None),
            mock.patch.object(
                redirects_dns.subprocess,
                "run",
                return_value=subprocess.CompletedProcess(["nslookup"], 0, stdout="DNS request timed out.\n", stderr=""),
            ),
        ):
            vals_none, err_none = redirects_dns._lookup_txt_records("_rapadura-verify.example.com", 2.0)
            self.assertIsNone(vals_none)
            self.assertEqual(err_none, "txt_lookup_failed")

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
                b"<!doctype html><base href='/static/'><picture><source srcset='hero.webp 2x, /caf\xc3\xa9.png 1x'></picture>"
                b"<script src='/bundle'></script><script src='/app.js?v=1'></script><script src='/app.js?v=2'></script>",
            ),
            "/redirect-dead": (302, {"Content-Type": "text/html"}, b""),
            "/static/hero.webp": (200, {"Content-Type": "image/webp"}, b"RIFF"),
            "/caf%C3%A9.png": (200, {"Content-Type": "image/png"}, b"PNG"),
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
                self.assertTrue(checked_paths["/café.png"]["ok"])
                self.assertFalse(checked_paths["/bundle"]["ok"])
                self.assertFalse(checked_paths["/app.js?v=1"]["ok"])
                self.assertTrue(checked_paths["/app.js?v=2"]["ok"])

                cand_report = verify_live.inspect_site_url(cand_srv.base_url, [], enforce_same_origin=True)
                self.assertFalse(cand_report["ok"])
                self.assertEqual(cand_report["errors"][0]["code"], "cross_origin_redirect")

                # Single-URL CLI must reject cross-origin redirect unless --allow-origin is provided.
                with redirect_stdout(io.StringIO()):
                    self.assertEqual(verify_live.main(["--url", cand_srv.base_url]), 1)
                custom_routes = {
                    "/": (302, {"Location": live_srv.base_url + "/ok", "Content-Type": "text/html"}, b""),
                }
                ok_dest_routes = {
                    "/ok": (200, {"Content-Type": "text/html"}, b"<h1>Custom</h1><script src='/main.js'></script>"),
                    "/main.js": (200, {"Content-Type": "application/javascript"}, b"console.log(1)"),
                }
                with _StubServer(custom_routes) as redir_srv, _StubServer(ok_dest_routes) as dest_srv:
                    redir_srv.routes["/"] = (302, {"Location": dest_srv.base_url + "/ok", "Content-Type": "text/html"}, b"")
                    with redirect_stdout(io.StringIO()):
                        self.assertEqual(verify_live.main(["--url", redir_srv.base_url]), 1)
                        self.assertEqual(verify_live.main(["--url", redir_srv.base_url, "--allow-origin", dest_srv.base_url]), 0)

    def test_verify_live_round2_asset_redirect_malformed_redirect_and_route_ranking(self) -> None:
        # 1. Malformed Location redirect on '/' must record malformed_redirect_url and still check '/about' + emit JSON.
        bad_redir_routes = {
            "/": (302, {"Location": "https://[broken", "Content-Type": "text/html"}, b""),
            "/about": (200, {"Content-Type": "text/html"}, b"<h1>About OK</h1>"),
        }
        with _StubServer(bad_redir_routes) as bad_srv:
            buf = io.StringIO()
            with redirect_stdout(buf):
                rc = verify_live.main(["--url", bad_srv.base_url, "--routes", "/about", "--json"])
            self.assertEqual(rc, 1)
            payload = json.loads(buf.getvalue())
            self.assertEqual([e["code"] for e in payload["errors"]], ["malformed_redirect_url"])
            routes_map = {r["route"]: r for r in payload["routes"]}
            self.assertFalse(routes_map["/"]["ok"])
            self.assertTrue(routes_map["/about"]["ok"])

        # 2. Off-origin candidate asset redirect must fail, keep same-origin asset redirects passing, and withhold healthier verdict.
        live_asset_routes = {
            "/": (200, {"Content-Type": "text/html"}, b"<!doctype html><script src='/app.js'></script>"),
            "/app.js": (200, {"Content-Type": "application/javascript"}, b"console.log('live')"),
        }
        with _StubServer(live_asset_routes) as live_srv:
            cand_asset_routes = {
                "/": (
                    200,
                    {"Content-Type": "text/html"},
                    b"<!doctype html><script src='/app.js'></script><link rel='stylesheet' href='/site.css'>",
                ),
                "/app.js": (302, {"Location": live_srv.base_url + "/app.js"}, b""),
                "/site.css": (302, {"Location": "/assets/site.css"}, b""),
                "/assets/site.css": (200, {"Content-Type": "text/css"}, b"body{}"),
            }
            with _StubServer(cand_asset_routes) as cand_srv:
                live_srv.routes["/"] = (
                    200,
                    {"Content-Type": "text/html"},
                    b"<!doctype html><script src='/app.js'></script><link rel='stylesheet' href='/site.css'>",
                )
                live_srv.routes["/app.js"] = (404, {"Content-Type": "text/html"}, b"404")
                live_srv.routes["/site.css"] = (200, {"Content-Type": "text/css"}, b"body{}")

                buf = io.StringIO()
                with redirect_stdout(buf):
                    rc = verify_live.main(["--url", live_srv.base_url, "--compare", cand_srv.base_url, "--json"])
                self.assertEqual(rc, 0)
                cmp_payload = json.loads(buf.getvalue())
                cand_assets = {a["path"]: a for a in cmp_payload["candidate"]["assets"]}
                self.assertFalse(cand_assets["/app.js"]["ok"])
                self.assertTrue(cand_assets["/site.css"]["ok"])
                self.assertNotIn("/app.js", cmp_payload["comparison"]["broken_on_live_ok_on_candidate"])
                self.assertEqual(cmp_payload["comparison"]["verdict"], "unverified_comparison")
                self.assertIn("/app.js", cmp_payload["comparison"]["uncomparable_assets"])

        # 3. Live cross-origin redirect on /about must withhold candidate_healthier even if candidate /about returns 200.
        with _StubServer({"/": (200, {"Content-Type": "text/html"}, b"<h1>Custom</h1>"), "/about": (200, {"Content-Type": "text/html"}, b"<h1>Custom About</h1>")}) as ext_srv:
            live_routes = {
                "/": (200, {"Content-Type": "text/html"}, b"<h1>Live</h1>"),
                "/about": (302, {"Location": ext_srv.base_url + "/about"}, b""),
            }
            cand_routes = {
                "/": (200, {"Content-Type": "text/html"}, b"<h1>Cand</h1>"),
                "/about": (200, {"Content-Type": "text/html"}, b"<h1>Cand About</h1>"),
            }
            with _StubServer(live_routes) as live_srv, _StubServer(cand_routes) as cand_srv:
                live_rep = verify_live.inspect_site_url(live_srv.base_url, ["/about"], enforce_same_origin=True)
                cand_rep = verify_live.inspect_site_url(cand_srv.base_url, ["/about"], enforce_same_origin=True)
                comp = verify_live.compare_sites(live_rep, cand_rep)
                self.assertEqual(comp["verdict"], "unverified_comparison")
                self.assertEqual(comp["uncomparable_routes"], ["/about"])

        # 4. Candidate failing a critical working route (1 route error) must NOT outrank live with 2 broken assets.
        live_degraded_assets = {
            "/": (200, {"Content-Type": "text/html"}, b"<!doctype html><script src='/a.js'></script><script src='/b.js'></script>"),
            "/about": (200, {"Content-Type": "text/html"}, b"<h1>About</h1>"),
            "/a.js": (404, {"Content-Type": "text/html"}, b"404"),
            "/b.js": (404, {"Content-Type": "text/html"}, b"404"),
        }
        cand_broken_route = {
            "/": (404, {"Content-Type": "text/html"}, b"<h1>Missing Home</h1>"),
            "/about": (200, {"Content-Type": "text/html"}, b"<h1>About</h1>"),
        }
        with _StubServer(live_degraded_assets) as live_srv, _StubServer(cand_broken_route) as cand_srv:
            live_rep = verify_live.inspect_site_url(live_srv.base_url, ["/about"])
            cand_rep = verify_live.inspect_site_url(cand_srv.base_url, ["/about"])
            comp = verify_live.compare_sites(live_rep, cand_rep)
            self.assertEqual(comp["verdict"], "live_healthier")
            self.assertEqual(comp["candidate_route_regressions"], ["/"])

    def test_verify_live_round3_srcset_ports_preflight_hop_no_buffer_idna_ambiguous_and_unverified_cand(self) -> None:
        # 1. WHATWG srcset keeps internal URL commas and skips data URIs.
        self.assertEqual(
            verify_live._parse_srcset("/image?crop=1,2 2x, data:image/png;base64,AAAA 1x, /hero.webp 1x"),
            ["/image?crop=1,2", "/hero.webp"],
        )

        # 2. Explicit default ports match implicit default ports; non-default ports stay distinct.
        self.assertEqual(verify_live._origin_key("https://site.example:443/home"), verify_live._origin_key("https://site.example/"))
        self.assertEqual(verify_live._origin_key("http://site.example:80/a"), verify_live._origin_key("http://site.example/"))
        self.assertNotEqual(verify_live._origin_key("https://site.example:8443/"), verify_live._origin_key("https://site.example/"))

        # 3. Unreachable cross-origin redirect target must be withheld BEFORE connecting -> unverified_comparison.
        dead_redir_routes = {
            "/": (200, {"Content-Type": "text/html"}, b"<h1>Live</h1>"),
            "/about": (302, {"Location": "http://127.0.0.1:1/unreachable"}, b""),
        }
        cand_ok_routes = {
            "/": (200, {"Content-Type": "text/html"}, b"<h1>Cand</h1>"),
            "/about": (200, {"Content-Type": "text/html"}, b"<h1>About</h1>"),
        }
        with _StubServer(dead_redir_routes) as live_srv, _StubServer(cand_ok_routes) as cand_srv:
            live_rep = verify_live.inspect_site_url(live_srv.base_url, ["/about"], enforce_same_origin=True)
            cand_rep = verify_live.inspect_site_url(cand_srv.base_url, ["/about"], enforce_same_origin=True)
            self.assertEqual(live_rep["errors"][0]["code"], "cross_origin_redirect")
            self.assertTrue(live_rep["reachable"])
            comp = verify_live.compare_sites(live_rep, cand_rep)
            self.assertEqual(comp["verdict"], "unverified_comparison")
            self.assertEqual(comp["uncomparable_routes"], ["/about"])

        # 4. Asset fallback GET after 405 HEAD must NOT buffer the response body; invalid >63-byte IDNA host emits JSON error.
        bad_idna_host = "\u00e9" * 64 + ".example"
        media_routes = {
            "/": (
                200,
                {"Content-Type": "text/html"},
                f"<!doctype html><script src='https://{bad_idna_host}/bad.js'></script><video src='/clip.mp4'></video>".encode(),
            ),
            "/clip.mp4": (405, {"Content-Type": "video/mp4"}, b"X" * 65536),
        }

        class _Head405Handler(BaseHTTPRequestHandler):
            def do_HEAD(inner_self) -> None:
                if inner_self.path == "/clip.mp4":
                    inner_self.send_response(405)
                    inner_self.end_headers()
                    return
                inner_self.send_response(404)
                inner_self.end_headers()

            def do_GET(inner_self) -> None:
                status, hdrs, body = media_routes.get(inner_self.path, (404, {"Content-Type": "text/html"}, b"404"))
                status_to_send = 200 if inner_self.path == "/clip.mp4" else status
                inner_self.send_response(status_to_send)
                for k, v in hdrs.items():
                    inner_self.send_header(k, v)
                inner_self.send_header("Content-Length", str(len(body)))
                inner_self.end_headers()
                inner_self.wfile.write(body)

            def log_message(inner_self, *args) -> None:
                return

        from http.server import ThreadingHTTPServer as _THS
        import http.client as _hc

        srv = _THS(("127.0.0.1", 0), _Head405Handler)
        t = _server_thread(srv)
        t.start()
        try:
            url = f"http://127.0.0.1:{srv.server_address[1]}"
            orig_read = _hc.HTTPResponse.read
            read_calls: list[tuple[object, ...]] = []

            def _spy_read(resp_self, *args, **kwargs):
                read_calls.append(args)
                return orig_read(resp_self, *args, **kwargs)

            with mock.patch.object(_hc.HTTPResponse, "read", autospec=True, side_effect=_spy_read):
                rep = verify_live.inspect_site_url(url, [])
            self.assertIn("malformed_asset_url", {e["code"] for e in rep["errors"]})
            clip_entries = [a for a in rep["assets"] if a["path"] == "/clip.mp4"]
            self.assertEqual(len(clip_entries), 1)
            self.assertTrue(clip_entries[0]["ok"])
            # Delimited streaming read ran for HTML '/' within Content-Length; zero full-body reads on /clip.mp4 fallback GET.
            self.assertEqual(len(read_calls), 1)
            self.assertEqual(read_calls[0], (len(media_routes["/"][2]),))
            self.assertLessEqual(read_calls[0][0], verify_live.ROUTE_STREAM_CHUNK_BYTES)
        finally:
            srv.shutdown()
            srv.server_close()

        # 5. Multi-origin live assets sharing path '/app.js' via --allow-origin must stay order-independent (ambiguous_asset_paths).
        with (
            _StubServer({"/app.js": (200, {"Content-Type": "application/javascript"}, b"ok"), "/about": (200, {"Content-Type": "text/html"}, b"<script src='/app.js'></script>")}) as custom_srv,
            _StubServer({"/": (200, {"Content-Type": "text/html"}, b"<script src='/app.js'></script>"), "/about": (200, {"Content-Type": "text/html"}, b"<script src='/app.js'></script>"), "/app.js": (200, {"Content-Type": "application/javascript"}, b"ok")}) as cand_srv,
        ):
            live_routes_a = {
                "/": (200, {"Content-Type": "text/html"}, b"<script src='/app.js'></script>"),
                "/app.js": (404, {"Content-Type": "text/html"}, b"404"),
                "/about": (302, {"Location": custom_srv.base_url + "/about"}, b""),
            }
            with _StubServer(live_routes_a) as live_srv:
                rep_live = verify_live.inspect_site_url(
                    live_srv.base_url,
                    ["/about"],
                    allowed_origins=[custom_srv.base_url],
                )
                rep_cand = verify_live.inspect_site_url(cand_srv.base_url, ["/about"])
                comp_multi = verify_live.compare_sites(rep_live, rep_cand)
                self.assertIn("/app.js", comp_multi["ambiguous_asset_paths"])
                self.assertEqual(comp_multi["broken_on_live_ok_on_candidate"], [])

        # 6. Unverified candidate asset redirect must NOT appear in ok_on_live_broken_on_candidate.
        live_ok = {
            "/": (200, {"Content-Type": "text/html"}, b"<script src='/app.js'></script>"),
            "/app.js": (200, {"Content-Type": "application/javascript"}, b"ok"),
        }
        with _StubServer(live_ok) as l_srv:
            cand_redir = {
                "/": (200, {"Content-Type": "text/html"}, b"<script src='/app.js'></script>"),
                "/app.js": (302, {"Location": l_srv.base_url + "/app.js"}, b""),
            }
            with _StubServer(cand_redir) as c_srv:
                l_rep = verify_live.inspect_site_url(l_srv.base_url, [])
                c_rep = verify_live.inspect_site_url(c_srv.base_url, [])
                comp = verify_live.compare_sites(l_rep, c_rep)
                self.assertEqual(comp["verdict"], "unverified_comparison")
                self.assertEqual(comp["uncomparable_assets"], ["/app.js"])
                self.assertEqual(comp["ok_on_live_broken_on_candidate"], [])

    def test_verify_live_round4_srcset_nbsp_descriptors_data_base_fragments_loop_hop_limit_bytes_and_stream(self) -> None:
        # 1. NBSP stays inside URLs while invalid descriptors ('bogus', '(foo, bar)', '600h') are discarded.
        self.assertEqual(
            verify_live._parse_srcset(
                "/hero\u00a0wide.png 1.5x, /missing.png bogus, /bad-paren.png (foo, bar), /h-only.png 600h, /ok.png 2x, /plain.png"
            ),
            ["/hero\u00a0wide.png", "/ok.png", "/plain.png"],
        )

        # 2. <base href="data:..."> is ignored so sibling relative scripts are still discovered;
        #    fragment aliases /icon.svg#a and /icon.svg#b deduplicate before counting assets/ambiguity.
        html_doc = (
            b"<!doctype html><base href='data:text/plain,hello'>"
            b"<script src='missing.js'></script>"
            b"<link rel='icon' href='/icon.svg#a'><link rel='icon' href='/icon.svg#b'>"
        )
        with (
            _StubServer({"/": (200, {"Content-Type": "text/html"}, html_doc), "/icon.svg": (404, {"Content-Type": "text/html"}, b"404"), "/missing.js": (404, {"Content-Type": "text/html"}, b"404")}) as l_srv,
            _StubServer({"/": (200, {"Content-Type": "text/html"}, html_doc), "/icon.svg": (200, {"Content-Type": "image/svg+xml"}, b"<svg/>"), "/missing.js": (200, {"Content-Type": "application/javascript"}, b"ok")}) as c_srv,
        ):
            l_rep = verify_live.inspect_site_url(l_srv.base_url, [])
            c_rep = verify_live.inspect_site_url(c_srv.base_url, [])
            self.assertEqual(l_rep["assets_total_discovered"], 2)
            self.assertEqual(c_rep["assets_total_discovered"], 2)
            comp = verify_live.compare_sites(l_rep, c_rep)
            self.assertEqual(comp["ambiguous_asset_paths"], [])
            self.assertEqual(comp["broken_on_live_ok_on_candidate"], ["/icon.svg", "/missing.js"])

        # 3. Redirect loop '302 Location: /' reports redirect_loop while keeping reachable=True.
        with (
            _StubServer({"/": (302, {"Location": "/"}, b"")}) as loop_srv,
            _StubServer({"/": (200, {"Content-Type": "text/html"}, b"<h1>OK</h1>")}) as ok_srv,
        ):
            loop_rep = verify_live.inspect_site_url(loop_srv.base_url, [])
            self.assertTrue(loop_rep["reachable"])
            self.assertFalse(loop_rep["ok"])
            self.assertEqual([e["code"] for e in loop_rep["errors"]], ["redirect_loop"])
            buf = io.StringIO()
            with redirect_stdout(buf):
                rc = verify_live.main(["--url", loop_srv.base_url, "--compare", ok_srv.base_url, "--json"])
            self.assertEqual(rc, 0)
            self.assertEqual(json.loads(buf.getvalue())["comparison"]["verdict"], "candidate_healthier")

        # 4. Disallowed redirect at MAX_REDIRECT_HOPS classifies as cross_origin_redirect (not too_many_redirects).
        hop_routes = {f"/h{i}": (302, {"Location": f"/h{i + 1}"}, b"") for i in range(verify_live.MAX_REDIRECT_HOPS)}
        hop_routes["/"] = (302, {"Location": "/h1"}, b"")
        hop_routes[f"/h{verify_live.MAX_REDIRECT_HOPS}"] = (302, {"Location": "http://127.0.0.1:1/off"}, b"")
        with (
            _StubServer(hop_routes) as hop_srv,
            _StubServer({"/": (200, {"Content-Type": "text/html"}, b"<h1>OK</h1>")}) as ok_srv,
        ):
            hop_rep = verify_live.inspect_site_url(hop_srv.base_url, [])
            self.assertEqual([e["code"] for e in hop_rep["errors"]], ["cross_origin_redirect"])
            comp_hop = verify_live.compare_sites(hop_rep, verify_live.inspect_site_url(ok_srv.base_url, []))
            self.assertEqual(comp_hop["verdict"], "unverified_comparison")

        # 5. Raw UTF-8 bytes in HTTP Location header stay '%C3%A9' (never double-encoded '%C3%83%C2%A9').
        raw_utf8_srv_routes = {
            "/": (302, {"Location": "/caf\u00e9".encode("utf-8").decode("latin-1")}, b""),
            "/caf%C3%A9": (200, {"Content-Type": "text/html"}, b"<h1>Cafe</h1>"),
        }
        with _StubServer(raw_utf8_srv_routes) as raw_srv:
            raw_rep = verify_live.inspect_site_url(raw_srv.base_url, [])
            self.assertTrue(raw_rep["ok"], raw_rep)
            self.assertTrue(raw_rep["routes"][0]["final_url"].endswith("/caf%C3%A9"))

        # 6. Non-HTML PDF streams sha256/bytes without HTML buffer; oversized HTML truncates and marks incomplete coverage.
        pdf_bytes = b"%PDF-1.4\n" + (b"0" * 50000)
        long_html = b"<!doctype html><html><body>" + (b"<p>hi</p>" * 40) + b"</body></html>"
        with _StubServer(
            {
                "/": (200, {"Content-Type": "text/html"}, long_html),
                "/manual.pdf": (200, {"Content-Type": "application/pdf"}, pdf_bytes),
            }
        ) as stream_srv:
            with mock.patch.object(verify_live, "MAX_HTML_INSPECT_BYTES", 64):
                s_rep = verify_live.inspect_site_url(stream_srv.base_url, ["/manual.pdf"])
            self.assertFalse(s_rep["coverage_complete"])
            self.assertEqual(s_rep["status"], "incomplete")
            self.assertEqual(s_rep["truncated_routes"], ["/"])
            routes_by_name = {r["route"]: r for r in s_rep["routes"]}
            self.assertEqual(routes_by_name["/"]["bytes"], len(long_html))
            self.assertEqual(routes_by_name["/manual.pdf"]["bytes"], len(pdf_bytes))
            self.assertFalse(routes_by_name["/manual.pdf"]["html_truncated"])

    def test_verify_live_round5_truncated_cl_chunk_sniff_encoded_compare_and_long_srcset(self) -> None:
        # 1. Fixed-length Content-Length truncation triggers incomplete_response; valid chunked/close/204 pass.
        raw_responses = {
            "/": b"HTTP/1.1 200 OK\r\nContent-Type: text/html\r\nTransfer-Encoding: chunked\r\n\r\n13\r\n<h1>Chunked OK</h1>\r\n0\r\n\r\n",
            "/exact": b"HTTP/1.1 200 OK\r\nContent-Type: text/plain\r\nContent-Length: 8\r\n\r\nexact-ok",
            "/trunc": b"HTTP/1.1 200 OK\r\nContent-Type: text/html\r\nContent-Length: 100\r\n\r\nhello world!!",
            "/close": b"HTTP/1.1 200 OK\r\nContent-Type: text/plain\r\nConnection: close\r\n\r\nclose-ok",
            "/empty204": b"HTTP/1.1 204 No Content\r\nContent-Length: 100\r\n\r\n",
        }
        raw_sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        raw_sock.bind(("127.0.0.1", 0))
        raw_sock.listen(16)
        raw_port = raw_sock.getsockname()[1]
        stop_evt = threading.Event()

        def _serve_raw() -> None:
            while not stop_evt.is_set():
                try:
                    raw_sock.settimeout(0.1)
                    conn, _ = raw_sock.accept()
                except socket.timeout:
                    continue
                except OSError:
                    break
                with conn:
                    req_buf = b""
                    while b"\r\n\r\n" not in req_buf:
                        data = conn.recv(4096)
                        if not data:
                            break
                        req_buf += data
                    first_line = req_buf.split(b"\r\n", 1)[0].decode("ascii", errors="replace")
                    parts = first_line.split()
                    req_path = parts[1] if len(parts) >= 2 else "/"
                    conn.sendall(raw_responses.get(req_path, b"HTTP/1.1 404 Not Found\r\nContent-Length: 0\r\n\r\n"))

        srv_thread = threading.Thread(target=_serve_raw, daemon=True)
        srv_thread.start()
        try:
            raw_base = f"http://127.0.0.1:{raw_port}"
            trunc_rep = verify_live.inspect_site_url(raw_base, ["/trunc"])
            self.assertTrue(trunc_rep["reachable"])
            self.assertFalse(trunc_rep["ok"])
            self.assertEqual(trunc_rep["status"], "fail")
            self.assertEqual([e["code"] for e in trunc_rep["errors"]], ["incomplete_response"])
            self.assertEqual(trunc_rep["routes"][1]["status"], 200)

            ok_rep = verify_live.inspect_site_url(raw_base, ["/exact", "/close", "/empty204"])
            self.assertEqual(ok_rep["errors"], [])
            self.assertTrue(ok_rep["ok"])
            routes_ok = {r["route"]: r for r in ok_rep["routes"]}
            self.assertTrue(routes_ok["/"]["ok"])
            self.assertTrue(routes_ok["/exact"]["ok"])
            self.assertEqual(routes_ok["/exact"]["bytes"], 8)
            self.assertTrue(routes_ok["/close"]["ok"])
            self.assertEqual(routes_ok["/empty204"]["status"], 204)
        finally:
            stop_evt.set()
            srv_thread.join(timeout=2)
            raw_sock.close()

        # 2. Multi-chunk whitespace+partial-marker HTML sniffing discovers late assets; exceeded sniff limit marks incomplete.
        split_body = (b" " * (verify_live.ROUTE_STREAM_CHUNK_BYTES - 4)) + b"<html><script src='/missing.js'></script></html>"
        with _StubServer(
            {
                "/": (200, {"Content-Type": "text/html"}, b"<h1>Home</h1>"),
                "/split": (200, {"Content-Type": "text/plain"}, split_body),
                "/missing.js": (404, {"Content-Type": "text/html"}, b"404"),
            }
        ) as sniff_srv:
            sniff_rep = verify_live.inspect_site_url(sniff_srv.base_url, ["/split"])
            self.assertFalse(sniff_rep["ok"])
            self.assertEqual([e["code"] for e in sniff_rep["errors"]], ["asset_check_failed"])
            self.assertEqual([a["path"] for a in sniff_rep["assets"]], ["/missing.js"])

        with _StubServer(
            {"/": (200, {"Content-Type": "text/plain"}, b" " * 80 + b"<html></html>")}
        ) as ws_cap_srv:
            with mock.patch.object(verify_live, "MAX_HTML_INSPECT_BYTES", 64):
                cap_rep = verify_live.inspect_site_url(ws_cap_srv.base_url, [])
            self.assertFalse(cap_rep["coverage_complete"])
            self.assertEqual(cap_rep["status"], "incomplete")
            self.assertEqual(cap_rep["truncated_routes"], ["/"])

        # 3. Encoded request_path keys comparison while preserving raw display path and multi-origin ambiguity.
        raw_js_html = (
            "<!doctype html>"
            "<script src='/caf\u00e9.js'></script>"
            "<script src='/caf%C3%A9.js'></script>"
            "<script src='/caf\u00e9.js?v=1'></script>"
        ).encode("utf-8")
        enc_js_html = (
            "<!doctype html>"
            "<script src='/caf%C3%A9.js'></script>"
            "<script src='/caf%C3%A9.js?v=1'></script>"
        ).encode("utf-8")
        with (
            _StubServer(
                {
                    "/": (200, {"Content-Type": "text/html"}, raw_js_html),
                    "/caf%C3%A9.js": (404, {"Content-Type": "text/html"}, b"404"),
                    "/caf%C3%A9.js?v=1": (200, {"Content-Type": "application/javascript"}, b"ok"),
                }
            ) as l_srv,
            _StubServer(
                {
                    "/": (200, {"Content-Type": "text/html"}, enc_js_html),
                    "/caf%C3%A9.js": (200, {"Content-Type": "application/javascript"}, b"ok"),
                    "/caf%C3%A9.js?v=1": (200, {"Content-Type": "application/javascript"}, b"ok"),
                }
            ) as c_srv,
        ):
            l_rep = verify_live.inspect_site_url(l_srv.base_url, [])
            c_rep = verify_live.inspect_site_url(c_srv.base_url, [])
            self.assertEqual(l_rep["assets"][0]["path"], "/caf\u00e9.js")
            self.assertEqual(l_rep["assets"][0]["request_path"], "/caf%C3%A9.js")
            comp = verify_live.compare_sites(l_rep, c_rep)
            self.assertEqual(comp["broken_on_live_ok_on_candidate"], ["/caf%C3%A9.js"])

        with (
            _StubServer(
                {
                    "/caf%C3%A9.js": (200, {"Content-Type": "application/javascript"}, b"ok"),
                    "/about": (200, {"Content-Type": "text/html"}, b"<!doctype html><script src='/caf%C3%A9.js'></script>"),
                }
            ) as custom_srv,
            _StubServer(
                {
                    "/": (200, {"Content-Type": "text/html"}, b"<!doctype html><script src='/caf%C3%A9.js'></script>"),
                    "/about": (200, {"Content-Type": "text/html"}, b"<h1>About</h1>"),
                    "/caf%C3%A9.js": (200, {"Content-Type": "application/javascript"}, b"ok"),
                }
            ) as cand_srv,
            _StubServer(
                {
                    "/": (200, {"Content-Type": "text/html"}, raw_js_html),
                    "/caf%C3%A9.js": (404, {"Content-Type": "text/html"}, b"404"),
                    "/caf%C3%A9.js?v=1": (200, {"Content-Type": "application/javascript"}, b"ok"),
                    "/about": (302, {"Location": custom_srv.base_url + "/about"}, b""),
                }
            ) as live_srv,
        ):
            live_multi = verify_live.inspect_site_url(live_srv.base_url, ["/about"], allowed_origins=[custom_srv.base_url])
            cand_multi = verify_live.inspect_site_url(cand_srv.base_url, ["/about"])
            comp_ambig = verify_live.compare_sites(live_multi, cand_multi)
            self.assertIn("/caf%C3%A9.js", comp_ambig["ambiguous_asset_paths"])
            self.assertEqual(comp_ambig["broken_on_live_ok_on_candidate"], [])

        # 4. 4301-digit srcset width/height and overflowing density descriptors do not raise ValueError.
        self.assertEqual(
            verify_live._parse_srcset(
                f"/w.png {'9' * 4301}w, /h.png 100w {'9' * 4301}h, /zero.png {'0' * 4301}w, /inf.png 1e500x, /ok.png 2x"
            ),
            ["/w.png", "/h.png", "/ok.png"],
        )

    def test_verify_live_round6_combined_cl_preserved_status_distinct_casing_ws_text_and_srcset_parens(self) -> None:
        # 1. Combined/conflicting Content-Length headers and 404 truncated bodies preserve status and reachable=True.
        raw_responses = {
            "/": b"HTTP/1.1 200 OK\r\nContent-Type: text/html\r\nContent-Length: 13\r\n\r\n<h1>Home</h1>",
            "/dup-trunc": b"HTTP/1.1 200 OK\r\nContent-Type: text/html\r\nContent-Length: 8, 8\r\n\r\nhello",
            "/dup-ok": b"HTTP/1.1 200 OK\r\nContent-Type: text/html\r\nContent-Length: 8, 8\r\n\r\n12345678",
            "/conflict": b"HTTP/1.1 200 OK\r\nContent-Type: text/html\r\nContent-Length: 8, 10\r\n\r\n12345678",
            "/bad404": b"HTTP/1.1 404 Not Found\r\nContent-Type: text/html\r\nContent-Length: 100\r\n\r\nshort",
        }

        raw_sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        raw_sock.bind(("127.0.0.1", 0))
        raw_sock.listen(16)
        raw_port = raw_sock.getsockname()[1]
        stop_evt = threading.Event()

        def _serve_raw() -> None:
            while not stop_evt.is_set():
                try:
                    raw_sock.settimeout(0.1)
                    conn, _ = raw_sock.accept()
                except socket.timeout:
                    continue
                except OSError:
                    break
                with conn:
                    req_buf = b""
                    while b"\r\n\r\n" not in req_buf:
                        data = conn.recv(4096)
                        if not data:
                            break
                        req_buf += data
                    first_line = req_buf.split(b"\r\n", 1)[0].decode("ascii", errors="replace")
                    parts = first_line.split()
                    req_path = parts[1] if len(parts) >= 2 else "/"
                    conn.sendall(raw_responses.get(req_path, b"HTTP/1.1 404 Not Found\r\nContent-Length: 0\r\n\r\n"))

        srv_thread = threading.Thread(target=_serve_raw, daemon=True)
        srv_thread.start()
        try:
            raw_base = f"http://127.0.0.1:{raw_port}"
            dup_ok_rep = verify_live.inspect_site_url(raw_base, ["/dup-ok"])
            self.assertTrue(dup_ok_rep["ok"], dup_ok_rep)

            dup_trunc_rep = verify_live.inspect_site_url(raw_base, ["/dup-trunc"])
            self.assertTrue(dup_trunc_rep["reachable"])
            self.assertEqual([e["code"] for e in dup_trunc_rep["errors"]], ["incomplete_response"])
            self.assertEqual(dup_trunc_rep["routes"][1]["status"], 200)

            conf_rep = verify_live.inspect_site_url(raw_base, ["/conflict"])
            self.assertTrue(conf_rep["reachable"])
            self.assertEqual([e["code"] for e in conf_rep["errors"]], ["incomplete_response"])
            self.assertEqual(conf_rep["routes"][1]["status"], 200)

            with _StubServer({"/": (200, {"Content-Type": "text/html"}, b"<h1>Home</h1>"), "/bad404": (200, {"Content-Type": "text/html"}, b"<h1>Fixed</h1>")}) as ok_cand:
                bad404_rep = verify_live.inspect_site_url(raw_base, ["/bad404"])
                self.assertTrue(bad404_rep["reachable"])
                self.assertEqual([e["code"] for e in bad404_rep["errors"]], ["route_http_error", "incomplete_response"])
                self.assertEqual(bad404_rep["routes"][1]["status"], 404)
                buf = io.StringIO()
                with redirect_stdout(buf):
                    rc = verify_live.main(["--url", raw_base, "--compare", ok_cand.base_url, "--routes", "/bad404", "--json"])
                self.assertEqual(rc, 0)
                payload = json.loads(buf.getvalue())
                self.assertTrue(payload["reachable_both"])
                self.assertEqual(payload["comparison"]["verdict"], "candidate_healthier")
        finally:
            stop_evt.set()
            srv_thread.join(timeout=2)
            raw_sock.close()

        # 2. Pure whitespace text/plain exceeding MAX_HTML_INSPECT_BYTES is NOT marked html_truncated unless HTML follows.
        with _StubServer({"/": (200, {"Content-Type": "text/plain"}, b" " * 80)}) as ws_only_srv:
            with mock.patch.object(verify_live, "MAX_HTML_INSPECT_BYTES", 64):
                ws_rep = verify_live.inspect_site_url(ws_only_srv.base_url, [])
            self.assertTrue(ws_rep["ok"])
            self.assertEqual(ws_rep["status"], "pass")
            self.assertTrue(ws_rep["coverage_complete"])
            self.assertEqual(ws_rep["truncated_routes"], [])
            self.assertFalse(ws_rep["routes"][0]["html_truncated"])

        # 3. Percent-escape casing in query (%2f vs %2F) stays distinct during asset discovery & comparison.
        with _StubServer(
            {
                "/": (
                    200,
                    {"Content-Type": "text/html"},
                    b"<!doctype html><script src='/app.js?key=%2f'></script><script src='/app.js?key=%2F'></script>",
                ),
                "/app.js?key=%2f": (200, {"Content-Type": "application/javascript"}, b"ok"),
                "/app.js?key=%2F": (404, {"Content-Type": "text/html"}, b"404"),
            }
        ) as case_srv:
            case_rep = verify_live.inspect_site_url(case_srv.base_url, [])
            self.assertFalse(case_rep["ok"])
            self.assertEqual([a["path"] for a in case_rep["assets"]], ["/app.js?key=%2f", "/app.js?key=%2F"])
            self.assertEqual([e["asset"] for e in case_rep["errors"]], ["/app.js?key=%2F"])

        # 4. Non-nesting parenthesis state in verify_live._parse_srcset resumes parsing after invalid descriptor.
        self.assertEqual(
            verify_live._parse_srcset("bad.png ((x), /missing.png 2x"),
            ["/missing.png"],
        )

    def test_verify_live_round7_delimited_dup_cl_identity_te_and_check_based_ranking(self) -> None:
        # 1. Validated duplicate Content-Length delimits read immediately even when server withholds EOF;
        #    Transfer-Encoding: identity still enforces Content-Length; unsupported TE fails incomplete_response.
        hold_open = threading.Event()
        responses = {
            "/": b"HTTP/1.1 200 OK\r\nContent-Type: text/html\r\nContent-Length: 13\r\n\r\n<h1>Home</h1>",
            "/dup-hold": b"HTTP/1.1 200 OK\r\nContent-Type: text/plain\r\nContent-Length: 5, 5\r\n\r\nhello",
            "/id-trunc": b"HTTP/1.1 200 OK\r\nContent-Type: text/plain\r\nTransfer-Encoding: identity\r\nContent-Length: 2\r\n\r\nh",
            "/id-ok": b"HTTP/1.1 200 OK\r\nContent-Type: text/plain\r\nTransfer-Encoding: identity\r\nContent-Length: 2\r\n\r\nhi",
            "/gzip-te": b"HTTP/1.1 200 OK\r\nContent-Type: text/plain\r\nTransfer-Encoding: gzip\r\nContent-Length: 2\r\n\r\nhi",
        }
        raw_sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        raw_sock.bind(("127.0.0.1", 0))
        raw_sock.listen(16)
        raw_port = raw_sock.getsockname()[1]
        stop_evt = threading.Event()

        def _handle_conn(conn: socket.socket) -> None:
            with conn:
                req_buf = b""
                while b"\r\n\r\n" not in req_buf:
                    data = conn.recv(4096)
                    if not data:
                        break
                    req_buf += data
                first_line = req_buf.split(b"\r\n", 1)[0].decode("ascii", errors="replace")
                parts = first_line.split()
                req_path = parts[1] if len(parts) >= 2 else "/"
                conn.sendall(responses.get(req_path, b"HTTP/1.1 404 Not Found\r\nContent-Length: 0\r\n\r\n"))
                if req_path == "/dup-hold":
                    hold_open.wait(timeout=30.0)

        def _serve_raw() -> None:
            while not stop_evt.is_set():
                try:
                    raw_sock.settimeout(0.1)
                    conn, _ = raw_sock.accept()
                except socket.timeout:
                    continue
                except OSError:
                    break
                threading.Thread(target=_handle_conn, args=(conn,), daemon=True).start()

        srv_thread = threading.Thread(target=_serve_raw, daemon=True)
        srv_thread.start()
        try:
            raw_base = f"http://127.0.0.1:{raw_port}"
            dup_hold_rep = verify_live.inspect_site_url(raw_base, ["/dup-hold", "/id-ok"], timeout=2.0)
            self.assertTrue(dup_hold_rep["ok"], dup_hold_rep)
            self.assertEqual({r["route"]: r["bytes"] for r in dup_hold_rep["routes"]}, {"/": 13, "/dup-hold": 5, "/id-ok": 2})

            id_trunc_rep = verify_live.inspect_site_url(raw_base, ["/id-trunc"], timeout=2.0)
            self.assertTrue(id_trunc_rep["reachable"])
            self.assertEqual([e["code"] for e in id_trunc_rep["errors"]], ["incomplete_response"])
            self.assertEqual(id_trunc_rep["routes"][1]["status"], 200)

            gzip_te_rep = verify_live.inspect_site_url(raw_base, ["/gzip-te"], timeout=2.0)
            self.assertTrue(gzip_te_rep["reachable"])
            self.assertEqual([e["code"] for e in gzip_te_rep["errors"]], ["incomplete_response"])
            self.assertEqual(gzip_te_rep["routes"][1]["status"], 200)
        finally:
            hold_open.set()
            stop_evt.set()
            srv_thread.join(timeout=2)
            raw_sock.close()

        # 2. compare_sites ranks versions by failed route/asset checks rather than duplicate diagnostic count.
        live_dup_diags = {
            "url": "https://live.example",
            "coverage_complete": True,
            "routes": [
                {"route": "/", "ok": False, "status": 404},
                {"route": "/about", "ok": False, "status": 404},
            ],
            "assets": [],
            "errors": [
                {"code": "route_http_error", "route": "/"},
                {"code": "incomplete_response", "route": "/"},
                {"code": "route_http_error", "route": "/about"},
                {"code": "incomplete_response", "route": "/about"},
            ],
        }
        cand_extra_broken_asset = {
            "url": "https://cand.example",
            "coverage_complete": True,
            "routes": [
                {"route": "/", "ok": False, "status": 404},
                {"route": "/about", "ok": False, "status": 404},
            ],
            "assets": [{"path": "/app.js", "ok": False}],
            "errors": [
                {"code": "route_http_error", "route": "/"},
                {"code": "route_http_error", "route": "/about"},
                {"code": "asset_check_failed", "asset": "/app.js"},
            ],
        }
        self.assertEqual(verify_live.compare_sites(live_dup_diags, cand_extra_broken_asset)["verdict"], "live_healthier")

        cand_equal_failures = {
            "url": "https://cand.example",
            "coverage_complete": True,
            "routes": [
                {"route": "/", "ok": False, "status": 404},
                {"route": "/about", "ok": False, "status": 404},
            ],
            "assets": [],
            "errors": [
                {"code": "route_http_error", "route": "/"},
                {"code": "route_http_error", "route": "/about"},
            ],
        }
        self.assertEqual(verify_live.compare_sites(live_dup_diags, cand_equal_failures)["verdict"], "both_degraded")

        live_two_broken_assets = {
            "url": "https://live.example",
            "coverage_complete": True,
            "routes": [{"route": "/", "ok": False, "status": 404}],
            "assets": [{"path": "/a.js", "ok": False}, {"path": "/b.js", "ok": False}],
            "errors": [
                {"code": "route_http_error", "route": "/"},
                {"code": "asset_check_failed", "asset": "/a.js"},
                {"code": "asset_check_failed", "asset": "/b.js"},
            ],
        }
        cand_one_broken_asset = {
            "url": "https://cand.example",
            "coverage_complete": True,
            "routes": [{"route": "/", "ok": False, "status": 404}],
            "assets": [{"path": "/a.js", "ok": True}, {"path": "/b.js", "ok": False}],
            "errors": [
                {"code": "route_http_error", "route": "/"},
                {"code": "asset_check_failed", "asset": "/b.js"},
            ],
        }
        self.assertEqual(verify_live.compare_sites(live_two_broken_assets, cand_one_broken_asset)["verdict"], "candidate_healthier")

    def test_verify_live_round8_transfer_encoding_and_deduped_malformed_ranking(self) -> None:
        def _chunked(body: bytes) -> bytes:
            return f"{len(body):x}\r\n".encode("ascii") + body + b"\r\n0\r\n\r\n"

        space_body = b"<!doctype html><title>Chunked OWS</title><script src='/app.js'></script>"
        tab_body = b"<!doctype html><title>Chunked Tab</title><script src='/app.js'></script>"
        chunked_hello = _chunked(b"hello")
        responses = {
            "/": b"HTTP/1.1 200 OK\r\nContent-Type: text/html\r\nTransfer-Encoding: chunked \r\n\r\n" + _chunked(space_body),
            "/ows-tab": b"HTTP/1.1 200 OK\r\nContent-Type: text/html\r\nTransfer-Encoding: chunked\t\r\n\r\n" + _chunked(tab_body),
            "/app.js": b"HTTP/1.1 200 OK\r\nContent-Type: application/javascript\r\nContent-Length: 14\r\n\r\nconsole.log(1)",
            "/dup-te-lines": (
                b"HTTP/1.1 200 OK\r\nContent-Type: text/plain\r\n"
                b"Transfer-Encoding: chunked\r\nTransfer-Encoding: chunked\r\n\r\n" + chunked_hello
            ),
            "/dup-te-comma": b"HTTP/1.1 200 OK\r\nContent-Type: text/plain\r\nTransfer-Encoding: chunked, chunked\r\n\r\n" + chunked_hello,
            "/gzip-chunked-te": b"HTTP/1.1 200 OK\r\nContent-Type: text/plain\r\nTransfer-Encoding: gzip, chunked\r\n\r\n" + chunked_hello,
            "/empty-te": b"HTTP/1.1 200 OK\r\nContent-Type: text/plain\r\nTransfer-Encoding: \r\nContent-Length: 5\r\n\r\nhello",
        }
        raw_sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        raw_sock.bind(("127.0.0.1", 0))
        raw_sock.listen(16)
        raw_port = raw_sock.getsockname()[1]
        stop_evt = threading.Event()

        def _handle_conn(conn: socket.socket) -> None:
            with conn:
                req_buf = b""
                while b"\r\n\r\n" not in req_buf:
                    data = conn.recv(4096)
                    if not data:
                        break
                    req_buf += data
                first_line = req_buf.split(b"\r\n", 1)[0].decode("ascii", errors="replace")
                parts = first_line.split()
                req_path = parts[1] if len(parts) >= 2 else "/"
                conn.sendall(responses.get(req_path, b"HTTP/1.1 404 Not Found\r\nContent-Length: 0\r\n\r\n"))

        def _serve_raw() -> None:
            while not stop_evt.is_set():
                try:
                    raw_sock.settimeout(0.1)
                    conn, _ = raw_sock.accept()
                except socket.timeout:
                    continue
                except OSError:
                    break
                threading.Thread(target=_handle_conn, args=(conn,), daemon=True).start()

        srv_thread = threading.Thread(target=_serve_raw, daemon=True)
        srv_thread.start()
        try:
            raw_base = f"http://127.0.0.1:{raw_port}"
            ows_rep = verify_live.inspect_site_url(raw_base, ["/ows-tab"], timeout=2.0)
            self.assertTrue(ows_rep["ok"], ows_rep)
            self.assertEqual(ows_rep["status"], "pass")
            self.assertEqual(ows_rep["routes"][0]["bytes"], len(space_body))
            self.assertEqual(ows_rep["routes"][0]["sha256"], hashlib.sha256(space_body).hexdigest()[:12])
            self.assertEqual(ows_rep["routes"][0]["title"], "Chunked OWS")
            self.assertEqual(ows_rep["routes"][1]["bytes"], len(tab_body))
            self.assertEqual(ows_rep["routes"][1]["sha256"], hashlib.sha256(tab_body).hexdigest()[:12])
            self.assertEqual(ows_rep["routes"][1]["title"], "Chunked Tab")
            self.assertEqual([(a["path"], a["ok"]) for a in ows_rep["assets"]], [("/app.js", True)])

            for bad_te_route in ("/dup-te-lines", "/dup-te-comma", "/gzip-chunked-te", "/empty-te"):
                bad_rep = verify_live.inspect_site_url(raw_base, [bad_te_route], timeout=2.0)
                self.assertTrue(bad_rep["reachable"], bad_te_route)
                self.assertEqual([e["code"] for e in bad_rep["errors"]], ["incomplete_response"], bad_te_route)
                self.assertEqual(bad_rep["routes"][1]["status"], 200, bad_te_route)
        finally:
            stop_evt.set()
            srv_thread.join(timeout=2)
            raw_sock.close()

        # 2. Repeated identical malformed_asset_url entries in the same document count once in compare_sites ranking.
        live_dup_malformed = {
            "/": (
                200,
                {"Content-Type": "text/html"},
                b"<!doctype html><img src='http://[::1'><img src='http://[::1'><img src='http://[::1'><script src='/ok.js'></script>",
            ),
            "/ok.js": (200, {"Content-Type": "application/javascript"}, b"console.log(1)"),
        }
        cand_added_404 = {
            "/": (
                200,
                {"Content-Type": "text/html"},
                b"<!doctype html><img src='http://[::1'><script src='/ok.js'></script><script src='/missing.js'></script>",
            ),
            "/ok.js": (200, {"Content-Type": "application/javascript"}, b"console.log(1)"),
            "/missing.js": (404, {"Content-Type": "text/html"}, b"404"),
        }
        cand_same_distinct_malformed = {
            "/": (
                200,
                {"Content-Type": "text/html"},
                b"<!doctype html><img src='http://[::1'><script src='/ok.js'></script>",
            ),
            "/ok.js": (200, {"Content-Type": "application/javascript"}, b"console.log(1)"),
        }
        live_two_distinct = {
            "/": (200, {"Content-Type": "text/html"}, b"<!doctype html><img src='http://[::1'><img src='http://[::2'>"),
        }
        live_two_routes = {
            "/": (200, {"Content-Type": "text/html"}, b"<!doctype html><img src='http://[::1'>"),
            "/about": (200, {"Content-Type": "text/html"}, b"<!doctype html><img src='http://[::1'>"),
        }
        cand_one_route_fixed = {
            "/": (200, {"Content-Type": "text/html"}, b"<!doctype html><img src='http://[::1'>"),
            "/about": (200, {"Content-Type": "text/html"}, b"<h1>About</h1>"),
        }
        with (
            _StubServer(live_dup_malformed) as l1,
            _StubServer(cand_added_404) as c1,
            _StubServer(cand_same_distinct_malformed) as c2,
            _StubServer(live_two_distinct) as l2,
            _StubServer(live_two_routes) as l3,
            _StubServer(cand_one_route_fixed) as c3,
        ):
            l1_rep = verify_live.inspect_site_url(l1.base_url, [])
            c1_rep = verify_live.inspect_site_url(c1.base_url, [])
            c2_rep = verify_live.inspect_site_url(c2.base_url, [])
            self.assertEqual(len(l1_rep["errors"]), 3)
            self.assertEqual(verify_live.compare_sites(l1_rep, c1_rep)["verdict"], "live_healthier")
            self.assertEqual(verify_live.compare_sites(l1_rep, c2_rep)["verdict"], "both_degraded")

            l2_rep = verify_live.inspect_site_url(l2.base_url, [])
            self.assertEqual(verify_live.compare_sites(l2_rep, c2_rep)["verdict"], "candidate_healthier")

            l3_rep = verify_live.inspect_site_url(l3.base_url, ["/about"])
            c3_rep = verify_live.inspect_site_url(c3.base_url, ["/about"])
            self.assertEqual(verify_live.compare_sites(l3_rep, c3_rep)["verdict"], "candidate_healthier")

    def test_verify_live_round9_base_role_chunked_crlf_and_http10_te(self) -> None:
        # 1. Malformed <base href> and malformed asset URL with identical raw string stay distinct roles.
        live_base_and_asset = {
            "/": (
                200,
                {"Content-Type": "text/html"},
                b"<!doctype html><base href='http://[::1'><script src='http://[::1'></script>",
            ),
        }
        cand_fixed_base_kept_asset = {
            "/": (
                200,
                {"Content-Type": "text/html"},
                b"<!doctype html><script src='http://[::1'></script><script src='http://[::1'></script>",
            ),
        }
        with _StubServer(live_base_and_asset) as lb, _StubServer(cand_fixed_base_kept_asset) as cb:
            lb_rep = verify_live.inspect_site_url(lb.base_url, [])
            cb_rep = verify_live.inspect_site_url(cb.base_url, [])
            self.assertEqual(len(lb_rep["errors"]), 2)
            self.assertEqual(len(cb_rep["errors"]), 2)
            self.assertEqual({e.get("role") for e in lb_rep["errors"]}, {"base", "asset"})
            # Live has 2 distinct malformed errors (base + asset); candidate has 1 distinct asset error.
            self.assertEqual(verify_live.compare_sites(lb_rep, cb_rep)["verdict"], "candidate_healthier")

        # 2. Chunked framing requires final CRLF after 0-chunk and rejects Transfer-Encoding on HTTP/1.0.
        root_body = b"<h1>H</h1>"
        responses = {
            "/": (
                f"HTTP/1.1 200 OK\r\nContent-Type: text/html\r\nContent-Length: {len(root_body)}\r\n\r\n".encode("ascii")
                + root_body
            ),
            "/missing-crlf-ows": (
                b"HTTP/1.1 200 OK\r\nContent-Type: text/plain\r\nTransfer-Encoding: chunked \r\n\r\n"
                b"5\r\nhello\r\n0\r\n"
            ),
            "/missing-crlf": (
                b"HTTP/1.1 200 OK\r\nContent-Type: text/plain\r\nTransfer-Encoding: chunked\r\n\r\n"
                b"5\r\nhello\r\n0\r\n"
            ),
            "/trailer-ok": (
                b"HTTP/1.1 200 OK\r\nContent-Type: text/plain\r\nTransfer-Encoding: chunked \r\n\r\n"
                b"5\r\nhello\r\n0\r\nX-Trailer: ok\r\n\r\n"
            ),
            "/http10-te": (
                b"HTTP/1.0 200 OK\r\nContent-Type: text/plain\r\nTransfer-Encoding: chunked \r\n\r\n"
                b"5\r\nhello\r\n0\r\n\r\n"
            ),
            "/http10-cl-ok": b"HTTP/1.0 200 OK\r\nContent-Type: text/plain\r\nContent-Length: 5\r\n\r\nhello",
        }
        raw_sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        raw_sock.bind(("127.0.0.1", 0))
        raw_sock.listen(16)
        raw_port = raw_sock.getsockname()[1]
        stop_evt = threading.Event()

        def _handle_conn(conn: socket.socket) -> None:
            with conn:
                req_buf = b""
                while b"\r\n\r\n" not in req_buf:
                    data = conn.recv(4096)
                    if not data:
                        break
                    req_buf += data
                first_line = req_buf.split(b"\r\n", 1)[0].decode("ascii", errors="replace")
                parts = first_line.split()
                req_path = parts[1] if len(parts) >= 2 else "/"
                conn.sendall(responses.get(req_path, b"HTTP/1.1 404 Not Found\r\nContent-Length: 0\r\n\r\n"))

        def _serve_raw() -> None:
            while not stop_evt.is_set():
                try:
                    raw_sock.settimeout(0.1)
                    conn, _ = raw_sock.accept()
                except socket.timeout:
                    continue
                except OSError:
                    break
                threading.Thread(target=_handle_conn, args=(conn,), daemon=True).start()

        srv_thread = threading.Thread(target=_serve_raw, daemon=True)
        srv_thread.start()
        try:
            raw_base = f"http://127.0.0.1:{raw_port}"
            with mock.patch.dict(os.environ, {"http_proxy": "http://127.0.0.1:1"}):
                for trunc_route in ("/missing-crlf-ows", "/missing-crlf", "/http10-te"):
                    trunc_rep = verify_live.inspect_site_url(raw_base, [trunc_route], timeout=2.0)
                    self.assertTrue(trunc_rep["reachable"], trunc_route)
                    self.assertEqual([e["code"] for e in trunc_rep["errors"]], ["incomplete_response"], trunc_route)
                    self.assertEqual(trunc_rep["routes"][1]["status"], 200, trunc_route)

                ok_rep = verify_live.inspect_site_url(raw_base, ["/trailer-ok", "/http10-cl-ok"], timeout=2.0)
                self.assertTrue(ok_rep["ok"], ok_rep)
                self.assertEqual(
                    {r["route"]: r["bytes"] for r in ok_rep["routes"]},
                    {"/": len(root_body), "/trailer-ok": 5, "/http10-cl-ok": 5},
                )
        finally:
            stop_evt.set()
            srv_thread.join(timeout=2)
            raw_sock.close()


if __name__ == "__main__":
    unittest.main()
