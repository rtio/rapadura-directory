#!/usr/bin/env python3
"""Validate Rapadura `_redirects` rules locally, probe live redirects, and verify custom-domain DNS/TLS."""

from __future__ import annotations

import argparse
from dataclasses import dataclass, field
import http.client
import ipaddress
import json
import os
from pathlib import Path
import posixpath
import re
import shlex
import shutil
import socket
import ssl
import subprocess
import sys
import urllib.error
import urllib.request
from urllib.parse import quote, urljoin, urlsplit, urlunsplit

DEFAULT_TIMEOUT_SECONDS = 10.0
MAX_REDIRECT_HOPS = 5
DIG_STATUS_RE = re.compile(r"status:\s*([A-Z]+)")
DIG_TXT_ANSWER_RE = re.compile(r"^\S+\s+\d+\s+(?:IN\s+)?TXT\s+(.+)$", re.IGNORECASE)
NSLOOKUP_ERROR_LINE_RE = re.compile(
    r"^\s*(?:"
    r"\*{2,3}\s+.*?(?:can't find .*?:\s*(?:SERVFAIL|REFUSED|FORMERR|NOTIMP|SERVER FAILED|QUERY REFUSED)|timed[\s-]out)"
    r"|;;\s*(?:connection timed out|no servers could be reached|timed out|got\s+(?:SERVFAIL|REFUSED|FORMERR|NOTIMP)\s+reply\b|communications error\b.*timed out\b)"
    r"|DNS request timed out\b"
    r"|timed out\b"
    r"|no servers could be reached\b"
    r"|server can't find .*?:\s*(?:SERVFAIL|REFUSED|FORMERR|NOTIMP)\b"
    r")",
    re.IGNORECASE,
)

STATIC_ASSET_EXTENSIONS = {
    ".css",
    ".js",
    ".mjs",
    ".map",
    ".wasm",
    ".webmanifest",
    ".png",
    ".jpg",
    ".jpeg",
    ".gif",
    ".svg",
    ".webp",
    ".avif",
    ".ico",
    ".woff",
    ".woff2",
    ".ttf",
    ".otf",
    ".mp4",
    ".webm",
    ".pdf",
    ".json",
    ".xml",
    ".txt",
}


@dataclass
class Issue:
    code: str
    message: str
    line: int | None = None

    def to_dict(self) -> dict[str, object]:
        out: dict[str, object] = {"code": self.code, "message": self.message}
        if self.line is not None:
            out["line"] = self.line
        return out


@dataclass
class RedirectRule:
    line: int
    source: str
    target: str
    status: int
    is_spa_fallback: bool = False

    def to_dict(self) -> dict[str, object]:
        return {
            "line": self.line,
            "source": self.source,
            "target": self.target,
            "status": self.status,
            "is_spa_fallback": self.is_spa_fallback,
        }


@dataclass
class RedirectValidation:
    rules: list[RedirectRule] = field(default_factory=list)
    errors: list[Issue] = field(default_factory=list)
    warnings: list[Issue] = field(default_factory=list)
    has_spa_fallback: bool = False


class _NoRedirectHandler(urllib.request.HTTPRedirectHandler):
    def http_error_302(self, req, fp, code, msg, headers):
        return fp

    http_error_300 = http_error_301 = http_error_303 = http_error_307 = http_error_308 = http_error_302


def _build_no_redirect_opener() -> urllib.request.OpenerDirector:
    return urllib.request.build_opener(_NoRedirectHandler())


def _encode_netloc(netloc: str) -> str:
    if not netloc:
        return ""
    userinfo, sep, hostport = netloc.rpartition("@")
    if hostport.startswith("["):
        host, close_bracket, rest = hostport.partition("]")
        encoded_hostport = f"{host.lower()}{close_bracket}{rest}"
    else:
        host, colon, port = hostport.partition(":")
        try:
            host.encode("ascii")
            encoded_host = host.lower()
        except UnicodeEncodeError:
            try:
                encoded_host = host.encode("idna").decode("ascii").lower()
            except UnicodeError as exc:
                raise ValueError(f"Invalid hostname {host!r}: {exc}") from exc
        encoded_hostport = f"{encoded_host}{colon}{port}"
    return f"{userinfo}{sep}{encoded_hostport}" if sep else encoded_hostport


