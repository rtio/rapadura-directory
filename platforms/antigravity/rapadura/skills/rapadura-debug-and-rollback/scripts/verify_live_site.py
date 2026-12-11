#!/usr/bin/env python3
"""Verify live Rapadura hotsite health and compare live vs immutable version preview URLs."""

from __future__ import annotations

import argparse
from dataclasses import dataclass
import hashlib
import http.client
from html.parser import HTMLParser
import json
import math
import re
import sys
import urllib.error
import urllib.request
from urllib.parse import quote, urljoin, urlsplit, urlunsplit

DEFAULT_TIMEOUT_SECONDS = 10.0
DEFAULT_MAX_ASSETS = 40
MAX_REDIRECT_HOPS = 10
ROUTE_STREAM_CHUNK_BYTES = 64 * 1024
MAX_HTML_INSPECT_BYTES = 5 * 1024 * 1024
DEFAULT_PORTS = {"http": 80, "https": 443}
HTML_ASCII_WHITESPACE = frozenset(" \t\n\f\r")
HTML_WHITESPACE_STRIP = " \t\n\f\r"
SRCSET_WIDTH_RE = re.compile(r"^[0-9]+w$")
SRCSET_DENSITY_RE = re.compile(r"^(?:[0-9]+(?:\.[0-9]+)?|\.[0-9]+)(?:[eE][+-]?[0-9]+)?x$")
SRCSET_HEIGHT_RE = re.compile(r"^[0-9]+h$")
HTML_SNIFF_PREFIXES = (b"<!doctype", b"<html")
MAX_HTML_SNIFF_LEN = max(len(prefix) for prefix in HTML_SNIFF_PREFIXES)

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


def _split_ascii_whitespace(text: str) -> list[str]:
    tokens: list[str] = []
    start: int | None = None
    for idx, ch in enumerate(text):
        if ch in HTML_ASCII_WHITESPACE:
            if start is not None:
                tokens.append(text[start:idx])
                start = None
        elif start is None:
            start = idx
    if start is not None:
        tokens.append(text[start:])
    return tokens


def _srcset_descriptors_valid(descriptor_str: str) -> bool:
    tokens = _split_ascii_whitespace(descriptor_str)
    if not tokens:
        return True
    has_w = False
    has_x = False
    has_h = False
    for tok in tokens:
        if SRCSET_WIDTH_RE.match(tok) and bool(tok[:-1].strip("0")):
            if has_w or has_x:
                return False
            has_w = True
        elif SRCSET_DENSITY_RE.match(tok):
            density = float(tok[:-1])
            if not (density > 0 and math.isfinite(density)) or has_w or has_x or has_h:
                return False
            has_x = True
        elif SRCSET_HEIGHT_RE.match(tok) and bool(tok[:-1].strip("0")):
            if has_h or has_x:
                return False
            has_h = True
        else:
            return False
    if has_h and not has_w:
        return False
    return True


def _parse_srcset(srcset_value: str) -> list[str]:
    """Parse WHATWG srcset attribute values respecting ASCII whitespace, commas, and descriptors."""
    urls: list[str] = []
    n = len(srcset_value)
    idx = 0
    while idx < n:
        while idx < n and (srcset_value[idx] in HTML_ASCII_WHITESPACE or srcset_value[idx] == ","):
            idx += 1
        if idx >= n:
            break
        url_start = idx
        while idx < n and srcset_value[idx] not in HTML_ASCII_WHITESPACE:
            idx += 1
        url_token = srcset_value[url_start:idx]
        descriptor_str = ""
        if url_token.endswith(","):
            url_token = url_token.rstrip(",")
        else:
            desc_start = idx
            in_parens = False
            while idx < n:
                ch = srcset_value[idx]
                if ch == "(" and not in_parens:
                    in_parens = True
                elif ch == ")" and in_parens:
                    in_parens = False
                elif ch == "," and not in_parens:
                    descriptor_str = srcset_value[desc_start:idx]
                    idx += 1
                    break
                idx += 1
            else:
                descriptor_str = srcset_value[desc_start:]
        if (
            url_token
            and not url_token.lower().startswith("data:")
            and _srcset_descriptors_valid(descriptor_str)
        ):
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
            srcset = attr_map.get("srcset", "").strip(HTML_WHITESPACE_STRIP)
            for candidate in _parse_srcset(srcset) if srcset else []:
                self.assets.append((candidate, "image"))
        elif t == "source":
            src = attr_map.get("src", "").strip()
            if src:
                self.assets.append((src, "media"))
            srcset = attr_map.get("srcset", "").strip(HTML_WHITESPACE_STRIP)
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


