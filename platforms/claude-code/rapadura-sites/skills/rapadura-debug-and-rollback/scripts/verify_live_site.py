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
from urllib.parse import urljoin, urlsplit

DEFAULT_TIMEOUT_SECONDS = 10.0
DEFAULT_MAX_ASSETS = 40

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
    urls: list[str] = []
    parts = srcset_value.split(",")
    skip_next = False
    for raw_part in parts:
        if skip_next:
            skip_next = False
            continue
        candidate = raw_part.strip()
        if not candidate:
            continue
        if candidate.lower().startswith("data:"):
            # Base64 data URIs contain an internal comma before payload bytes.
            skip_next = True
            continue
        url_token = candidate.split(None, 1)[0]
        if url_token:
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
            href = attr_map.get("href", "").strip()
            if href and self.base_href is None:
                self.base_href = href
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


def _normalize_base_url(raw: str) -> str:
    parts = urlsplit(raw.strip())
    if parts.scheme not in ("http", "https") or not parts.netloc:
        raise ValueError(f"Invalid http(s) URL: {raw!r}")
    return f"{parts.scheme}://{parts.netloc}{parts.path.rstrip('/')}"


def _fetch(url: str, *, method: str = "GET", timeout: float = DEFAULT_TIMEOUT_SECONDS) -> tuple[int, str, dict[str, str], bytes]:
    req = urllib.request.Request(url, method=method, headers={"User-Agent": "rapadura-verify-live/0.1"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            headers = {k.lower(): v for k, v in resp.headers.items()}
            body = resp.read() if method == "GET" else b""
            return resp.status, resp.geturl(), headers, body
    except urllib.error.HTTPError as err:
        try:
            headers = {k.lower(): v for k, v in err.headers.items()}
            body = err.read() if method == "GET" else b""
            return err.code, err.geturl(), headers, body
        finally:
            err.close()


def _probe_asset(url: str, timeout: float) -> tuple[int, str, str]:
    try:
        status, _, headers, _ = _fetch(url, method="HEAD", timeout=timeout)
        if status in (405, 501):
            status, _, headers, _ = _fetch(url, method="GET", timeout=timeout)
    except (urllib.error.URLError, http.client.HTTPException, OSError) as exc:
        raise RuntimeError(str(exc)) from exc
    return status, headers.get("content-type", ""), headers.get("cache-control", "")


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
    enforce_same_origin: bool = False,
) -> dict[str, object]:
    normalized = _normalize_base_url(base_url)
    origin_parts = urlsplit(normalized)
    origin = f"{origin_parts.scheme}://{origin_parts.netloc}"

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

    for route in ordered_routes:
        target_url = normalized + route
        try:
            status, final_url, headers, body = _fetch(target_url, method="GET", timeout=timeout)
        except (urllib.error.URLError, http.client.HTTPException, OSError) as exc:
            err_code = "incomplete_response" if isinstance(exc, http.client.HTTPException) else "network_error"
            fatal_transport_error = f"{target_url}: {exc}"
            errors.append({"code": err_code, "url": target_url, "message": fatal_transport_error})
            route_results.append(
                {"route": route, "url": target_url, "status": None, "ok": False, "error": str(exc)}
            )
            continue

        final_parts = urlsplit(final_url)
        final_origin = f"{final_parts.scheme}://{final_parts.netloc}"
        if enforce_same_origin and final_origin != origin:
            msg = f"{target_url} redirected cross-origin to {final_origin}; cannot verify redirected content as {origin}"
            errors.append(
                {
                    "code": "cross_origin_redirect",
                    "route": route,
                    "url": target_url,
                    "final_url": final_url,
                    "status": status,
                    "message": msg,
                }
            )
            route_results.append(
                {
                    "route": route,
                    "url": target_url,
                    "final_url": final_url,
                    "status": status,
                    "ok": False,
                    "error": msg,
                }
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
                if f"{a_parts.scheme}://{a_parts.netloc}" != final_origin:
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
            }
        )

    asset_results: list[dict[str, object]] = []
    for asset_url, asset_kind in discovered_assets[:max_assets]:
        a_parts = urlsplit(asset_url)
        rel_asset = (a_parts.path or "/") + (f"?{a_parts.query}" if a_parts.query else "")
        try:
            a_status, a_ctype, a_cache = _probe_asset(asset_url, timeout)
            mime_valid = _asset_mime_ok(asset_url, a_ctype, kind=asset_kind)
            a_ok = a_status == 200 and mime_valid
            if not a_ok:
                reason = f"HTTP {a_status}" if a_status != 200 else f"unexpected MIME {a_ctype!r} (looks like HTML fallback)"
                errors.append(
                    {
                        "code": "asset_check_failed",
                        "asset": rel_asset,
                        "kind": asset_kind,
                        "url": asset_url,
                        "status": a_status,
                        "content_type": a_ctype,
                        "message": f"Asset {rel_asset} ({asset_kind}) failed: {reason}",
                    }
                )
            asset_results.append(
                {
                    "path": rel_asset,
                    "kind": asset_kind,
                    "url": asset_url,
                    "status": a_status,
                    "content_type": a_ctype,
                    "cache_control": a_cache,
                    "ok": a_ok,
                }
            )
        except Exception as exc:
            errors.append({"code": "asset_network_error", "asset": rel_asset, "url": asset_url, "message": str(exc)})
            asset_results.append({"path": rel_asset, "kind": asset_kind, "url": asset_url, "status": None, "ok": False, "error": str(exc)})

    assets_skipped = max(0, len(discovered_assets) - len(asset_results))
    coverage_complete = assets_skipped == 0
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
    for key in all_route_keys:
        lr = live_routes.get(key, {})
        cr = cand_routes.get(key, {})
        differs = (
            lr.get("status") != cr.get("status")
            or lr.get("sha256") != cr.get("sha256")
            or lr.get("content_type") != cr.get("content_type")
        )
        route_diffs.append(
            {
                "route": key,
                "live_status": lr.get("status"),
                "candidate_status": cr.get("status"),
                "live_sha256": lr.get("sha256"),
                "candidate_sha256": cr.get("sha256"),
                "differs": differs,
            }
        )

    live_assets = {a["path"]: a for a in live["assets"]}  # type: ignore[index]
    cand_assets = {a["path"]: a for a in candidate["assets"]}  # type: ignore[index]

    broken_on_live_ok_on_candidate = sorted(
        path
        for path, la in live_assets.items()
        if not la.get("ok") and cand_assets.get(path, {}).get("ok")
    )
    ok_on_live_broken_on_candidate = sorted(
        path
        for path, la in live_assets.items()
        if la.get("ok") and path in cand_assets and not cand_assets[path].get("ok")
    )

    live_err_count = len(live["errors"])  # type: ignore[arg-type]
    cand_err_count = len(candidate["errors"])  # type: ignore[arg-type]
    live_cov = bool(live.get("coverage_complete", True))
    cand_cov = bool(candidate.get("coverage_complete", True))
    coverage_complete = live_cov and cand_cov

    if cand_err_count > 0 and live_err_count > 0:
        if cand_cov and cand_err_count < live_err_count:
            verdict = "candidate_healthier"
        elif live_cov and live_err_count < cand_err_count:
            verdict = "live_healthier"
        else:
            verdict = "both_degraded"
    elif live_err_count == 0 and cand_err_count == 0:
        verdict = "both_healthy" if coverage_complete else "incomplete_coverage"
    elif cand_err_count == 0 and live_err_count > 0:
        verdict = "candidate_healthier" if cand_cov else "incomplete_coverage"
    elif live_err_count == 0 and cand_err_count > 0:
        verdict = "live_healthier" if live_cov else "incomplete_coverage"
    else:
        verdict = "both_degraded"

    return {
        "verdict": verdict,
        "coverage_complete": coverage_complete,
        "live_coverage_complete": live_cov,
        "candidate_coverage_complete": cand_cov,
        "live_error_count": live_err_count,
        "candidate_error_count": cand_err_count,
        "route_diffs": route_diffs,
        "broken_on_live_ok_on_candidate": broken_on_live_ok_on_candidate,
        "ok_on_live_broken_on_candidate": ok_on_live_broken_on_candidate,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--url", required=True, help="Live Rapadura site URL (e.g. https://site.rapadura.space)")
    parser.add_argument("--routes", nargs="*", default=[], help="Additional routes to check beyond '/'")
    parser.add_argument("--compare", help="Candidate immutable version URL (e.g. https://site--v2.rapadura.space)")
    parser.add_argument("--max-assets", type=int, default=DEFAULT_MAX_ASSETS)
    parser.add_argument("--timeout", type=float, default=DEFAULT_TIMEOUT_SECONDS)
    parser.add_argument("--json", action="store_true", help="Emit JSON report")
    args = parser.parse_args(argv)

    is_compare = bool(args.compare)
    try:
        live_report = inspect_site_url(
            args.url,
            args.routes,
            max_assets=args.max_assets,
            timeout=args.timeout,
            enforce_same_origin=is_compare,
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