def _encode_request_url(url: str) -> str:
    parts = urlsplit(url)
    path = quote(parts.path, safe="/:@!$&'()*+,;=-._~%")
    query = quote(parts.query, safe="/?:@!$&'()*+,;=-._~%")
    netloc = _encode_netloc(parts.netloc) if parts.netloc else ""
    return urlunsplit((parts.scheme, netloc, path, query, ""))


def _walk_site_exact_files(site_dir: Path) -> set[str]:
    exact: set[str] = set()

    def _raise_walk_error(exc: OSError) -> None:
        raise exc

    for dirpath, _, filenames in os.walk(site_dir, topdown=True, followlinks=False, onerror=_raise_walk_error):
        dp = Path(dirpath)
        rel_dir = "" if dp == site_dir else dp.relative_to(site_dir).as_posix()
        for fname in filenames:
            fp = dp / fname
            if fp.is_symlink():
                continue
            exact.add(f"{rel_dir}/{fname}" if rel_dir else fname)
    return exact


def _local_target_exists(target: str, exact_files: set[str]) -> bool:
    parts = urlsplit(target)
    path_only = parts.path
    if not path_only or path_only == "/":
        return "index.html" in exact_files
    rel = path_only.strip("/")
    if path_only.endswith("/"):
        return f"{rel}/index.html" in exact_files
    candidates = [rel, f"{rel}/index.html"]
    if not rel.endswith(".html"):
        candidates.append(f"{rel}.html")
    return any(c in exact_files for c in candidates)