class _RedirectLimitError(Exception):
    def __init__(self, code: str, status: int, target_url: str, message: str) -> None:
        super().__init__(message)
        self.code = code
        self.status = status
        self.target_url = target_url


class _TruncatedResponseError(http.client.IncompleteRead):
    def __init__(self, bytes_read: int, expected_length: int) -> None:
        remaining = max(0, expected_length - bytes_read) if bytes_read < expected_length else None
        super().__init__(b"", remaining)
        self.bytes_read = bytes_read
        self.expected_length = expected_length

    def __repr__(self) -> str:
        if self.bytes_read < self.expected_length:
            return f"IncompleteRead({self.bytes_read} bytes read, {self.expected_length - self.bytes_read} more expected)"
        return f"IncompleteRead({self.bytes_read} bytes read, expected {self.expected_length})"

    __str__ = __repr__


@dataclass
class _FetchResult:
    status: int
    final_url: str
    headers: dict[str, str]
    sha256: str
    num_bytes: int
    html_body: bytes
    html_truncated: bool
    body_error: str | None = None


class _RawRedirectHandler(urllib.request.HTTPRedirectHandler):
    def http_error_302(self, req, fp, code, msg, headers):
        return fp

    http_error_300 = http_error_301 = http_error_303 = http_error_307 = http_error_308 = http_error_302


def _parse_transfer_encoding(raw_headers: list[str]) -> list[str]:
    return [tok.strip(" \t").lower() for hdr in raw_headers for tok in hdr.split(",") if tok.strip(" \t")]


class _NormalizedHTTPResponse(http.client.HTTPResponse):
    def begin(self, *args, **kwargs):
        super().begin(*args, **kwargs)
        if self.headers is None:
            return
        raw_te = [str(v) for v in (self.headers.get_all("transfer-encoding") or [])]
        if not raw_te:
            return
        te_tokens = _parse_transfer_encoding(raw_te)
        is_bodyless = (
            self.status in (http.client.NO_CONTENT, http.client.NOT_MODIFIED)
            or (100 <= self.status < 200)
            or self._method == "HEAD"
        )
        if not is_bodyless and self.version >= 11 and te_tokens == ["chunked"]:
            self.chunked = True
            self.chunk_left = None
            self.length = None
        else:
            self.chunked = False
            self.chunk_left = None

    def _read_and_discard_trailer(self):
        max_line = getattr(http.client, "_MAXLINE", 65536)
        max_trailers = getattr(self, "_max_headers", None)
        if max_trailers is None:
            max_trailers = getattr(http.client, "_MAXHEADERS", 100)
        trailers_read = 0
        while True:
            line = self.fp.readline(max_line + 1)
            if len(line) > max_line:
                raise http.client.LineTooLong("trailer line")
            if not line:
                self._close_conn()
                raise http.client.IncompleteRead(b"")
            if line == b"\r\n":
                break
            if not line.endswith(b"\r\n"):
                self._close_conn()
                raise http.client.IncompleteRead(b"")
            trailers_read += 1
            if trailers_read > max_trailers:
                raise http.client.HTTPException(f"got more than {max_trailers} trailers")


class _NormalizedHTTPConnection(http.client.HTTPConnection):
    response_class = _NormalizedHTTPResponse


class _NormalizedHTTPSConnection(http.client.HTTPSConnection):
    response_class = _NormalizedHTTPResponse


