#!/usr/bin/env python3
"""Verify live Rapadura hotsite health and compare live vs immutable version preview URLs."""

from __future__ import annotations

import argparse
import hashlib
import http.client
from html.parser import HTMLParser
import json
import sys
import urllib.error
import urllib.request
from urllib.parse import quote, urljoin, urlsplit, urlunsplit

DEFAULT_TIMEOUT_SECONDS = 10.0
DEFAULT_MAX_ASSETS = 40
MAX_REDIRECT_HOPS = 10
DEFAULT_PORTS = {"http": 80, "https": 443}

NON_HTML_EXTENSION_KINDS: dict[str, str] = {
    ".css": "css",
    ".js": "js",
    ".mjs": "js",
    ".json": "json",
    ".webmanifest": "json",
    ".png": "image",
    ".jpg": "image",
    ".jpeg": "image",
    ".gif": "image",
    ".svg": "image",
    ".webp": "image",
    ".avif": "image",
    ".ico": "image",
    ".woff": "font",
    ".woff2": "font",
    ".ttf": "font",
    ".otf": "font",
    ".pdf": "pdf",
}

NON_HTML_ASSET_KINDS = {"script", "stylesheet", "image", "icon", "manifest", "media"}


def _parse_srcset(srcset_value: str) -> list[str]:
    """Parse WHATWG srcset attribute values without splitting internal URL commas."""
    urls: list[str] = []
    n = len(srcset_value)
    idx = 0
    while idx < n:
        while idx < n and (srcset_value[idx].isspace() or srcset_value[idx] == ","):
            idx += 1
        if idx >= n:
            break
        url_start = idx
        while idx < n and not srcset_value[idx].isspace():
            idx += 1
        url_token = srcset_value[url_start:idx]
        if url_token.endswith(","):
            url_token = url_token.rstrip(",")
        else:
            # Consume optional descriptors up to the next top-level comma (respecting parentheses).
            paren_depth = 0
            while idx < n:
                ch = srcset_value[idx]
                if ch == "(":
                    paren_depth += 1
                elif ch == ")" and paren_depth > 0:
                    paren_depth -= 1
                elif ch == "," and paren_depth == 0:
                    idx += 1
                    break
                idx += 1
        if url_token and not url_token.lower().startswith("data:"):
            urls.append(url_token)
    return urls