def validate_redirects_file(redirects_path: Path, site_dir: Path | None = None) -> RedirectValidation:
    res = RedirectValidation()
    try:
        if not redirects_path.is_file():
            res.errors.append(Issue(code="missing_redirects_file", message=f"Redirects file not found: {redirects_path}"))
            return res
        text = redirects_path.read_text(encoding="utf-8", errors="replace")
    except OSError as exc:
        res.errors.append(Issue(code="unreadable_redirects_file", message=f"Could not read redirects file {redirects_path}: {exc}"))
        return res
    seen_sources: dict[str, int] = {}
    local_edges: dict[str, tuple[str, int]] = {}
    spa_count = 0

    for lineno, raw_line in enumerate(text.splitlines(), start=1):
        stripped = raw_line.strip()
        if not stripped or stripped.startswith("#"):
            continue
        parts = stripped.split()
        if len(parts) not in (2, 3):
            res.errors.append(
                Issue(
                    code="invalid_redirect_syntax",
                    line=lineno,
                    message=f"Expected 'source target [301|302]' (got {len(parts)} fields)",
                )
            )
            continue

        source, target = parts[0], parts[1]
        status_str = parts[2] if len(parts) == 3 else "302"

        if source == "/*":
            spa_count += 1
            if parts != ["/*", "/index.html", "200"]:
                res.errors.append(
                    Issue(
                        code="invalid_spa_fallback",
                        line=lineno,
                        message="SPA wildcard rule must be exact: '/* /index.html 200'",
                    )
                )
                continue
            if spa_count > 1:
                res.errors.append(
                    Issue(
                        code="duplicate_spa_fallback",
                        line=lineno,
                        message="SPA fallback '/* /index.html 200' may appear at most once",
                    )
                )
                continue
            res.has_spa_fallback = True
            res.rules.append(RedirectRule(line=lineno, source=source, target=target, status=200, is_spa_fallback=True))
            continue

        if "*" in source:
            res.errors.append(
                Issue(
                    code="wildcard_not_supported",
                    line=lineno,
                    message=f"Wildcards are unsupported outside '/* /index.html 200' (got {source!r})",
                )
            )
            continue

        if status_str not in ("301", "302"):
            res.errors.append(
                Issue(
                    code="invalid_redirect_status",
                    line=lineno,
                    message=f"Redirect status must be 301 or 302 (got {status_str!r})",
                )
            )
            continue

        if not source.startswith("/"):
            res.errors.append(
                Issue(
                    code="invalid_redirect_source",
                    line=lineno,
                    message=f"Redirect source must start with '/' (got {source!r})",
                )
            )
            continue

        if source == "/_redirects":
            res.errors.append(
                Issue(
                    code="reserved_redirect_source",
                    line=lineno,
                    message="Source '/_redirects' is reserved and cannot be redirected",
                )
            )
            continue

        if not (target.startswith("/") or target.startswith("http://") or target.startswith("https://")):
            res.errors.append(
                Issue(
                    code="invalid_redirect_target",
                    line=lineno,
                    message=f"Redirect target must start with '/', 'http://', or 'https://' (got {target!r})",
                )
            )
            continue

        if target.startswith("//"):
            res.errors.append(
                Issue(
                    code="invalid_redirect_target",
                    line=lineno,
                    message=(
                        f"Protocol-relative redirect target {target!r} is unsupported; "
                        "use a local '/path' or explicit 'https://...' URL"
                    ),
                )
            )
            continue

        try:
            parsed_target = urlsplit(target)
        except ValueError as exc:
            res.errors.append(
                Issue(
                    code="invalid_redirect_target",
                    line=lineno,
                    message=f"Malformed redirect target {target!r}: {exc}",
                )
            )
            continue
        if target.startswith(("http://", "https://")) and not parsed_target.netloc:
            res.errors.append(
                Issue(
                    code="invalid_redirect_target",
                    line=lineno,
                    message=f"External redirect target missing host: {target!r}",
                )
            )
            continue

        if source in seen_sources:
            res.errors.append(
                Issue(
                    code="duplicate_redirect_source",
                    line=lineno,
                    message=f"Duplicate redirect source {source!r} (first seen on line {seen_sources[source]})",
                )
            )
            continue

        seen_sources[source] = lineno
        status_code = int(status_str)
        res.rules.append(RedirectRule(line=lineno, source=source, target=target, status=status_code))

        is_local_target = target.startswith("/") and not parsed_target.netloc
        if is_local_target and parsed_target.path == source:
            res.errors.append(
                Issue(code="redirect_self_loop", line=lineno, message=f"Self-redirect detected for {source!r}")
            )
            continue

        if is_local_target:
            local_edges[source] = (parsed_target.path, lineno)

    checked: set[str] = set()
    for start_node in sorted(local_edges):
        if start_node in checked:
            continue
        in_walk: set[str] = set()
        curr = start_node
        while curr in local_edges:
            if curr in checked or curr in in_walk:
                break
            in_walk.add(curr)
            nxt, line_no = local_edges[curr]
            if nxt in in_walk:
                res.errors.append(
                    Issue(
                        code="redirect_cycle",
                        line=line_no,
                        message=f"Redirect cycle detected involving {curr!r} -> {nxt!r}",
                    )
                )
                break
            if nxt in checked:
                break
            curr = nxt
        checked.update(in_walk)

    if site_dir is not None:
        try:
            is_dir = site_dir.is_dir()
            exact_files = _walk_site_exact_files(site_dir) if is_dir else set()
        except OSError as exc:
            res.errors.append(Issue(code="unreadable_site_dir", message=f"Could not inspect site directory {site_dir}: {exc}"))
            return res
        if not is_dir:
            res.errors.append(Issue(code="missing_site_dir", message=f"Site directory not found: {site_dir}"))
        else:
            if res.has_spa_fallback and "index.html" not in exact_files:
                res.errors.append(
                    Issue(
                        code="spa_missing_index",
                        message="SPA fallback '/* /index.html 200' requires root 'index.html' inside --site-dir",
                    )
                )
            for rule in res.rules:
                if rule.is_spa_fallback:
                    continue
                if rule.target.startswith("/") and not _local_target_exists(rule.target, exact_files):
                    target_path = urlsplit(rule.target).path
                    if target_path in local_edges:
                        continue
                    target_ext = posixpath.splitext(target_path)[1].lower()
                    if not res.has_spa_fallback or target_ext in STATIC_ASSET_EXTENSIONS:
                        res.warnings.append(
                            Issue(
                                code="missing_local_redirect_target",
                                line=rule.line,
                                message=f"Local target {rule.target!r} does not match an existing file in {site_dir}",
                            )
                        )

    return res