class _NormalizedHTTPHandler(urllib.request.HTTPHandler):
    def http_open(self, req):
        return self.do_open(_NormalizedHTTPConnection, req)


class _NormalizedHTTPSHandler(urllib.request.HTTPSHandler):
    def https_open(self, req):
        conn_kwargs: dict[str, object] = {"context": self._context}
        if hasattr(self, "_check_hostname"):
            conn_kwargs["check_hostname"] = self._check_hostname
        return self.do_open(_NormalizedHTTPSConnection, req, **conn_kwargs)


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


def _encode_request_url(url: str, *, encoding: str = "utf-8") -> str:
    parts = urlsplit(url)
    path = quote(parts.path, safe="/:@!$&'()*+,;=-._~%", encoding=encoding)
    query = quote(parts.query, safe="/?:@!$&'()*+,;=-._~%", encoding=encoding)
    netloc = _encode_netloc(parts.netloc) if parts.netloc else ""
    return urlunsplit((parts.scheme, netloc, path, query, ""))


def _canonical_request_path(raw_url_or_path: str) -> str:
    encoded = _encode_request_url(raw_url_or_path)
    parts = urlsplit(encoded)
    path = parts.path or "/"
    return f"{path}?{parts.query}" if parts.query else path


def _asset_compare_key(asset: dict[str, object]) -> str:
    req_path = asset.get("request_path")
    if isinstance(req_path, str) and req_path:
        return req_path
    display_path = str(asset.get("path", ""))
    try:
        return _canonical_request_path(display_path)
    except ValueError:
        return display_path