class _HtmlInspector(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self._in_title = False
        self.base_href: str | None = None
        self.title_parts: list[str] = []
        self.assets: list[tuple[str, str]] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        t = tag.lower()
        attr_map = {k.lower(): (v or "") for k, v in attrs if k}
        if t == "title":
            self._in_title = True
        elif t == "base":
            if "href" in attr_map and self.base_href is None:
                self.base_href = attr_map["href"].strip()
        elif t == "link":
            rel = attr_map.get("rel", "").lower().split()
            href = attr_map.get("href", "").strip()
            if not href:
                return
            if "stylesheet" in rel:
                self.assets.append((href, "stylesheet"))
            elif "manifest" in rel:
                self.assets.append((href, "manifest"))
            elif any(r in rel for r in ("icon", "shortcut", "apple-touch-icon")):
                self.assets.append((href, "icon"))
        elif t == "script":
            src = attr_map.get("src", "").strip()
            if src:
                self.assets.append((src, "script"))
        elif t == "img":
            src = attr_map.get("src", "").strip()
            if src:
                self.assets.append((src, "image"))
            srcset = attr_map.get("srcset", "").strip()
            for candidate in _parse_srcset(srcset) if srcset else []:
                self.assets.append((candidate, "image"))
        elif t == "source":
            src = attr_map.get("src", "").strip()
            if src:
                self.assets.append((src, "media"))
            srcset = attr_map.get("srcset", "").strip()
            for candidate in _parse_srcset(srcset) if srcset else []:
                self.assets.append((candidate, "image"))
        elif t == "audio":
            src = attr_map.get("src", "").strip()
            if src:
                self.assets.append((src, "media"))
        elif t == "video":
            src = attr_map.get("src", "").strip()
            if src:
                self.assets.append((src, "media"))
            poster = attr_map.get("poster", "").strip()
            if poster:
                self.assets.append((poster, "image"))

    def handle_endtag(self, tag: str) -> None:
        if tag.lower() == "title":
            self._in_title = False

    def handle_data(self, data: str) -> None:
        if self._in_title:
            self.title_parts.append(data)

    @property
    def title(self) -> str:
        return " ".join("".join(self.title_parts).split())


class _CrossOriginRedirectError(Exception):
    def __init__(self, status: int, target_url: str, target_origin: str) -> None:
        super().__init__(f"HTTP {status} redirected cross-origin to {target_origin}")
        self.status = status
        self.target_url = target_url
        self.target_origin = target_origin


class _RawRedirectHandler(urllib.request.HTTPRedirectHandler):
    def http_error_302(self, req, fp, code, msg, headers):
        return fp

    http_error_300 = http_error_301 = http_error_303 = http_error_307 = http_error_308 = http_error_302


def _encode_host(hostname: str) -> str:
    if ":" in hostname:
        return f"[{hostname.lower()}]"
    try:
        hostname.encode("ascii")
        return hostname.lower()
    except UnicodeEncodeError:
        try:
            return hostname.encode("idna").decode("ascii").lower()
        except UnicodeError as exc:
            raise ValueError(f"Invalid hostname {hostname!r}: {exc}") from exc


def _encode_netloc(netloc: str) -> str:
    if not netloc:
        return ""
    userinfo, sep, hostport = netloc.rpartition("@")
    if hostport.startswith("["):
        host, close_bracket, rest = hostport.partition("]")
        encoded_hostport = f"{host.lower()}{close_bracket}{rest}"
    else:
        host, colon, port = hostport.partition(":")
        encoded_host = _encode_host(host)
        encoded_hostport = f"{encoded_host}{colon}{port}"
    return f"{userinfo}{sep}{encoded_hostport}" if sep else encoded_hostport


def _origin_key_from_parts(parts) -> str:
    scheme = parts.scheme.lower()
    hostname = parts.hostname
    if scheme not in ("http", "https") or not hostname:
        raise ValueError(f"Invalid http(s) URL: {parts.geturl()!r}")
    port = parts.port
    host_str = _encode_host(hostname)
    if port is None or DEFAULT_PORTS.get(scheme) == port:
        return f"{scheme}://{host_str}"
    return f"{scheme}://{host_str}:{port}"


def _origin_key(raw: str) -> str:
    return _origin_key_from_parts(urlsplit(raw.strip()))


def _normalize_origin(raw: str) -> str:
    return _origin_key(raw)


def _normalize_base_url(raw: str) -> str:
    parts = urlsplit(raw.strip())
    origin = _origin_key_from_parts(parts)
    return f"{origin}{parts.path.rstrip('/')}"


def _encode_request_url(url: str) -> str:
    parts = urlsplit(url)
    path = quote(parts.path, safe="/:@!$&'()*+,;=-._~%")
    query = quote(parts.query, safe="/?:@!$&'()*+,;=-._~%")
    netloc = _encode_netloc(parts.netloc) if parts.netloc else ""
    return urlunsplit((parts.scheme, netloc, path, query, ""))


def _fetch(
    url: str,
    *,
    method: str = "GET",
    timeout: float = DEFAULT_TIMEOUT_SECONDS,
    read_body: bool = True,
    permitted_origins: set[str] | None = None,
) -> tuple[int, str, dict[str, str], bytes]:
    curr_url = _encode_request_url(url)
    curr_method = method
    opener = urllib.request.build_opener(_RawRedirectHandler())
    seen_urls: set[str] = set()

    for hop in range(MAX_REDIRECT_HOPS + 1):
        seen_urls.add(curr_url)
        req = urllib.request.Request(curr_url, method=curr_method, headers={"User-Agent": "rapadura-verify-live/0.1"})
        try:
            with opener.open(req, timeout=timeout) as resp:
                status = resp.status
                headers = {k.lower(): v for k, v in resp.headers.items()}
                loc = headers.get("location", "").strip()
                is_redirect = status in (301, 302, 303, 307, 308) and bool(loc)
                body = resp.read() if (read_body and curr_method == "GET" and not is_redirect) else b""
        except urllib.error.HTTPError as err:
            try:
                status = err.code
                headers = {k.lower(): v for k, v in err.headers.items()}
                loc = headers.get("location", "").strip()
                is_redirect = status in (301, 302, 303, 307, 308) and bool(loc)
                body = err.read() if (read_body and curr_method == "GET" and not is_redirect) else b""
            finally:
                err.close()

        if status in (301, 302, 303, 307, 308) and loc:
            if hop >= MAX_REDIRECT_HOPS:
                raise urllib.error.URLError(f"Too many redirects (> {MAX_REDIRECT_HOPS}) starting from {url}")
            next_url = urljoin(curr_url, loc)
            next_origin = _origin_key(next_url)
            encoded_next = _encode_request_url(next_url)
            if permitted_origins is not None and next_origin not in permitted_origins:
                raise _CrossOriginRedirectError(status, next_url, next_origin)
            if encoded_next in seen_urls:
                raise urllib.error.URLError(f"Redirect loop detected involving {encoded_next}")
            if status == 303 and curr_method not in ("GET", "HEAD"):
                curr_method = "GET"
            curr_url = encoded_next
            continue

        return status, curr_url, headers, body

    raise urllib.error.URLError(f"Too many redirects starting from {url}")


def _probe_asset(
    url: str,
    timeout: float,
    *,
    permitted_origins: set[str] | None = None,
) -> tuple[int, str, str, str]:
    try:
        status, final_url, headers, _ = _fetch(
            url,
            method="HEAD",
            timeout=timeout,
            read_body=False,
            permitted_origins=permitted_origins,
        )
        if status in (405, 501):
            status, final_url, headers, _ = _fetch(
                url,
                method="GET",
                timeout=timeout,
                read_body=False,
                permitted_origins=permitted_origins,
            )
    except (urllib.error.URLError, http.client.HTTPException, OSError) as exc:
        raise RuntimeError(str(exc)) from exc
    return status, final_url, headers.get("content-type", ""), headers.get("cache-control", "")


def _asset_mime_ok(asset_url: str, content_type: str, kind: str = "") -> bool:
    mime = content_type.split(";", 1)[0].strip().lower()
    if mime == "text/html":
        if kind in NON_HTML_ASSET_KINDS:
            return False
        path_lower = urlsplit(asset_url).path.lower()
        if any(path_lower.endswith(ext) for ext in NON_HTML_EXTENSION_KINDS):
            return False
    return True


def inspect_site_url(
    base_url: str,
    routes: list[str],
    *,
    max_assets: int = DEFAULT_MAX_ASSETS,
    timeout: float = DEFAULT_TIMEOUT_SECONDS,
    enforce_same_origin: bool = True,
    allowed_origins: list[str] | tuple[str, ...] | set[str] | None = None,
) -> dict[str, object]:
    normalized = _normalize_base_url(base_url)
    origin = _normalize_origin(normalized)
    permitted_origins = {origin}
    for extra_origin in allowed_origins or ():
        permitted_origins.add(_normalize_origin(extra_origin))

    ordered_routes: list[str] = []
    for r in ["/", *routes]:
        route = r if r.startswith("/") else "/" + r
        if route not in ordered_routes:
            ordered_routes.append(route)

    route_results: list[dict[str, object]] = []
    discovered_assets: list[tuple[str, str]] = []
    seen_assets: set[str] = set()
    errors: list[dict[str, object]] = []
    fatal_transport_error: str | None = None

    route_policy = permitted_origins if enforce_same_origin else None
    for route in ordered_routes:
        target_url = normalized + route
        try:
            status, final_url, headers, body = _fetch(
                target_url,
                method="GET",
                timeout=timeout,
                read_body=True,
                permitted_origins=route_policy,
            )
            final_origin = _origin_key(final_url)
        except _CrossOriginRedirectError as exc:
            msg = f"{target_url} redirected cross-origin to {exc.target_origin}; cannot verify redirected content as {origin}"
            errors.append(
                {
                    "code": "cross_origin_redirect",
                    "route": route,
                    "url": target_url,
                    "final_url": exc.target_url,
                    "status": exc.status,
                    "message": msg,
                }
            )
            route_results.append(
                {
                    "route": route,
                    "url": target_url,
                    "final_url": exc.target_url,
                    "status": exc.status,
                    "ok": False,
                    "comparable": False,
                    "unverified_origin": True,
                    "error": msg,
                }
            )
            continue
        except (urllib.error.URLError, http.client.HTTPException, OSError) as exc:
            err_code = "incomplete_response" if isinstance(exc, http.client.HTTPException) else "network_error"
            fatal_transport_error = f"{target_url}: {exc}"
            errors.append({"code": err_code, "route": route, "url": target_url, "message": fatal_transport_error})
            route_results.append(
                {"route": route, "url": target_url, "status": None, "ok": False, "comparable": True, "error": str(exc)}
            )
            continue
        except ValueError as exc:
            msg = f"{target_url} hit malformed redirect URL: {exc}"
            errors.append({"code": "malformed_redirect_url", "route": route, "url": target_url, "message": msg})
            route_results.append(
                {"route": route, "url": target_url, "status": None, "ok": False, "comparable": True, "error": msg}
            )
            continue

        ctype = headers.get("content-type", "")
        cache_ctl = headers.get("cache-control", "")
        sha = hashlib.sha256(body).hexdigest()[:12]
        title = ""
        if "html" in ctype.lower() or body.lstrip()[:64].lower().startswith((b"<!doctype", b"<html")):
            parser = _HtmlInspector()
            parser.feed(body.decode("utf-8", errors="replace"))
            parser.close()
            title = parser.title
            doc_base = final_url
            if parser.base_href:
                try:
                    doc_base = urljoin(final_url, parser.base_href)
                except ValueError as exc:
                    errors.append(
                        {
                            "code": "malformed_asset_url",
                            "asset": parser.base_href,
                            "url": target_url,
                            "message": f"Malformed <base href> {parser.base_href!r}: {exc}",
                        }
                    )
            for raw_asset, asset_kind in parser.assets:
                if raw_asset.startswith(("data:", "blob:", "mailto:", "tel:", "javascript:")):
                    continue
                try:
                    abs_asset = urljoin(doc_base, raw_asset)
                    a_parts = urlsplit(abs_asset)
                    if a_parts.scheme.lower() not in ("http", "https"):
                        continue
                    asset_origin = _origin_key_from_parts(a_parts)
                except ValueError as exc:
                    errors.append(
                        {
                            "code": "malformed_asset_url",
                            "asset": raw_asset,
                            "url": target_url,
                            "message": f"Malformed asset URL {raw_asset!r}: {exc}",
                        }
                    )
                    continue
                if asset_origin != final_origin:
                    continue
                if abs_asset not in seen_assets:
                    seen_assets.add(abs_asset)
                    discovered_assets.append((abs_asset, asset_kind))

        ok = 200 <= status < 300
        if not ok:
            errors.append(
                {
                    "code": "route_http_error",
                    "route": route,
                    "url": target_url,
                    "status": status,
                    "message": f"{target_url} returned HTTP {status}",
                }
            )
        route_results.append(
            {
                "route": route,
                "url": target_url,
                "final_url": final_url,
                "status": status,
                "content_type": ctype,
                "cache_control": cache_ctl,
                "bytes": len(body),
                "sha256": sha,
                "title": title,
                "ok": ok,
                "comparable": True,
            }
        )

    asset_results: list[dict[str, object]] = []
    for asset_url, asset_kind in discovered_assets[:max_assets]:
        a_parts = urlsplit(asset_url)
        asset_origin = _origin_key_from_parts(a_parts)
        rel_asset = (a_parts.path or "/") + (f"?{a_parts.query}" if a_parts.query else "")
        try:
            a_status, a_final_url, a_ctype, a_cache = _probe_asset(
                asset_url,
                timeout,
                permitted_origins=route_policy,
            )
            a_final_origin = _origin_key(a_final_url)
        except _CrossOriginRedirectError as exc:
            msg = f"Asset {rel_asset} ({asset_kind}) redirected cross-origin to {exc.target_origin}; cannot verify redirected asset as {origin}"
            errors.append(
                {
                    "code": "cross_origin_asset_redirect",
                    "asset": rel_asset,
                    "kind": asset_kind,
                    "url": asset_url,
                    "final_url": exc.target_url,
                    "status": exc.status,
                    "message": msg,
                }
            )
            asset_results.append(
                {
                    "path": rel_asset,
                    "origin": asset_origin,
                    "kind": asset_kind,
                    "url": asset_url,
                    "final_url": exc.target_url,
                    "status": exc.status,
                    "ok": False,
                    "unverified_origin": True,
                    "error": msg,
                }
            )
            continue
        except ValueError as exc:
            msg = f"Asset {rel_asset} ({asset_kind}) hit malformed redirect URL: {exc}"
            errors.append(
                {
                    "code": "malformed_redirect_url",
                    "asset": rel_asset,
                    "kind": asset_kind,
                    "url": asset_url,
                    "message": msg,
                }
            )
            asset_results.append(
                {
                    "path": rel_asset,
                    "origin": asset_origin,
                    "kind": asset_kind,
                    "url": asset_url,
                    "status": None,
                    "ok": False,
                    "error": msg,
                }
            )
            continue
        except Exception as exc:
            errors.append({"code": "asset_network_error", "asset": rel_asset, "url": asset_url, "message": str(exc)})
            asset_results.append(
                {
                    "path": rel_asset,
                    "origin": asset_origin,
                    "kind": asset_kind,
                    "url": asset_url,
                    "status": None,
                    "ok": False,
                    "error": str(exc),
                }
            )
            continue

        if enforce_same_origin and a_final_origin not in permitted_origins:
            msg = f"Asset {rel_asset} ({asset_kind}) redirected cross-origin to {a_final_origin}; cannot verify redirected asset as {origin}"
            errors.append(
                {
                    "code": "cross_origin_asset_redirect",
                    "asset": rel_asset,
                    "kind": asset_kind,
                    "url": asset_url,
                    "final_url": a_final_url,
                    "status": a_status,
                    "message": msg,
                }
            )
            asset_results.append(
                {
                    "path": rel_asset,
                    "origin": asset_origin,
                    "kind": asset_kind,
                    "url": asset_url,
                    "final_url": a_final_url,
                    "status": a_status,
                    "content_type": a_ctype,
                    "cache_control": a_cache,
                    "ok": False,
                    "unverified_origin": True,
                    "error": msg,
                }
            )
            continue

        mime_valid = _asset_mime_ok(a_final_url, a_ctype, kind=asset_kind)
        a_ok = a_status == 200 and mime_valid
        if not a_ok:
            reason = f"HTTP {a_status}" if a_status != 200 else f"unexpected MIME {a_ctype!r} (looks like HTML fallback)"
            errors.append(
                {
                    "code": "asset_check_failed",
                    "asset": rel_asset,
                    "kind": asset_kind,
                    "url": asset_url,
                    "final_url": a_final_url,
                    "status": a_status,
                    "content_type": a_ctype,
                    "message": f"Asset {rel_asset} ({asset_kind}) failed: {reason}",
                }
            )
        asset_results.append(
            {
                "path": rel_asset,
                "origin": asset_origin,
                "kind": asset_kind,
                "url": asset_url,
                "final_url": a_final_url,
                "status": a_status,
                "content_type": a_ctype,
                "cache_control": a_cache,
                "ok": a_ok,
            }
        )

    unverified_routes = [str(r["route"]) for r in route_results if r.get("unverified_origin")]
    unverified_assets = [str(a["path"]) for a in asset_results if a.get("unverified_origin")]
    assets_skipped = max(0, len(discovered_assets) - len(asset_results))
    coverage_complete = assets_skipped == 0 and not unverified_routes and not unverified_assets
    if errors:
        status_label = "fail"
        overall_ok = False
    elif not coverage_complete:
        status_label = "incomplete"
        overall_ok = False
    else:
        status_label = "pass"
        overall_ok = True

    return {
        "url": normalized,
        "reachable": fatal_transport_error is None,
        "status": status_label,
        "ok": overall_ok,
        "coverage_complete": coverage_complete,
        "assets_skipped": assets_skipped,
        "unverified_routes": unverified_routes,
        "unverified_assets": unverified_assets,
        "routes": route_results,
        "assets_checked": len(asset_results),
        "assets_total_discovered": len(discovered_assets),
        "assets": asset_results,
        "errors": errors,
    }


def compare_sites(live: dict[str, object], candidate: dict[str, object]) -> dict[str, object]:
    live_routes = {r["route"]: r for r in live["routes"]}  # type: ignore[index]
    cand_routes = {r["route"]: r for r in candidate["routes"]}  # type: ignore[index]
    all_route_keys = list(dict.fromkeys([*live_routes.keys(), *cand_routes.keys()]))

    route_diffs: list[dict[str, object]] = []
    uncomparable_routes: list[str] = []
    candidate_route_regressions: list[str] = []
    live_route_regressions: list[str] = []

    for key in all_route_keys:
        lr = live_routes.get(key, {})
        cr = cand_routes.get(key, {})
        live_unverified = bool(lr.get("unverified_origin"))
        cand_unverified = bool(cr.get("unverified_origin"))
        comparable = (not live_unverified) and (not cand_unverified)
        if not comparable:
            uncomparable_routes.append(key)
        else:
            if lr.get("ok") and not cr.get("ok"):
                candidate_route_regressions.append(key)
            elif cr.get("ok") and not lr.get("ok"):
                live_route_regressions.append(key)
        differs = (
            (not comparable)
            or lr.get("status") != cr.get("status")
            or lr.get("sha256") != cr.get("sha256")
            or lr.get("content_type") != cr.get("content_type")
        )
        route_diffs.append(
            {
                "route": key,
                "comparable": comparable,
                "live_status": lr.get("status"),
                "candidate_status": cr.get("status"),
                "live_sha256": lr.get("sha256"),
                "candidate_sha256": cr.get("sha256"),
                "differs": differs,
            }
        )

    live_assets_by_path: dict[str, list[dict[str, object]]] = {}
    for a in live["assets"]:  # type: ignore[index]
        live_assets_by_path.setdefault(str(a["path"]), []).append(a)
    cand_assets_by_path: dict[str, list[dict[str, object]]] = {}
    for a in candidate["assets"]:  # type: ignore[index]
        cand_assets_by_path.setdefault(str(a["path"]), []).append(a)
    uncomparable_assets = sorted(
        {str(a["path"]) for a in live["assets"] if a.get("unverified_origin")}  # type: ignore[index]
        | {str(a["path"]) for a in candidate["assets"] if a.get("unverified_origin")}  # type: ignore[index]
    )

    all_asset_paths = sorted(set(live_assets_by_path) | set(cand_assets_by_path))
    ambiguous_asset_paths: list[str] = []
    broken_on_live_ok_on_candidate: list[str] = []
    ok_on_live_broken_on_candidate: list[str] = []

    for path in all_asset_paths:
        la_list = live_assets_by_path.get(path, [])
        ca_list = cand_assets_by_path.get(path, [])
        if len(la_list) > 1 or len(ca_list) > 1:
            ambiguous_asset_paths.append(path)
            continue
        if len(la_list) == 1 and len(ca_list) == 1:
            la, ca = la_list[0], ca_list[0]
            if la.get("unverified_origin") or ca.get("unverified_origin"):
                continue
            if not la.get("ok") and ca.get("ok"):
                broken_on_live_ok_on_candidate.append(path)
            elif la.get("ok") and not ca.get("ok"):
                ok_on_live_broken_on_candidate.append(path)

    live_err_count = len(live["errors"])  # type: ignore[arg-type]
    cand_err_count = len(candidate["errors"])  # type: ignore[arg-type]
    live_route_errs = sum(1 for r in live_routes.values() if not r.get("ok") and not r.get("unverified_origin"))
    cand_route_errs = sum(1 for r in cand_routes.values() if not r.get("ok") and not r.get("unverified_origin"))
    live_cov = bool(live.get("coverage_complete", True))
    cand_cov = bool(candidate.get("coverage_complete", True))
    coverage_complete = live_cov and cand_cov

    if uncomparable_routes or uncomparable_assets:
        verdict = "unverified_comparison"
    elif live_err_count == 0 and cand_err_count == 0:
        verdict = "both_healthy" if coverage_complete else "incomplete_coverage"
    elif cand_err_count == 0 and live_err_count > 0:
        verdict = "candidate_healthier" if cand_cov else "incomplete_coverage"
    elif live_err_count == 0 and cand_err_count > 0:
        verdict = "live_healthier" if live_cov else "incomplete_coverage"
    else:
        cand_better = cand_cov and not candidate_route_regressions and (
            cand_route_errs < live_route_errs or (cand_route_errs == live_route_errs and cand_err_count < live_err_count)
        )
        live_better = live_cov and not live_route_regressions and (
            live_route_errs < cand_route_errs or (live_route_errs == cand_route_errs and live_err_count < cand_err_count)
        )
        if cand_better and not live_better:
            verdict = "candidate_healthier"
        elif live_better and not cand_better:
            verdict = "live_healthier"
        else:
            verdict = "both_degraded"

    return {
        "verdict": verdict,
        "coverage_complete": coverage_complete,
        "live_coverage_complete": live_cov,
        "candidate_coverage_complete": cand_cov,
        "live_error_count": live_err_count,
        "candidate_error_count": cand_err_count,
        "uncomparable_routes": uncomparable_routes,
        "uncomparable_assets": uncomparable_assets,
        "ambiguous_asset_paths": ambiguous_asset_paths,
        "candidate_route_regressions": candidate_route_regressions,
        "live_route_regressions": live_route_regressions,
        "route_diffs": route_diffs,
        "broken_on_live_ok_on_candidate": broken_on_live_ok_on_candidate,
        "ok_on_live_broken_on_candidate": ok_on_live_broken_on_candidate,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--url", required=True, help="Live Rapadura site URL (e.g. https://site.rapadura.space)")
    parser.add_argument("--routes", nargs="*", default=[], help="Additional routes to check beyond '/'")
    parser.add_argument("--compare", help="Candidate immutable version URL (e.g. https://site--v2.rapadura.space)")
    parser.add_argument(
        "--allow-origin",
        action="append",
        default=[],
        help="Additional trusted origin (e.g. https://www.example.com) allowed for live --url redirects",
    )
    parser.add_argument("--max-assets", type=int, default=DEFAULT_MAX_ASSETS)
    parser.add_argument("--timeout", type=float, default=DEFAULT_TIMEOUT_SECONDS)
    parser.add_argument("--json", action="store_true", help="Emit JSON report")
    args = parser.parse_args(argv)

    try:
        live_report = inspect_site_url(
            args.url,
            args.routes,
            max_assets=args.max_assets,
            timeout=args.timeout,
            enforce_same_origin=True,
            allowed_origins=args.allow_origin,
        )
        compare_report = (
            inspect_site_url(
                args.compare,
                args.routes,
                max_assets=args.max_assets,
                timeout=args.timeout,
                enforce_same_origin=True,
            )
            if args.compare
            else None
        )
    except ValueError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1

    if compare_report is not None:
        diff = compare_sites(live_report, compare_report)
        reachable_both = bool(live_report["reachable"] and compare_report["reachable"])
        payload: dict[str, object] = {
            "mode": "compare",
            "reachable_both": reachable_both,
            "live": live_report,
            "candidate": compare_report,
            "comparison": diff,
        }
        if args.json:
            print(json.dumps(payload, indent=2))
        else:
            print(
                f"Live vs Candidate ({diff['verdict']}): "
                f"live errors={diff['live_error_count']}, candidate errors={diff['candidate_error_count']}"
            )
            for rd in diff["route_diffs"]:
                print(
                    f"  {rd['route']}: live={rd['live_status']} ({rd['live_sha256']}) vs "
                    f"candidate={rd['candidate_status']} ({rd['candidate_sha256']})"
                )
            if diff["uncomparable_routes"]:
                print(f"  Uncomparable routes (cross-origin redirect): {', '.join(diff['uncomparable_routes'])}")
            if diff["uncomparable_assets"]:
                print(f"  Uncomparable assets (cross-origin redirect): {', '.join(diff['uncomparable_assets'])}")
            if diff["ambiguous_asset_paths"]:
                print(f"  Ambiguous multi-origin assets (excluded from path diff): {', '.join(diff['ambiguous_asset_paths'])}")
            if diff["broken_on_live_ok_on_candidate"]:
                print(f"  Assets fixed in candidate: {', '.join(diff['broken_on_live_ok_on_candidate'])}")
        return 0 if reachable_both else 1

    if args.json:
        print(json.dumps({"mode": "single", **live_report}, indent=2))
    else:
        status_banner = str(live_report["status"]).upper()
        skipped_note = (
            f"; {live_report['assets_skipped']} asset(s) skipped by --max-assets"
            if live_report["assets_skipped"]
            else ""
        )
        print(
            f"Rapadura live verification ({live_report['url']}): "
            f"{status_banner} ({live_report['assets_checked']}/{live_report['assets_total_discovered']} assets checked{skipped_note})"
        )
        for err in live_report["errors"]:  # type: ignore[attr-defined]
            print(f"  - [{err['code']}] {err['message']}")
    return 0 if live_report["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