def _single_probe(opener: urllib.request.OpenerDirector, url: str, timeout: float) -> tuple[int, dict[str, str], bytes]:
    encoded_url = _encode_request_url(url)
    for method in ("HEAD", "GET"):
        req = urllib.request.Request(encoded_url, method=method, headers={"User-Agent": "rapadura-check/0.1"})
        try:
            with opener.open(req, timeout=timeout) as resp:
                headers = {k.lower(): v for k, v in resp.headers.items()}
                return resp.status, headers, b""
        except urllib.error.HTTPError as err:
            try:
                if method == "HEAD" and err.code in (405, 501):
                    continue
                headers = {k.lower(): v for k, v in err.headers.items()}
                return err.code, headers, b""
            finally:
                err.close()
    raise RuntimeError(f"failed to probe {url}")


def _location_matches(live_base: str, expected_target: str, actual_location: str) -> bool:
    if not actual_location:
        return False
    if actual_location == expected_target:
        return True
    if expected_target.startswith("/"):
        return urljoin(live_base.rstrip("/") + "/", expected_target.lstrip("/")) == actual_location
    return False


def probe_live_redirects(
    live_url: str,
    validation: RedirectValidation,
    *,
    timeout: float = DEFAULT_TIMEOUT_SECONDS,
) -> dict[str, object]:
    opener = _build_no_redirect_opener()
    base = live_url.rstrip("/")
    errors: list[dict[str, object]] = []
    checks: list[dict[str, object]] = []

    # 1. Always verify /_redirects itself is not exposed.
    try:
        r_status, _, _ = _single_probe(opener, f"{base}/_redirects", timeout)
        r_ok = r_status == 404
        checks.append({"check": "hidden_redirects_file", "url": f"{base}/_redirects", "status": r_status, "ok": r_ok})
        if not r_ok:
            errors.append(
                Issue(
                    code="redirects_file_exposed",
                    message=f"Expected '/_redirects' to return 404, got HTTP {r_status}",
                ).to_dict()
            )
    except Exception as exc:
        errors.append(Issue(code="live_probe_error", message=f"Failed probing {base}/_redirects: {exc}").to_dict())

    # 2. Verify every exact 301/302 rule.
    for rule in validation.rules:
        if rule.is_spa_fallback:
            continue
        target_url = base + rule.source
        try:
            status, headers, _ = _single_probe(opener, target_url, timeout)
            location = headers.get("location", "")
            ok = status == rule.status and _location_matches(base, rule.target, location)
            checks.append(
                {
                    "check": "redirect_rule",
                    "line": rule.line,
                    "url": target_url,
                    "expected_status": rule.status,
                    "actual_status": status,
                    "expected_target": rule.target,
                    "actual_location": location,
                    "ok": ok,
                }
            )
            if not ok:
                errors.append(
                    Issue(
                        code="redirect_probe_mismatch",
                        line=rule.line,
                        message=(
                            f"{target_url}: expected HTTP {rule.status} Location={rule.target!r}, "
                            f"got HTTP {status} Location={location!r}"
                        ),
                    ).to_dict()
                )
        except Exception as exc:
            errors.append(
                Issue(code="live_probe_error", line=rule.line, message=f"Failed probing {target_url}: {exc}").to_dict()
            )

    # 3. Verify SPA fallback and missing static asset 404 behavior if SPA fallback is active.
    if validation.has_spa_fallback:
        spa_url = f"{base}/__rapadura_spa_probe__"
        try:
            # Prefer GET here to inspect content-type cleanly.
            req = urllib.request.Request(spa_url, method="GET", headers={"User-Agent": "rapadura-check/0.1"})
            try:
                with opener.open(req, timeout=timeout) as resp:
                    spa_status = resp.status
                    ctype = resp.headers.get("Content-Type", "")
            except urllib.error.HTTPError as err:
                try:
                    spa_status = err.code
                    ctype = err.headers.get("Content-Type", "")
                finally:
                    err.close()
            spa_ok = spa_status == 200 and "text/html" in ctype.lower()
            checks.append({"check": "spa_fallback_route", "url": spa_url, "status": spa_status, "content_type": ctype, "ok": spa_ok})
            if not spa_ok:
                errors.append(
                    Issue(
                        code="spa_fallback_probe_failed",
                        message=f"{spa_url}: expected HTTP 200 text/html for SPA fallback, got {spa_status} ({ctype!r})",
                    ).to_dict()
                )
        except Exception as exc:
            errors.append(Issue(code="live_probe_error", message=f"Failed probing {spa_url}: {exc}").to_dict())

        asset_url = f"{base}/__rapadura_missing_probe__.js"
        try:
            asset_status, _, _ = _single_probe(opener, asset_url, timeout)
            asset_ok = asset_status == 404
            checks.append({"check": "spa_missing_asset_404", "url": asset_url, "status": asset_status, "ok": asset_ok})
            if not asset_ok:
                errors.append(
                    Issue(
                        code="spa_asset_probe_failed",
                        message=f"{asset_url}: expected missing .js asset to return 404, got {asset_status}",
                    ).to_dict()
                )
        except Exception as exc:
            errors.append(Issue(code="live_probe_error", message=f"Failed probing {asset_url}: {exc}").to_dict())

    return {"live_url": live_url, "checks": checks, "errors": errors}