def _read_response_stream(
    fp,
    content_type: str,
    *,
    status: int = 200,
    headers: dict[str, str] | None = None,
    capture_html: bool,
) -> tuple[str, int, bytes, bool]:
    digest = hashlib.sha256()
    total_bytes = 0
    html_chunks: list[bytes] = []
    html_bytes = 0
    html_truncated = False

    # Inspect Transfer-Encoding and declared Content-Length before reading, since HTTPResponse.read(amt) decrements length.
    expected_length: int | None = None
    is_bodyless = (100 <= status < 200) or status in (204, 304)
    http_resp = fp if isinstance(fp, http.client.HTTPResponse) else getattr(fp, "fp", None)
    if not isinstance(http_resp, http.client.HTTPResponse):
        http_resp = None

    raw_te_headers: list[str] = []
    if http_resp is not None and getattr(http_resp, "headers", None) is not None:
        raw_te_headers = [str(v) for v in (http_resp.headers.get_all("transfer-encoding") or [])]
    elif headers is not None and "transfer-encoding" in headers:
        raw_te_headers = [headers["transfer-encoding"]]
    te_tokens = _parse_transfer_encoding(raw_te_headers)
    if not is_bodyless and raw_te_headers:
        if http_resp is not None and getattr(http_resp, "version", 11) < 11:
            raise http.client.HTTPException(f"Transfer-Encoding not supported in HTTP/1.0 response: {raw_te_headers!r}")
        if te_tokens == ["chunked"]:
            is_chunked = True
            if http_resp is not None and not getattr(http_resp, "chunked", False):
                http_resp.chunked = True
                http_resp.chunk_left = None
                http_resp.length = None
        elif te_tokens == ["identity"]:
            is_chunked = False
        else:
            raise http.client.HTTPException(f"Unsupported Transfer-Encoding header: {raw_te_headers!r}")
    else:
        is_chunked = False

    if not is_bodyless and not is_chunked:
        raw_cl_headers: list[str] = []
        if http_resp is not None and getattr(http_resp, "headers", None) is not None:
            raw_cl_headers = [str(v) for v in (http_resp.headers.get_all("content-length") or [])]
        elif headers is not None and "content-length" in headers:
            raw_cl_headers = [headers["content-length"]]

        if raw_cl_headers:
            cl_tokens = [tok.strip() for hdr in raw_cl_headers for tok in hdr.split(",")]
            parsed_lengths: set[int] = set()
            for tok in cl_tokens:
                if not (tok and len(tok) <= 20 and tok.isascii() and tok.isdigit()):
                    raise http.client.HTTPException(f"Invalid Content-Length header: {raw_cl_headers!r}")
                parsed_lengths.add(int(tok))
            if len(parsed_lengths) != 1:
                raise http.client.HTTPException(f"Conflicting Content-Length headers: {raw_cl_headers!r}")
            expected_length = next(iter(parsed_lengths))
        elif http_resp is not None and isinstance(http_resp.length, int) and http_resp.length >= 0:
            expected_length = http_resp.length

    if not capture_html:
        is_html: bool | None = False
    elif "html" in content_type.lower():
        is_html = True
    else:
        is_html = None
    sniff_non_ws = bytearray()
    html_buffer_exceeded = False

    while True:
        if expected_length is not None:
            remaining_body = expected_length - total_bytes
            if remaining_body <= 0:
                break
            read_size = min(ROUTE_STREAM_CHUNK_BYTES, remaining_body)
        else:
            read_size = ROUTE_STREAM_CHUNK_BYTES
        chunk = fp.read(read_size)
        if not chunk:
            break
        digest.update(chunk)
        total_bytes += len(chunk)
        if is_html is None:
            if not html_buffer_exceeded and html_bytes < MAX_HTML_INSPECT_BYTES:
                remaining = MAX_HTML_INSPECT_BYTES - html_bytes
                take = chunk[:remaining]
                html_chunks.append(take)
                html_bytes += len(take)
                if len(take) < len(chunk):
                    html_buffer_exceeded = True
            else:
                html_buffer_exceeded = True

            if not sniff_non_ws:
                stripped = chunk.lstrip()
                if stripped:
                    sniff_non_ws.extend(stripped[:MAX_HTML_SNIFF_LEN])
            elif len(sniff_non_ws) < MAX_HTML_SNIFF_LEN:
                sniff_non_ws.extend(chunk[: MAX_HTML_SNIFF_LEN - len(sniff_non_ws)])

            sniff_lower = bytes(sniff_non_ws).lower()
            if any(sniff_lower.startswith(prefix) for prefix in HTML_SNIFF_PREFIXES):
                is_html = True
                if html_buffer_exceeded:
                    html_truncated = True
            elif sniff_lower and not any(prefix.startswith(sniff_lower) for prefix in HTML_SNIFF_PREFIXES):
                is_html = False
                html_chunks.clear()
                html_bytes = 0
            elif html_buffer_exceeded:
                html_chunks.clear()
                html_bytes = 0
        elif is_html is True:
            if not html_buffer_exceeded and html_bytes < MAX_HTML_INSPECT_BYTES:
                remaining = MAX_HTML_INSPECT_BYTES - html_bytes
                take = chunk[:remaining]
                html_chunks.append(take)
                html_bytes += len(take)
                if len(take) < len(chunk):
                    html_truncated = True
                    html_buffer_exceeded = True
            else:
                html_truncated = True

    if expected_length is not None and total_bytes != expected_length:
        raise _TruncatedResponseError(total_bytes, expected_length)

    return digest.hexdigest()[:12], total_bytes, (b"".join(html_chunks) if is_html else b""), html_truncated


def _fetch(
    url: str,
    *,
    method: str = "GET",
    timeout: float = DEFAULT_TIMEOUT_SECONDS,
    read_body: bool = True,
    permitted_origins: set[str] | None = None,
) -> _FetchResult:
    curr_url = _encode_request_url(url)
    curr_method = method
    opener = urllib.request.build_opener(_NormalizedHTTPHandler(), _NormalizedHTTPSHandler(), _RawRedirectHandler())
    seen_urls: set[str] = set()

    for hop in range(MAX_REDIRECT_HOPS + 1):
        seen_urls.add(curr_url)
        req = urllib.request.Request(curr_url, method=curr_method, headers={"User-Agent": "rapadura-verify-live/0.1"})
        body_error: str | None = None
        try:
            with opener.open(req, timeout=timeout) as resp:
                status = resp.status
                headers = {k.lower(): v for k, v in resp.headers.items()}
                loc = headers.get("location", "").strip()
                is_redirect = status in (301, 302, 303, 307, 308) and bool(loc)
                if read_body and curr_method == "GET" and not is_redirect:
                    try:
                        sha, num_bytes, html_body, html_truncated = _read_response_stream(
                            resp,
                            headers.get("content-type", ""),
                            status=status,
                            headers=headers,
                            capture_html=(200 <= status < 300),
                        )
                    except (http.client.HTTPException, OSError) as exc:
                        sha, num_bytes, html_body, html_truncated = "", 0, b"", False
                        body_error = str(exc)
                else:
                    sha, num_bytes, html_body, html_truncated = "", 0, b"", False
        except urllib.error.HTTPError as err:
            try:
                status = err.code
                headers = {k.lower(): v for k, v in err.headers.items()}
                loc = headers.get("location", "").strip()
                is_redirect = status in (301, 302, 303, 307, 308) and bool(loc)
                if read_body and curr_method == "GET" and not is_redirect:
                    try:
                        sha, num_bytes, html_body, html_truncated = _read_response_stream(
                            err,
                            headers.get("content-type", ""),
                            status=status,
                            headers=headers,
                            capture_html=False,
                        )
                    except (http.client.HTTPException, OSError) as exc:
                        sha, num_bytes, html_body, html_truncated = "", 0, b"", False
                        body_error = str(exc)
                else:
                    sha, num_bytes, html_body, html_truncated = "", 0, b"", False
            finally:
                err.close()

        if status in (301, 302, 303, 307, 308) and loc:
            next_url = urljoin(curr_url, loc)
            next_origin = _origin_key(next_url)
            if permitted_origins is not None and next_origin not in permitted_origins:
                raise _CrossOriginRedirectError(status, next_url, next_origin)
            if hop >= MAX_REDIRECT_HOPS:
                raise _RedirectLimitError(
                    "too_many_redirects",
                    status,
                    next_url,
                    f"Too many redirects (> {MAX_REDIRECT_HOPS}) starting from {url}",
                )
            next_parts = urlsplit(next_url)
            loc_encoding = "latin-1" if all(ord(ch) <= 0xFF for ch in (next_parts.path + next_parts.query)) else "utf-8"
            encoded_next = _encode_request_url(next_url, encoding=loc_encoding)
            if encoded_next in seen_urls:
                raise _RedirectLimitError(
                    "redirect_loop",
                    status,
                    encoded_next,
                    f"Redirect loop detected involving {encoded_next}",
                )
            if status == 303 and curr_method not in ("GET", "HEAD"):
                curr_method = "GET"
            curr_url = encoded_next
            continue

        return _FetchResult(
            status=status,
            final_url=curr_url,
            headers=headers,
            sha256=sha,
            num_bytes=num_bytes,
            html_body=html_body,
            html_truncated=html_truncated,
            body_error=body_error,
        )

    raise _RedirectLimitError("too_many_redirects", 302, curr_url, f"Too many redirects starting from {url}")