def _parse_txt_line(raw: str) -> str:
    stripped = raw.strip()
    if not stripped:
        return ""
    try:
        tokens = shlex.split(stripped)
        if tokens:
            return "".join(tokens)
    except ValueError:
        chunks = re.findall(r'"([^"]*)"', stripped)
        if chunks:
            return "".join(chunks)
    return stripped.strip('"')


def _lookup_txt_records(record_name: str, timeout: float) -> tuple[list[str] | None, str | None]:
    """Query TXT records using `dig` or `nslookup`; returns (records, error_or_warning_code)."""
    tools_found = False

    dig_bin = shutil.which("dig")
    if dig_bin:
        tools_found = True
        try:
            proc = subprocess.run(
                [dig_bin, "+noall", "+comments", "+answer", "+time=3", "+tries=1", "TXT", record_name],
                capture_output=True,
                text=True,
                timeout=timeout,
                check=False,
            )
            if proc.returncode == 0:
                status_match = DIG_STATUS_RE.search(proc.stdout)
                if status_match is not None and status_match.group(1).upper() in ("NOERROR", "NXDOMAIN"):
                    values: list[str] = []
                    for line in proc.stdout.splitlines():
                        ans = DIG_TXT_ANSWER_RE.match(line.strip())
                        if ans:
                            parsed = _parse_txt_line(ans.group(1))
                            if parsed:
                                values.append(parsed)
                    return values, None
        except (subprocess.SubprocessError, OSError):
            pass

    ns_bin = shutil.which("nslookup")
    if ns_bin:
        tools_found = True
        try:
            proc = subprocess.run(
                [ns_bin, "-type=TXT", record_name],
                capture_output=True,
                text=True,
                timeout=timeout,
                check=False,
            )
            stdout_diag_lines = [
                line
                for line in proc.stdout.splitlines()
                if "text =" not in line.lower() and not line.lstrip().startswith('"')
            ]
            diag_lines = [*stdout_diag_lines, *proc.stderr.splitlines()]
            has_query_error = any(NSLOOKUP_ERROR_LINE_RE.search(line) for line in diag_lines)
            if proc.returncode == 0:
                values = []
                for line in proc.stdout.splitlines():
                    if "text =" in line or "rapadura-verify=" in line:
                        _, _, rhs = line.partition("text =")
                        candidate = _parse_txt_line(rhs or line)
                        if candidate:
                            values.append(candidate)
                if not has_query_error or values:
                    return values, None
        except (subprocess.SubprocessError, OSError):
            pass

    return None, "txt_lookup_failed" if tools_found else "dns_tool_unavailable"