def _probe_asset(
    url: str,
    timeout: float,
    *,
    permitted_origins: set[str] | None = None,
) -> tuple[int, str, str, str]:
    try:
        res = _fetch(
            url,
            method="HEAD",
            timeout=timeout,
            read_body=False,
            permitted_origins=permitted_origins,
        )
        if res.status in (405, 501):
            res = _fetch(
                url,
                method="GET",
                timeout=timeout,
                read_body=False,
                permitted_origins=permitted_origins,
            )
    except (urllib.error.URLError, http.client.HTTPException, OSError) as exc:
        raise RuntimeError(str(exc)) from exc
    return res.status, res.final_url, res.headers.get("content-type", ""), res.headers.get("cache-control", "")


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
    discovered_assets: list[tuple[str, str, str]] = []
    seen_assets: set[str] = set()
    errors: list[dict[str, object]] = []
    fatal_transport_error: str | None = None

    route_policy = permitted_origins if enforce_same_origin else None
    truncated_routes: list[str] = []
    for route in ordered_routes:
        target_url = normalized + route
        try:
            fetch_res = _fetch(
                target_url,
                method="GET",
                timeout=timeout,
                read_body=True,
                permitted_origins=route_policy,
            )
            status = fetch_res.status
            final_url = fetch_res.final_url
            headers = fetch_res.headers
            sha = fetch_res.sha256
            num_bytes = fetch_res.num_bytes
            html_body = fetch_res.html_body
            html_truncated = fetch_res.html_truncated
            body_error = fetch_res.body_error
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
        except _RedirectLimitError as exc:
            msg = str(exc)
            errors.append(
                {
                    "code": exc.code,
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
                    "comparable": True,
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
        title = ""
        if html_truncated:
            truncated_routes.append(route)
        if html_body:
            parser = _HtmlInspector()
            parser.feed(html_body.decode("utf-8", errors="replace"))
            parser.close()
            title = parser.title
            doc_base = final_url
            if parser.base_href:
                try:
                    candidate_base = urljoin(final_url, parser.base_href)
                    cb_parts = urlsplit(candidate_base)
                    if cb_parts.scheme.lower() in ("http", "https") and cb_parts.netloc:
                        doc_base = candidate_base
                except ValueError as exc:
                    errors.append(
                        {
                            "code": "malformed_asset_url",
                            "route": route,
                            "role": "base",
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
                    encoded_asset_url = _encode_request_url(abs_asset)
                except ValueError as exc:
                    errors.append(
                        {
                            "code": "malformed_asset_url",
                            "route": route,
                            "role": "asset",
                            "asset": raw_asset,
                            "url": target_url,
                            "message": f"Malformed asset URL {raw_asset!r}: {exc}",
                        }
                    )
                    continue
                if asset_origin != final_origin:
                    continue
                req_rel_asset = _canonical_request_path(encoded_asset_url)
                canonical_key = f"{asset_origin}{req_rel_asset}"
                if canonical_key not in seen_assets:
                    seen_assets.add(canonical_key)
                    discovered_assets.append((abs_asset, req_rel_asset, asset_kind))

        http_ok = 200 <= status < 300
        if not http_ok:
            errors.append(
                {
                    "code": "route_http_error",
                    "route": route,
                    "url": target_url,
                    "status": status,
                    "message": f"{target_url} returned HTTP {status}",
                }
            )
        if body_error is not None:
            errors.append(
                {
                    "code": "incomplete_response",
                    "route": route,
                    "url": target_url,
                    "final_url": final_url,
                    "status": status,
                    "message": f"{target_url} (HTTP {status}) returned incomplete response body: {body_error}",
                }
            )
        ok = http_ok and body_error is None
        route_entry: dict[str, object] = {
            "route": route,
            "url": target_url,
            "final_url": final_url,
            "status": status,
            "content_type": ctype,
            "cache_control": cache_ctl,
            "bytes": num_bytes,
            "sha256": sha,
            "title": title,
            "html_truncated": html_truncated,
            "ok": ok,
            "comparable": True,
        }
        if body_error is not None:
            route_entry["error"] = body_error
        route_results.append(route_entry)

    asset_results: list[dict[str, object]] = []
    for asset_url, req_rel_asset, asset_kind in discovered_assets[:max_assets]:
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
                    "request_path": req_rel_asset,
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
        except _RedirectLimitError as exc:
            msg = str(exc)
            errors.append(
                {
                    "code": exc.code,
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
                    "request_path": req_rel_asset,
                    "origin": asset_origin,
                    "kind": asset_kind,
                    "url": asset_url,
                    "final_url": exc.target_url,
                    "status": exc.status,
                    "ok": False,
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
                    "request_path": req_rel_asset,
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
                    "request_path": req_rel_asset,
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
                    "request_path": req_rel_asset,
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
                "request_path": req_rel_asset,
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
    coverage_complete = (
        assets_skipped == 0
        and not unverified_routes
        and not unverified_assets
        and not truncated_routes
    )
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
        "truncated_routes": truncated_routes,
        "unverified_routes": unverified_routes,
        "unverified_assets": unverified_assets,
        "routes": route_results,
        "assets_checked": len(asset_results),
        "assets_total_discovered": len(discovered_assets),
        "assets": asset_results,
        "errors": errors,
    }


def _distinct_malformed_asset_error_count(report: dict[str, object]) -> int:
    seen: set[tuple[str, str, str]] = set()
    for err in report["errors"]:  # type: ignore[index]
        if err.get("code") != "malformed_asset_url":
            continue
        doc_context = str(err["route"] if err.get("route") is not None else (err.get("url") or ""))
        role = err.get("role")
        if role is None:
            msg = str(err.get("message") or "")
            role = "base" if msg.startswith("Malformed <base href>") else "asset"
        ref = str(err["asset"] if err.get("asset") is not None else (err.get("message") or ""))
        seen.add((doc_context, str(role), ref))
    return len(seen)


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
            or bool(lr.get("ok")) != bool(cr.get("ok"))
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

    live_assets_by_key: dict[str, list[dict[str, object]]] = {}
    for a in live["assets"]:  # type: ignore[index]
        live_assets_by_key.setdefault(_asset_compare_key(a), []).append(a)
    cand_assets_by_key: dict[str, list[dict[str, object]]] = {}
    for a in candidate["assets"]:  # type: ignore[index]
        cand_assets_by_key.setdefault(_asset_compare_key(a), []).append(a)
    uncomparable_assets = sorted(
        {_asset_compare_key(a) for a in live["assets"] if a.get("unverified_origin")}  # type: ignore[index]
        | {_asset_compare_key(a) for a in candidate["assets"] if a.get("unverified_origin")}  # type: ignore[index]
    )

    all_asset_keys = sorted(set(live_assets_by_key) | set(cand_assets_by_key))
    ambiguous_asset_paths: list[str] = []
    broken_on_live_ok_on_candidate: list[str] = []
    ok_on_live_broken_on_candidate: list[str] = []

    for asset_key in all_asset_keys:
        la_list = live_assets_by_key.get(asset_key, [])
        ca_list = cand_assets_by_key.get(asset_key, [])
        if len(la_list) > 1 or len(ca_list) > 1:
            ambiguous_asset_paths.append(asset_key)
            continue
        if len(la_list) == 1 and len(ca_list) == 1:
            la, ca = la_list[0], ca_list[0]
            if la.get("unverified_origin") or ca.get("unverified_origin"):
                continue
            if not la.get("ok") and ca.get("ok"):
                broken_on_live_ok_on_candidate.append(asset_key)
            elif la.get("ok") and not ca.get("ok"):
                ok_on_live_broken_on_candidate.append(asset_key)

    live_err_count = len(live["errors"])  # type: ignore[arg-type]
    cand_err_count = len(candidate["errors"])  # type: ignore[arg-type]
    live_route_errs = sum(1 for r in live_routes.values() if not r.get("ok") and not r.get("unverified_origin"))
    cand_route_errs = sum(1 for r in cand_routes.values() if not r.get("ok") and not r.get("unverified_origin"))
    live_asset_errs = sum(1 for a in live["assets"] if not a.get("ok") and not a.get("unverified_origin"))  # type: ignore[index]
    cand_asset_errs = sum(1 for a in candidate["assets"] if not a.get("ok") and not a.get("unverified_origin"))  # type: ignore[index]
    live_parse_errs = _distinct_malformed_asset_error_count(live)
    cand_parse_errs = _distinct_malformed_asset_error_count(candidate)
    live_non_route_errs = live_asset_errs + live_parse_errs
    cand_non_route_errs = cand_asset_errs + cand_parse_errs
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
            cand_route_errs < live_route_errs
            or (cand_route_errs == live_route_errs and cand_non_route_errs < live_non_route_errs)
        )
        live_better = live_cov and not live_route_regressions and (
            live_route_errs < cand_route_errs
            or (live_route_errs == cand_route_errs and live_non_route_errs < cand_non_route_errs)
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