def check_custom_domain(
    raw_domain: str,
    *,
    expected_ip: str | None = None,
    verify_token: str | None = None,
    timeout: float = DEFAULT_TIMEOUT_SECONDS,
) -> dict[str, object]:
    domain = raw_domain.strip()
    if "://" in domain:
        domain = urlsplit(domain).hostname or domain
    domain = domain.strip("/").rstrip(".")

    errors: list[dict[str, object]] = []
    warnings: list[dict[str, object]] = []
    ips: list[str] = []

    try:
        infos = socket.getaddrinfo(domain, 443, type=socket.SOCK_STREAM)
        seen_ips: list[str] = []
        for info in infos:
            addr = str(info[4][0])
            if addr not in seen_ips:
                seen_ips.append(addr)
        ips = seen_ips
    except OSError as exc:
        errors.append(Issue(code="dns_resolution_failed", message=f"DNS resolution failed for {domain!r}: {exc}").to_dict())

    if expected_ip:
        try:
            exp_addr = ipaddress.ip_address(expected_ip.strip())
            exp_norm = str(exp_addr)
            same_family: list[str] = []
            other_family: list[str] = []
            for raw_ip in ips:
                try:
                    parsed_ip = ipaddress.ip_address(raw_ip)
                except ValueError:
                    other_family.append(raw_ip)
                    continue
                if parsed_ip.version == exp_addr.version:
                    norm_ip = str(parsed_ip)
                    if norm_ip not in same_family:
                        same_family.append(norm_ip)
                else:
                    other_family.append(str(parsed_ip))

            if not ips and not errors:
                errors.append(
                    Issue(
                        code="unexpected_dns_ip",
                        message=f"No DNS IP addresses resolved for {domain!r} (expected {exp_norm!r})",
                    ).to_dict()
                )
            elif ips:
                if exp_norm not in same_family:
                    errors.append(
                        Issue(
                            code="unexpected_dns_ip",
                            message=f"{domain} IPv{exp_addr.version} records {same_family} do not contain {exp_norm!r}",
                        ).to_dict()
                    )
                else:
                    extras = [ip for ip in same_family if ip != exp_norm]
                    if extras:
                        errors.append(
                            Issue(
                                code="extra_dns_ips",
                                message=f"{domain} resolves to extra IPv{exp_addr.version} address(es) {extras} alongside {exp_norm!r}; remove stale records",
                            ).to_dict()
                        )
                if other_family:
                    warnings.append(
                        Issue(
                            code="other_family_dns_ips",
                            message=f"{domain} also resolves to non-IPv{exp_addr.version} address(es) {other_family}; verify they match the Rapadura gateway",
                        ).to_dict()
                    )
        except ValueError as exc:
            errors.append(
                Issue(
                    code="invalid_expected_ip",
                    message=f"Invalid --expected-ip value {expected_ip!r}: {exc}",
                ).to_dict()
            )

    txt_name = f"_rapadura-verify.{domain}"
    txt_values, txt_warn = _lookup_txt_records(txt_name, timeout)
    if txt_warn:
        reason = (
            "neither 'dig' nor 'nslookup' is available locally"
            if txt_warn == "dns_tool_unavailable"
            else "local DNS TXT query failed (dig/nslookup error or timeout)"
        )
        if verify_token is not None:
            errors.append(
                Issue(
                    code="verify_txt_unverified",
                    message=f"Cannot verify requested TXT token for {txt_name}: {reason}",
                ).to_dict()
            )
        else:
            warnings.append(
                Issue(
                    code=txt_warn,
                    message=f"TXT lookup could not verify {txt_name}: {reason}",
                ).to_dict()
            )
    elif verify_token is not None:
        expected_txt = f"rapadura-verify={verify_token}"
        if not txt_values or not any(val == expected_txt for val in txt_values):
            errors.append(
                Issue(
                    code="verify_txt_mismatch",
                    message=f"TXT lookup for {txt_name} did not contain exact record {expected_txt!r} (got {txt_values})",
                ).to_dict()
            )

    # Probe HTTPS with bounded redirect hops to catch TLS errors, HTTP downgrades, and CDN redirect loops.
    opener = _build_no_redirect_opener()
    curr_url = f"https://{domain}/"
    hops: list[dict[str, object]] = []
    seen_hop_urls: set[str] = set()
    tls_ok = False
    for hop_idx in range(MAX_REDIRECT_HOPS + 1):
        if curr_url in seen_hop_urls:
            errors.append(
                Issue(
                    code="https_redirect_loop",
                    message=f"HTTPS redirect loop detected on {domain!r} (repeated {curr_url!r}; check CDN proxy / Flexible SSL)",
                ).to_dict()
            )
            break
        seen_hop_urls.add(curr_url)
        try:
            status, headers, _ = _single_probe(opener, curr_url, timeout)
            if hop_idx == 0:
                tls_ok = True
            loc = headers.get("location", "").strip()
            hops.append({"url": curr_url, "status": status, "location": loc})
            if status in (300, 301, 302, 303, 307, 308):
                if not loc:
                    if status == 300:
                        break
                    errors.append(
                        Issue(
                            code="https_redirect_missing_location",
                            message=f"HTTPS request to {curr_url} returned redirect HTTP {status} without a Location header",
                        ).to_dict()
                    )
                    break
                if len(hops) > MAX_REDIRECT_HOPS:
                    errors.append(
                        Issue(
                            code="too_many_redirects",
                            message=f"Exceeded {MAX_REDIRECT_HOPS} redirect hops starting from https://{domain}/",
                        ).to_dict()
                    )
                    break
                try:
                    next_url = urljoin(curr_url, loc)
                    next_parts = urlsplit(next_url)
                    encoded_next_url = _encode_request_url(next_url)
                except (ValueError, UnicodeError) as exc:
                    errors.append(
                        Issue(
                            code="https_invalid_redirect_location",
                            message=f"HTTPS redirect from {curr_url} returned malformed Location {loc!r}: {exc}",
                        ).to_dict()
                    )
                    break
                if next_parts.scheme.lower() != "https" or not next_parts.netloc:
                    errors.append(
                        Issue(
                            code="https_redirect_downgrade",
                            message=f"HTTPS redirect from {curr_url} downgraded or resolved to non-HTTPS target {next_url!r}",
                        ).to_dict()
                    )
                    break
                curr_url = encoded_next_url
                continue
            if status >= 400:
                warnings.append(
                    Issue(
                        code="https_non_2xx_status",
                        message=f"HTTPS request to {curr_url} returned HTTP {status}",
                    ).to_dict()
                )
            break
        except (urllib.error.URLError, http.client.HTTPException, ssl.SSLError, OSError, ValueError, UnicodeError) as exc:
            errors.append(
                Issue(
                    code="https_probe_failed",
                    message=f"HTTPS/TLS check failed at {curr_url}: {exc}",
                ).to_dict()
            )
            break

    return {
        "domain": domain,
        "resolved_ips": ips,
        "txt_record": txt_name,
        "txt_values": txt_values,
        "tls_ok": tls_ok,
        "https_hops": hops,
        "errors": errors,
        "warnings": warnings,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--redirects", help="Path to local _redirects file to validate")
    parser.add_argument("--site-dir", help="Optional static build directory to cross-check targets & index.html")
    parser.add_argument("--live-url", help="Live https://<slug>.rapadura.space base URL to probe redirects & /_redirects")
    parser.add_argument("--domain", help="Custom domain hostname to check A/AAAA, _rapadura-verify TXT, and HTTPS")
    parser.add_argument("--expected-ip", help="Expected gateway IPv4/IPv6 address from request_domain receipt")
    parser.add_argument("--verify-token", help="Expected _rapadura-verify token value (without 'rapadura-verify=' prefix)")
    parser.add_argument("--timeout", type=float, default=DEFAULT_TIMEOUT_SECONDS)
    parser.add_argument("--json", action="store_true", help="Emit JSON output")
    args = parser.parse_args(argv)

    if not any([args.redirects, args.live_url, args.domain]):
        parser.error("provide at least one of --redirects, --live-url, or --domain")

    all_errors: list[dict[str, object]] = []
    all_warnings: list[dict[str, object]] = []
    report: dict[str, object] = {}

    validation: RedirectValidation | None = None
    if args.redirects:
        site_dir = Path(args.site_dir).resolve() if args.site_dir else None
        validation = validate_redirects_file(Path(args.redirects), site_dir=site_dir)
        all_errors.extend(e.to_dict() for e in validation.errors)
        all_warnings.extend(w.to_dict() for w in validation.warnings)
        report["redirects"] = {
            "path": args.redirects,
            "rule_count": len(validation.rules),
            "has_spa_fallback": validation.has_spa_fallback,
            "rules": [r.to_dict() for r in validation.rules],
            "errors": [e.to_dict() for e in validation.errors],
            "warnings": [w.to_dict() for w in validation.warnings],
        }

    if args.live_url:
        live_res = probe_live_redirects(
            args.live_url,
            validation or RedirectValidation(),
            timeout=args.timeout,
        )
        all_errors.extend(live_res["errors"])  # type: ignore[arg-type]
        report["live_probe"] = live_res

    if args.domain:
        dom_res = check_custom_domain(
            args.domain,
            expected_ip=args.expected_ip,
            verify_token=args.verify_token,
            timeout=args.timeout,
        )
        all_errors.extend(dom_res["errors"])  # type: ignore[arg-type]
        all_warnings.extend(dom_res["warnings"])  # type: ignore[arg-type]
        report["domain_check"] = dom_res

    report["ok"] = len(all_errors) == 0
    report["errors"] = all_errors
    report["warnings"] = all_warnings

    if args.json:
        print(json.dumps(report, indent=2))
    else:
        print(f"Rapadura redirects & DNS check: {'PASS' if report['ok'] else 'FAIL'}")
        if "redirects" in report:
            r_info = report["redirects"]
            assert isinstance(r_info, dict)
            print(f"Redirects file: {r_info['rule_count']} rule(s), SPA fallback={r_info['has_spa_fallback']}")
        if "domain_check" in report:
            d_info = report["domain_check"]
            assert isinstance(d_info, dict)
            print(f"Domain {d_info['domain']}: IPs={d_info['resolved_ips']}, TLS={d_info['tls_ok']}")
        if all_errors:
            print(f"\nErrors ({len(all_errors)}):")
            for err in all_errors:
                line_s = f"line {err['line']}: " if err.get("line") else ""
                print(f"  - [{err['code']}] {line_s}{err['message']}")
        if all_warnings:
            print(f"\nWarnings ({len(all_warnings)}):")
            for warn in all_warnings:
                line_s = f"line {warn['line']}: " if warn.get("line") else ""
                print(f"  - [{warn['code']}] {line_s}{warn['message']}")

    return 0 if report["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
