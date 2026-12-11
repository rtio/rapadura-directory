#!/usr/bin/env python3
"""Preflight audit for local static site build directories before publishing to Rapadura."""

from __future__ import annotations

import argparse
import codecs
from dataclasses import dataclass, field
from html.parser import HTMLParser
import ipaddress
import json
import math
import os
from pathlib import Path
import posixpath
import re
import shlex
import stat
import sys
import unicodedata
from urllib.parse import SplitResult, quote, unquote, unquote_to_bytes, urljoin, urlsplit, urlunsplit

MAX_FILES_DEFAULT = 20000
MAX_FILE_MB_DEFAULT = 100
MAX_TOTAL_MB_DEFAULT = 100
HOSTED_INLINE_CAP_KB = 512
INLINE_THRESHOLD_KB_DEFAULT = HOSTED_INLINE_CAP_KB
SECRET_SCAN_CHUNK_BYTES = 256 * 1024
MAX_SECRET_PATTERN_CHARS = 255
SECRET_SCAN_OVERLAP_CHARS = MAX_SECRET_PATTERN_CHARS + 64
MAX_HTML_SCAN_BYTES = 5 * 1024 * 1024
MAX_PUNYCODE_NFC_PAYLOAD_CHARS = 128
MAX_IDN_HOST_PREVIEW_CHARS = 120
SYNTHETIC_SITE_ORIGIN = "https://site.invalid"

TEXT_SECRET_SCAN_EXTENSIONS = {
    ".html",
    ".htm",
    ".js",
    ".mjs",
    ".cjs",
    ".css",
    ".json",
    ".txt",
    ".xml",
    ".svg",
    ".md",
    ".yaml",
    ".yml",
    ".webmanifest",
    ".map",
    ".toml",
    ".csv",
}

FORBIDDEN_SERVER_EXTENSIONS = {
    ".php",
    ".phtml",
    ".phar",
    ".cgi",
    ".pl",
    ".py",
    ".rb",
    ".sh",
    ".asp",
    ".aspx",
    ".jsp",
    ".cfm",
}

FORBIDDEN_SERVER_FILENAMES = {
    ".htaccess",
    "wp-config.php",
}

FORBIDDEN_SENSITIVE_EXTENSIONS = {
    ".pem",
    ".key",
    ".p12",
    ".pfx",
    ".sqlite",
    ".sqlite3",
    ".db",
}

FORBIDDEN_SENSITIVE_FILENAMES = {
    "id_rsa",
    "id_ed25519",
    "id_ecdsa",
}

FORBIDDEN_REPO_DIRS = {
    ".git",
    "node_modules",
}

ALLOWED_ENV_EXAMPLES = {
    ".env.example",
    ".env.sample",
    ".env.template",
}

JUNK_OR_LOCK_FILENAMES = {
    ".ds_store",
    "thumbs.db",
    "package-lock.json",
    "pnpm-lock.yaml",
    "yarn.lock",
    "bun.lockb",
}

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

BINARY_ASSET_EXTENSIONS = {
    ".png",
    ".jpg",
    ".jpeg",
    ".gif",
    ".webp",
    ".avif",
    ".ico",
    ".woff",
    ".woff2",
    ".ttf",
    ".otf",
    ".mp4",
    ".webm",
    ".mp3",
    ".wav",
    ".ogg",
    ".m4a",
    ".mov",
    ".pdf",
    ".wasm",
    ".zip",
    ".gz",
    ".tgz",
    ".tar",
    ".bz2",
    ".xz",
    ".7z",
    ".br",
    ".zst",
    ".exe",
    ".dmg",
    ".pkg",
    ".bin",
    ".dat",
}

LOCALHOST_HOSTS = {
    "localhost",
    "127.0.0.1",
    "0.0.0.0",
    "::1",
}

SKIP_URI_SCHEMES = {
    "mailto",
    "tel",
    "javascript",
    "data",
    "blob",
    "sms",
}

IGNORED_BASE_SCHEMES = {
    "data",
    "javascript",
}

SINGLE_DOT_SEGMENTS = {".", "%2e"}
DOUBLE_DOT_SEGMENTS = {"..", ".%2e", "%2e.", "%2e%2e"}

HTML_ASCII_WHITESPACE = frozenset(" \t\n\f\r")
HTML_WHITESPACE_STRIP = " \t\n\f\r"
URL_ASCII_TRIM = "".join(chr(c) for c in range(0x21))
URL_TAB_NEWLINE_STRIP = str.maketrans("", "", "\t\r\n")
FORBIDDEN_DOMAIN_CHARS = frozenset("#/:<>?@[\\]^|%")
IDNA_LABEL_DOTS = frozenset({"\u3002", "\uff0e", "\uff61"})
UTS46_DISALLOWED_BIDI_CONTROLS = frozenset({
    0x061C, 0x200E, 0x200F,
    0x202A, 0x202B, 0x202C, 0x202D, 0x202E,
    0x2066, 0x2067, 0x2068, 0x2069,
})
NON_BLOCKING_BASE_ISSUE_CODES = frozenset({"unvalidated_idn_base_host"})
SRCSET_WIDTH_RE = re.compile(r"^[0-9]+w$")
SRCSET_DENSITY_RE = re.compile(r"^(?:[0-9]+(?:\.[0-9]+)?|\.[0-9]+)(?:[eE][+-]?[0-9]+)?x$")
SRCSET_HEIGHT_RE = re.compile(r"^[0-9]+h$")
SPECIAL_SCHEME_PREFIX_RE = re.compile(r"^https?:", re.IGNORECASE)
URI_SCHEME_PREFIX_RE = re.compile(r"^[A-Za-z][A-Za-z0-9+.-]*:")

GENERATOR_MARKERS: tuple[tuple[str, tuple[str, ...], str], ...] = (
    ("Vite", ("vite.config.ts", "vite.config.js", "vite.config.mjs", "vite.config.cjs", "vite.config.mts"), "dist"),
    ("Astro", ("astro.config.mjs", "astro.config.ts", "astro.config.js", "astro.config.mts"), "dist"),
    ("Next.js (static export)", ("next.config.mjs", "next.config.ts", "next.config.js", "next.config.cjs"), "out"),
    ("Hugo", ("hugo.toml", "hugo.yaml", "hugo.json", "config.toml"), "public"),
    ("Eleventy", ("eleventy.config.js", "eleventy.config.mjs", "eleventy.config.cjs", ".eleventy.js"), "_site"),
    ("Jekyll", ("_config.yml", "_config.yaml"), "_site"),
)

# Constructed dynamically so secret scanners do not false-positive on detector definitions.
# Third tuple element indicates whether a trailing word boundary can be invalidated by subsequent characters.
SECRET_REGEXES: tuple[tuple[str, re.Pattern[str], bool], ...] = (
    ("rapadura_live_token", re.compile(r"rpd_" + r"live_[A-Za-z0-9_-]{8,}"), False),
    ("github_token", re.compile(r"\b(?:gh" + r"[pou]|gh" + r"[sr])_[A-Za-z0-9]{20,251}\b"), True),
    ("github_fine_grained_pat", re.compile(r"\bgithub_" + r"pat_[A-Za-z0-9_]{20,244}\b"), True),
    ("aws_access_key", re.compile(r"\bAK" + r"IA[0-9A-Z]{16}\b"), True),
    ("pem_private_key", re.compile(r"-----BEGIN (?:[A-Z0-9 ]{1,48} )?" + r"PRIVATE KEY-----"), False),
)

HASHED_FILENAME_RE = re.compile(r"(?:^|[._-])[0-9a-fA-F]{6,}(?:[._-]|$)")


@dataclass
class AuditIssue:
    code: str
    message: str
    path: str = ""
    line: int | None = None

    def to_dict(self) -> dict[str, object]:
        item: dict[str, object] = {"code": self.code, "message": self.message}
        if self.path:
            item["path"] = self.path
        if self.line is not None:
            item["line"] = self.line
        return item


@dataclass
class HtmlRef:
    tag: str
    attr: str
    value: str
    line: int


class _LinkExtractor(HTMLParser):
    TAG_ATTRS = {
        "a": ("href",),
        "link": ("href",),
        "script": ("src",),
        "img": ("src",),
        "source": ("src",),
        "video": ("src", "poster"),
        "audio": ("src",),
    }

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.base_href: str | None = None
        self.base_line: int | None = None
        self.refs: list[HtmlRef] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        tag_lower = tag.lower()
        line, _ = self.getpos()
        attr_map = {k.lower(): v for k, v in attrs if k}
        if tag_lower == "base":
            if "href" in attr_map and self.base_href is None:
                self.base_href = (attr_map["href"] or "").strip(URL_ASCII_TRIM)
                self.base_line = line
            return
        target_attrs = self.TAG_ATTRS.get(tag_lower)
        if not target_attrs:
            return
        if tag_lower == "link":
            rel = (attr_map.get("rel") or "").lower().split()
            if any(r in rel for r in ("preconnect", "dns-prefetch")):
                return
        for attr_name in target_attrs:
            val = attr_map.get(attr_name)
            if val is not None:
                self.refs.append(HtmlRef(tag=tag_lower, attr=attr_name, value=val, line=line))
        if tag_lower in ("img", "source"):
            srcset_raw = attr_map.get("srcset")
            if srcset_raw:
                for candidate in _parse_srcset(srcset_raw.strip(HTML_WHITESPACE_STRIP)):
                    self.refs.append(HtmlRef(tag=tag_lower, attr="srcset", value=candidate, line=line))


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
    """Parse WHATWG srcset attribute values respecting ASCII whitespace, commas, and valid descriptors."""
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


@dataclass
class RedirectParseResult:
    errors: list[AuditIssue] = field(default_factory=list)
    warnings: list[AuditIssue] = field(default_factory=list)
    sources: set[str] = field(default_factory=set)
    has_spa_fallback: bool = False


def parse_redirects_text(text: str, rel_path: str = "_redirects") -> RedirectParseResult:
    """Validate Rapadura `_redirects` rules (exact rules + optional single SPA fallback)."""
    result = RedirectParseResult()
    seen_sources: dict[str, int] = {}
    local_edges: dict[str, tuple[str, int]] = {}
    spa_count = 0

    for lineno, raw_line in enumerate(text.splitlines(), start=1):
        stripped = raw_line.strip()
        if not stripped or stripped.startswith("#"):
            continue
        parts = stripped.split()
        if len(parts) not in (2, 3):
            result.errors.append(
                AuditIssue(
                    code="invalid_redirect_syntax",
                    path=rel_path,
                    line=lineno,
                    message=f"Expected 'source target [301|302]' (got {len(parts)} fields)",
                )
            )
            continue

        source, target = parts[0], parts[1]
        status = parts[2] if len(parts) == 3 else "302"

        if source == "/*":
            spa_count += 1
            if parts != ["/*", "/index.html", "200"]:
                result.errors.append(
                    AuditIssue(
                        code="invalid_spa_fallback",
                        path=rel_path,
                        line=lineno,
                        message="SPA wildcard rule must be exact: '/* /index.html 200'",
                    )
                )
            elif spa_count > 1:
                result.errors.append(
                    AuditIssue(
                        code="duplicate_spa_fallback",
                        path=rel_path,
                        line=lineno,
                        message="SPA fallback '/* /index.html 200' may appear at most once",
                    )
                )
            else:
                result.has_spa_fallback = True
            continue

        if "*" in source:
            result.errors.append(
                AuditIssue(
                    code="wildcard_not_supported",
                    path=rel_path,
                    line=lineno,
                    message=f"Wildcards are unsupported outside '/* /index.html 200' (got {source!r})",
                )
            )
            continue

        if status not in ("301", "302"):
            result.errors.append(
                AuditIssue(
                    code="invalid_redirect_status",
                    path=rel_path,
                    line=lineno,
                    message=f"Redirect status must be 301 or 302 (got {status!r})",
                )
            )
            continue

        if not source.startswith("/"):
            result.errors.append(
                AuditIssue(
                    code="invalid_redirect_source",
                    path=rel_path,
                    line=lineno,
                    message=f"Redirect source must start with '/' (got {source!r})",
                )
            )
            continue

        if source == "/_redirects":
            result.errors.append(
                AuditIssue(
                    code="reserved_redirect_source",
                    path=rel_path,
                    line=lineno,
                    message="Source '/_redirects' is reserved and cannot be redirected",
                )
            )
            continue

        if not (target.startswith("/") or target.startswith("http://") or target.startswith("https://")):
            result.errors.append(
                AuditIssue(
                    code="invalid_redirect_target",
                    path=rel_path,
                    line=lineno,
                    message=f"Redirect target must start with '/', 'http://', or 'https://' (got {target!r})",
                )
            )
            continue

        if target.startswith("//"):
            result.errors.append(
                AuditIssue(
                    code="invalid_redirect_target",
                    path=rel_path,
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
            result.errors.append(
                AuditIssue(
                    code="invalid_redirect_target",
                    path=rel_path,
                    line=lineno,
                    message=f"Malformed redirect target {target!r}: {exc}",
                )
            )
            continue
        if target.startswith(("http://", "https://")) and not parsed_target.netloc:
            result.errors.append(
                AuditIssue(
                    code="invalid_redirect_target",
                    path=rel_path,
                    line=lineno,
                    message=f"External redirect target missing host: {target!r}",
                )
            )
            continue

        if source in seen_sources:
            result.errors.append(
                AuditIssue(
                    code="duplicate_redirect_source",
                    path=rel_path,
                    line=lineno,
                    message=f"Duplicate redirect source {source!r} (first seen on line {seen_sources[source]})",
                )
            )
            continue

        seen_sources[source] = lineno
        result.sources.add(source)

        is_local_target = target.startswith("/") and not parsed_target.netloc
        if is_local_target and parsed_target.path == source:
            result.errors.append(
                AuditIssue(
                    code="redirect_self_loop",
                    path=rel_path,
                    line=lineno,
                    message=f"Self-redirect detected for {source!r}",
                )
            )
            continue

        if is_local_target:
            local_edges[source] = (parsed_target.path, lineno)

    # Detect multi-hop cycles among local redirects in O(N) edge visits.
    checked: set[str] = set()
    for start_node in sorted(local_edges):
        if start_node in checked:
            continue
        in_walk: set[str] = set()
        curr = start_node
        while curr in local_edges:
            if curr in checked:
                break
            if curr in in_walk:
                break
            in_walk.add(curr)
            nxt, line_no = local_edges[curr]
            if nxt in in_walk:
                result.errors.append(
                    AuditIssue(
                        code="redirect_cycle",
                        path=rel_path,
                        line=line_no,
                        message=f"Redirect cycle detected involving {curr!r} -> {nxt!r}",
                    )
                )
                break
            if nxt in checked:
                break
            curr = nxt
        checked.update(in_walk)

    return result


def detect_site_directory(base_dir: Path) -> tuple[str | None, Path]:
    """Detect common static generator build directory under base_dir."""
    if not base_dir.is_dir():
        return None, base_dir
    for framework, markers, out_rel in GENERATOR_MARKERS:
        if any((base_dir / marker).is_file() for marker in markers):
            return framework, base_dir / out_rel
    if (base_dir / "index.html").is_file():
        return "Plain static folder", base_dir
    return None, base_dir


def _scan_file_secrets(
    file_p: Path,
    rel_path: str,
    ext_lower: str,
    errors: list[AuditIssue],
    warnings: list[AuditIssue],
) -> bool:
    """Stream text files in bounded chunks so large bundles cannot bypass secret scanning.

    Returns True only when the file was read cleanly as NUL-free valid UTF-8 text.
    """
    is_known_text = ext_lower in TEXT_SECRET_SCAN_EXTENSIONS or Path(rel_path).name == "_redirects"
    decoder = codecs.getincrementaldecoder("utf-8")(errors="strict")
    line_no = 1
    line_base_char = 0
    tail = ""
    prev_char = ""
    reported_findings: set[tuple[str, int, int]] = set()

    def _scan_segment(
        segment: str,
        lineno: int,
        seg_base_char: int,
        *,
        prev_c: str = "",
        is_complete_line: bool = True,
    ) -> None:
        prefix_len = len(prev_c)
        buf = prev_c + segment
        for secret_kind, regex, needs_right_boundary in SECRET_REGEXES:
            for match in regex.finditer(buf):
                if match.start() < prefix_len:
                    continue
                if needs_right_boundary and not is_complete_line and match.end() >= len(buf):
                    continue
                key = (secret_kind, lineno, seg_base_char + match.start() - prefix_len)
                if key in reported_findings:
                    continue
                reported_findings.add(key)
                errors.append(
                    AuditIssue(
                        code="secret_detected",
                        path=rel_path,
                        line=lineno,
                        message=f"Potential secret ({secret_kind}) must never be published in static assets",
                    )
                )

    try:
        with file_p.open("rb") as fh:
            while True:
                chunk = fh.read(SECRET_SCAN_CHUNK_BYTES)
                eof = len(chunk) == 0
                if b"\x00" in chunk:
                    if is_known_text:
                        warnings.append(
                            AuditIssue(
                                code="secret_scan_skipped",
                                path=rel_path,
                                message="Contains NUL bytes; skipped text secret scan",
                            )
                        )
                    return False
                try:
                    decoded = decoder.decode(chunk, final=eof)
                except UnicodeDecodeError:
                    if is_known_text:
                        warnings.append(
                            AuditIssue(
                                code="secret_scan_skipped",
                                path=rel_path,
                                message="Non-UTF-8 content in text asset; skipped secret scan",
                            )
                        )
                    return False

                combined = tail + decoded
                if "\n" in combined:
                    parts = combined.split("\n")
                    for line_text in parts[:-1]:
                        if line_text.endswith("\r"):
                            line_text = line_text[:-1]
                        _scan_segment(line_text, line_no, line_base_char, prev_c=prev_char, is_complete_line=True)
                        line_no += 1
                        line_base_char = 0
                        prev_char = ""
                    combined = parts[-1]

                if not eof and len(combined) > SECRET_SCAN_CHUNK_BYTES:
                    keep = min(SECRET_SCAN_OVERLAP_CHARS, len(combined))
                    scan_prefix_end = len(combined) - keep
                    # Defer matches ending at the unread chunk edge until the next chunk/EOF provides the real boundary char.
                    _scan_segment(combined, line_no, line_base_char, prev_c=prev_char, is_complete_line=False)
                    if scan_prefix_end > 0:
                        prev_char = combined[scan_prefix_end - 1]
                    combined = combined[scan_prefix_end:]
                    line_base_char += scan_prefix_end

                tail = combined
                if eof:
                    if tail:
                        _scan_segment(tail, line_no, line_base_char, prev_c=prev_char, is_complete_line=True)
                    return True
    except OSError as exc:
        warnings.append(
            AuditIssue(
                code="secret_scan_skipped",
                path=rel_path,
                message=f"Could not read file for secret scanning ({exc}); verify separately before upload",
            )
        )
        return False


def _safe_display_path(rel_path: str) -> str:
    try:
        rel_path.encode("utf-8")
        return rel_path
    except UnicodeEncodeError:
        try:
            return os.fsencode(rel_path).decode("utf-8", errors="backslashreplace")
        except UnicodeEncodeError:
            return rel_path.encode("utf-8", errors="backslashreplace").decode("ascii")


def _normalize_encoded_dot_segments(path: str) -> str:
    if "%" not in path:
        return path
    segs = path.split("/")
    changed = False
    out: list[str] = []
    for seg in segs:
        seg_lower = seg.lower()
        if seg_lower in SINGLE_DOT_SEGMENTS:
            out.append(".")
            changed = True
        elif seg_lower in DOUBLE_DOT_SEGMENTS:
            out.append("..")
            changed = True
        else:
            out.append(seg)
    return "/".join(out) if changed else path


def _doc_url_for_rel_path(html_rel: str) -> str:
    return f"{SYNTHETIC_SITE_ORIGIN}/{quote(html_rel, safe='/')}"


@dataclass(frozen=True)
class _PreparedDocumentBase:
    doc_url: str
    doc_path: str
    base_url: str
    base_parts: SplitResult
    base_dir_depth: int
    base_is_external: bool
    base_is_opaque: bool


def _parse_ipv4_number(part: str) -> int | None:
    """WHATWG URL §3.5.4 IPv4 number parser (returns int, or None on syntax error)."""
    if not part:
        return None
    radix = 10
    digits = part
    if len(digits) >= 2 and digits[:2].lower() == "0x":
        digits = digits[2:]
        radix = 16
        if not digits:
            return 0
    elif len(digits) >= 2 and digits[0] == "0":
        digits = digits[1:]
        radix = 8
    if radix == 8:
        if not all("0" <= ch <= "7" for ch in digits):
            return None
    elif radix == 10:
        if not all("0" <= ch <= "9" for ch in digits):
            return None
    else:
        if not all(ch in "0123456789abcdefABCDEF" for ch in digits):
            return None
    trimmed = digits.lstrip("0")
    if not trimmed:
        return 0
    # Any valid 32-bit IPv4 value fits within 11 octal digits (0o37777777777 == 2**32 - 1).
    if len(trimmed) > 11:
        return 1 << 32
    return int(trimmed, radix)


def _ends_in_a_number(ascii_domain: str) -> bool:
    """WHATWG URL §3.5.3 ends-in-a-number checker."""
    parts = ascii_domain.split(".")
    if parts[-1] == "":
        if len(parts) == 1:
            return False
        parts.pop()
    last = parts[-1]
    if last and all("0" <= ch <= "9" for ch in last):
        return True
    return _parse_ipv4_number(last) is not None


def _parse_whatwg_ipv4(ascii_domain: str) -> ipaddress.IPv4Address | None:
    """WHATWG URL §3.5.5 IPv4 parser (assumes _ends_in_a_number(ascii_domain) is True)."""
    parts = ascii_domain.split(".")
    if parts[-1] == "" and len(parts) > 1:
        parts.pop()
    if len(parts) > 4:
        return None
    numbers: list[int] = []
    for part in parts:
        num = _parse_ipv4_number(part)
        if num is None:
            return None
        numbers.append(num)
    if any(n > 255 for n in numbers[:-1]):
        return None
    if numbers[-1] >= 256 ** (5 - len(numbers)):
        return None
    ipv4 = numbers.pop()
    for counter, n in enumerate(numbers):
        ipv4 += n * (256 ** (3 - counter))
    return ipaddress.IPv4Address(ipv4)


def _is_uts46_ignored(cp: int) -> bool:
    return (
        cp in (0x00AD, 0x034F, 0x115F, 0x1160, 0x200B, 0x3164, 0xFEFF, 0xFFA0)
        or (0x17B4 <= cp <= 0x17B5)
        or (0x180B <= cp <= 0x180F)
        or (0x2060 <= cp <= 0x2064)
        or (0x206A <= cp <= 0x206F)
        or (0xFE00 <= cp <= 0xFE0F)
        or (0x1BCA0 <= cp <= 0x1BCA3)
        or (0x1D173 <= cp <= 0x1D17A)
        or (0xE0100 <= cp <= 0xE01EF)
    )


UTS46_ASCII_SINGLETONS: dict[int, str] = {
    0xA7F1: "s",
    0xA7F2: "c",
    0xA7F3: "f",
    0xA7F4: "q",
    0x107A5: "q",
}


def _uts46_ascii_fallback(cp: int) -> str | None:
    """Unicode 14-16 NFKC-to-ASCII mappings missing from older Python unicodedata (e.g. Python 3.9)."""
    if 0x1CCD6 <= cp <= 0x1CCEF:
        return chr(ord("a") + (cp - 0x1CCD6))
    if 0x1CCF0 <= cp <= 0x1CCF9:
        return chr(ord("0") + (cp - 0x1CCF0))
    return UTS46_ASCII_SINGLETONS.get(cp)


def _normalize_domain_host(decoded_host: str) -> str | None:
    """Normalize browser-equivalent domain chars and reject universally disallowed UTS #46 code points."""
    out: list[str] = []
    for ch in decoded_host:
        cp = ord(ch)
        if cp <= 0x20 or cp == 0x7F or ch in FORBIDDEN_DOMAIN_CHARS:
            return None
        if cp == 0xFFFD or (0xFDD0 <= cp <= 0xFDEF) or ((cp & 0xFFFF) in (0xFFFE, 0xFFFF)):
            return None
        if cp in UTS46_DISALLOWED_BIDI_CONTROLS:
            return None
        if _is_uts46_ignored(cp):
            continue
        if ch in IDNA_LABEL_DOTS:
            out.append(".")
            continue
        ascii_mapped = _uts46_ascii_fallback(cp)
        if ascii_mapped is not None:
            out.append(ascii_mapped)
            continue
        if cp >= 0x80:
            cat = unicodedata.category(ch)
            if cat in ("Cc", "Co", "Cs", "Zl", "Zp", "Zs"):
                return None
            mapped = unicodedata.normalize("NFKC", ch)
            if any(ord(c) <= 0x20 or ord(c) == 0x7F or c in FORBIDDEN_DOMAIN_CHARS for c in mapped):
                return None
            if "." in mapped:
                return None
            out.append(mapped)
        else:
            out.append(ch)
    normalized = "".join(out)
    return normalized if normalized else None


def _is_invalid_decoded_ace_cp(cp: int) -> bool:
    """Return True when a non-ASCII code point decoded from Punycode is disallowed in an A-label."""
    if 0xD800 <= cp <= 0xDFFF:
        return True
    if cp == 0xFFFD or (0xFDD0 <= cp <= 0xFDEF) or ((cp & 0xFFFF) in (0xFFFE, 0xFFFF)):
        return True
    if cp in UTS46_DISALLOWED_BIDI_CONTROLS or _is_uts46_ignored(cp) or _uts46_ascii_fallback(cp) is not None:
        return True
    ch = chr(cp)
    if ch in IDNA_LABEL_DOTS:
        return True
    if unicodedata.category(ch) in ("Cc", "Co", "Cs", "Zl", "Zp", "Zs"):
        return True
    return unicodedata.normalize("NFKC", ch) != ch


def _validate_ace_label(label: str) -> str:
    """Validate a lowercased `xn--` ACE label in O(N) time against RFC 3492 + core UTS #46 rules.

    Returns "invalid" when provably rejected by browser UTS #46 / RFC 3492 ToASCII,
    or "unvalidated" when structurally valid Punycode (or a label containing code points
    unassigned in local Python Unicode tables) still requires browser UTS #46 validation.
    """
    payload = label[4:]
    if not payload or payload.endswith("-") or ("0" <= payload[-1] <= "9"):
        return "invalid"
    if not payload.isascii():
        # Code points with category "Cn" (unassigned in older local Python Unicode tables,
        # e.g. U+1CCD6 in Python 3.9) may map to ASCII in newer browsers; reject when an
        # assigned local non-ASCII character remains or when the trailing ASCII suffix
        # after the last delimiter/unassigned character contains non-base36 syntax errors.
        last_boundary = -1
        for pos, ch in enumerate(payload):
            if ord(ch) >= 0x80:
                if unicodedata.category(ch) != "Cn":
                    return "invalid"
                last_boundary = pos
            elif ch == "-":
                last_boundary = pos
        for ch in payload[last_boundary + 1 :]:
            if not (("a" <= ch <= "z") or ("0" <= ch <= "9")):
                return "invalid"
        return "unvalidated"
    basic, _, ext = payload.rpartition("-")
    if not ext:
        return "invalid"
    out_len = len(basic)
    leading_cp = ord(basic[0]) if basic else None
    chars: list[str] | None = list(basic) if len(payload) <= MAX_PUNYCODE_NFC_PAYLOAD_CHARS else None
    n = 128
    i = 0
    bias = 72
    idx = 0
    ext_len = len(ext)
    prev_checked_n = -1
    while idx < ext_len:
        oldi = i
        w = 1
        k = 36
        max_i = (0x10FFFF - n + 1) * (out_len + 1) - 1
        while True:
            if idx >= ext_len:
                return "invalid"
            ch = ext[idx]
            idx += 1
            if "a" <= ch <= "z":
                digit = ord(ch) - 97
            elif "0" <= ch <= "9":
                digit = ord(ch) - 22
            else:
                return "invalid"
            if digit > (max_i - i) // w:
                return "invalid"
            i += digit * w
            if k <= bias:
                t = 1
            elif k >= bias + 26:
                t = 26
            else:
                t = k - bias
            if digit < t:
                break
            w *= 36 - t
            k += 36
        out_len += 1
        delta = (i - oldi) // 700 if oldi == 0 else (i - oldi) >> 1
        delta += delta // out_len
        bk = 0
        while delta > 455:
            delta //= 35
            bk += 36
        bias = bk + (36 * delta) // (delta + 38)
        n += i // out_len
        i %= out_len
        if n != prev_checked_n:
            if _is_invalid_decoded_ace_cp(n):
                return "invalid"
            prev_checked_n = n
        if i == 0:
            leading_cp = n
        if chars is not None:
            chars.insert(i, chr(n))
        i += 1
    if leading_cp is not None and unicodedata.category(chr(leading_cp)).startswith("M"):
        return "invalid"
    if chars is not None:
        decoded = "".join(chars)
        if unicodedata.normalize("NFC", decoded) != decoded:
            return "invalid"
    return "unvalidated"


def _format_idn_host_preview(decoded_host: str) -> str:
    """Return a bounded, ASCII-safe preview of a decoded host for diagnostic messages."""
    prefix = decoded_host[:MAX_IDN_HOST_PREVIEW_CHARS]
    truncated = len(decoded_host) > MAX_IDN_HOST_PREVIEW_CHARS
    rendered = ascii(prefix)
    if len(rendered) > MAX_IDN_HOST_PREVIEW_CHARS + 2:
        used = 0
        end = 0
        for idx, ch in enumerate(prefix):
            ch_len = 2 if ch == "'" else len(ascii(ch)) - 2
            if used + ch_len > MAX_IDN_HOST_PREVIEW_CHARS and idx > 0:
                break
            used += ch_len
            end = idx + 1
        rendered = ascii(prefix[:end])
        truncated = truncated or end < len(prefix)
    if truncated:
        return f"{rendered}... (truncated, {len(decoded_host)} chars)"
    return rendered


def _unvalidated_idn_base_issue(decoded_host: str) -> AuditIssue:
    host_preview = _format_idn_host_preview(decoded_host)
    return AuditIssue(
        code="unvalidated_idn_base_host",
        message=(
            f"Cannot validate non-ASCII or Punycode <base href> host {host_preview} without browser UTS #46 "
            "non-transitional IDNA tables; dependent relative link checks under this base are incomplete - "
            "verify host validity and relative URLs in a browser before deploying"
        ),
    )


def _validate_http_authority(
    parsed_parts: SplitResult,
    base_href: str,
    doc_url: str,
) -> tuple[str, bool, AuditIssue | None]:
    try:
        _ = parsed_parts.port
        raw_host = parsed_parts.hostname or ""
    except ValueError as exc:
        return doc_url, False, AuditIssue(code="malformed_url", message=f"Malformed <base href> {base_href!r}: {exc}")
    if not raw_host:
        return doc_url, False, AuditIssue(code="malformed_url", message=f"Malformed <base href> {base_href!r}: invalid host")
    _, _, hostport = parsed_parts.netloc.rpartition("@")
    if hostport.startswith("["):
        if "%" in raw_host:
            return doc_url, False, AuditIssue(code="malformed_url", message=f"Malformed <base href> {base_href!r}: invalid IPv6 zone identifier")
        try:
            addr = ipaddress.IPv6Address(raw_host)
        except ValueError as exc:
            return doc_url, False, AuditIssue(code="malformed_url", message=f"Malformed <base href> {base_href!r}: {exc}")
        is_local = (
            addr.compressed in LOCALHOST_HOSTS
            or addr.is_loopback
            or addr.is_unspecified
            or (addr.ipv4_mapped is not None and (addr.ipv4_mapped.is_loopback or addr.ipv4_mapped.is_unspecified))
        )
        if is_local:
            return doc_url, True, AuditIssue(
                code="localhost_reference",
                message=f"<base href> points to local host ({base_href!r}), which will fail in production",
            )
        return doc_url, True, None

    raw_host_cased = hostport.partition(":")[0]
    try:
        decoded_host = unquote_to_bytes(raw_host_cased).decode("utf-8")
    except UnicodeDecodeError as exc:
        return doc_url, False, AuditIssue(code="malformed_url", message=f"Malformed <base href> {base_href!r}: {exc}")
    normalized_host = _normalize_domain_host(decoded_host)
    if normalized_host is None:
        return doc_url, False, AuditIssue(code="malformed_url", message=f"Malformed <base href> {base_href!r}: invalid host")
    lowered_host = normalized_host.lower()
    used_fallback_mapping = (not decoded_host.isascii()) and any(
        _uts46_ascii_fallback(ord(ch)) is not None for ch in decoded_host
    )
    if _ends_in_a_number(lowered_host):
        ipv4_addr = _parse_whatwg_ipv4(lowered_host)
        if ipv4_addr is None:
            return doc_url, False, AuditIssue(code="malformed_url", message=f"Malformed <base href> {base_href!r}: invalid IPv4 host")
        if ipv4_addr.is_loopback or ipv4_addr.is_unspecified:
            return doc_url, True, AuditIssue(
                code="localhost_reference",
                message=f"<base href> points to local host ({base_href!r}), which will fail in production",
            )
        if used_fallback_mapping:
            return doc_url, True, _unvalidated_idn_base_issue(decoded_host)
        return doc_url, True, None
    has_unvalidated_ace = False
    if not decoded_host.isascii():
        for label in lowered_host.split("."):
            if not label:
                continue
            if label.startswith("xn--"):
                if _validate_ace_label(label) == "invalid":
                    return (
                        doc_url,
                        False,
                        AuditIssue(code="malformed_url", message=f"Malformed <base href> {base_href!r}: invalid Punycode host label"),
                    )
                has_unvalidated_ace = True
            elif unicodedata.category(label[0]).startswith("M"):
                return (
                    doc_url,
                    False,
                    AuditIssue(
                        code="malformed_url",
                        message=f"Malformed <base href> {base_href!r}: invalid leading combining mark in host label",
                    ),
                )
    if lowered_host in LOCALHOST_HOSTS or lowered_host == "localhost.":
        return doc_url, True, AuditIssue(
            code="localhost_reference",
            message=f"<base href> points to local host ({base_href!r}), which will fail in production",
        )
    if not decoded_host.isascii() and (not lowered_host.isascii() or has_unvalidated_ace or used_fallback_mapping):
        return doc_url, True, _unvalidated_idn_base_issue(decoded_host)
    return doc_url, True, None


def _normalize_special_scheme_base(raw_url: str) -> str:
    """Normalize WHATWG special-scheme tabs/newlines, backslashes, and surplus authority slashes before urlsplit()."""
    raw_url = raw_url.translate(URL_TAB_NEWLINE_STRIP)
    cut = len(raw_url)
    for sep in ("?", "#"):
        idx = raw_url.find(sep)
        if idx != -1 and idx < cut:
            cut = idx
    head = raw_url[:cut].replace("\\", "/")
    tail = raw_url[cut:]
    m = SPECIAL_SCHEME_PREFIX_RE.match(head)
    if m:
        scheme = m.group(0).lower()
        rest = head[m.end() :]
        if scheme == "http:":
            return "http://" + rest.lstrip("/") + tail
        if rest.startswith("//"):
            return "https://" + rest.lstrip("/") + tail
        return scheme + rest + tail
    if head.startswith("//"):
        return "//" + head.lstrip("/") + tail
    return head + tail


def _resolve_document_base(
    base_href: str | None,
    html_rel: str,
    *,
    doc_url: str | None = None,
) -> tuple[str, bool, AuditIssue | None]:
    """Resolve an HTML document's optional <base href> into a site-relative base URL."""
    doc_url = doc_url or _doc_url_for_rel_path(html_rel)
    doc_dir = posixpath.dirname(html_rel)
    if base_href is None:
        return doc_url, False, None
    trimmed = base_href.strip(URL_ASCII_TRIM).translate(URL_TAB_NEWLINE_STRIP)
    if not trimmed or "{{" in trimmed or "${" in trimmed:
        return doc_url, False, None
    if SPECIAL_SCHEME_PREFIX_RE.match(trimmed) or not URI_SCHEME_PREFIX_RE.match(trimmed):
        trimmed = _normalize_special_scheme_base(trimmed)
    try:
        parts = urlsplit(trimmed)
    except ValueError as exc:
        return doc_url, False, AuditIssue(code="malformed_url", message=f"Malformed <base href> {base_href!r}: {exc}")

    scheme_lower = parts.scheme.lower()
    if scheme_lower in IGNORED_BASE_SCHEMES:
        return doc_url, False, None

    stripped_scheme_prefix = False
    if scheme_lower == "https" and not parts.netloc:
        if trimmed.lower().startswith("https://"):
            return doc_url, False, AuditIssue(code="malformed_url", message=f"Malformed <base href> {base_href!r}: missing host")
        # Same-scheme relative reference against the HTTPS site origin (RFC 3986 / WHATWG URL).
        stripped_scheme_prefix = True
    elif scheme_lower == "http" and not parts.netloc:
        return doc_url, False, AuditIssue(code="malformed_url", message=f"Malformed <base href> {base_href!r}: missing host")
    elif scheme_lower in ("http", "https"):
        return _validate_http_authority(parts, base_href, doc_url)
    elif parts.scheme:
        if parts.netloc:
            host = (parts.hostname or "").lower()
            if host in LOCALHOST_HOSTS:
                return doc_url, True, AuditIssue(
                    code="localhost_reference",
                    message=f"<base href> points to local host ({base_href!r}), which will fail in production",
                )
            return doc_url, True, None
        return trimmed, False, None

    if not parts.scheme and trimmed.startswith("//") and not parts.netloc:
        return doc_url, False, AuditIssue(code="malformed_url", message=f"Malformed <base href> {base_href!r}: missing host")

    if parts.netloc:
        return _validate_http_authority(parts, base_href, doc_url)

    path_only = _normalize_encoded_dot_segments(parts.path)
    if path_only:
        if path_only.startswith("/"):
            raw_parts = [seg for seg in path_only.split("/") if seg and seg != "."]
            depth = 0
            for seg in raw_parts:
                if seg == "..":
                    depth -= 1
                    if depth < 0:
                        return doc_url, False, AuditIssue(
                            code="path_traversal",
                            message=f"<base href> {base_href!r} escapes site root with '..'",
                        )
                else:
                    depth += 1
        else:
            base_parts = [seg for seg in doc_dir.split("/") if seg and seg != "."]
            rel_parts = [seg for seg in path_only.split("/") if seg and seg != "."]
            depth = len(base_parts)
            for seg in rel_parts:
                if seg == "..":
                    depth -= 1
                    if depth < 0:
                        return doc_url, False, AuditIssue(
                            code="path_traversal",
                            message=f"Relative <base href> {base_href!r} escapes site root with '..'",
                        )
                else:
                    depth += 1

    if stripped_scheme_prefix or path_only != parts.path:
        safe_join_path = path_only
        if safe_join_path and not safe_join_path.startswith("/") and ":" in safe_join_path.split("/", 1)[0]:
            safe_join_path = "./" + safe_join_path
        join_target = urlunsplit(("", "", safe_join_path, parts.query, parts.fragment))
    else:
        join_target = trimmed
    try:
        resolved_base_url = urljoin(doc_url, join_target)
        urlsplit(resolved_base_url)
    except ValueError as exc:
        return doc_url, False, AuditIssue(code="malformed_url", message=f"Malformed <base href> {base_href!r}: {exc}")
    return resolved_base_url, False, None


def _prepare_document_base(
    base_href: str | None,
    html_rel: str,
    *,
    doc_url: str | None = None,
) -> tuple[_PreparedDocumentBase, AuditIssue | None]:
    resolved_doc_url = doc_url or _doc_url_for_rel_path(html_rel)
    base_url, base_is_external, base_issue = _resolve_document_base(base_href, html_rel, doc_url=resolved_doc_url)
    doc_path = urlsplit(resolved_doc_url).path
    base_parts = urlsplit(base_url)
    base_is_opaque = (not base_is_external) and (base_parts.scheme.lower() not in ("http", "https") or not base_parts.netloc)
    if base_is_external or base_is_opaque:
        base_dir_depth = 0
    else:
        base_dir_path = base_parts.path if base_parts.path.endswith("/") else posixpath.dirname(base_parts.path)
        base_dir_depth = sum(1 for seg in base_dir_path.split("/") if seg and seg != ".")
    return (
        _PreparedDocumentBase(
            doc_url=resolved_doc_url,
            doc_path=doc_path,
            base_url=base_url,
            base_parts=base_parts,
            base_dir_depth=base_dir_depth,
            base_is_external=base_is_external,
            base_is_opaque=base_is_opaque,
        ),
        base_issue,
    )


def _normalize_candidate_paths(
    raw_ref: str,
    html_rel: str,
    redirect_sources: set[str],
    has_spa_fallback: bool,
    tag: str,
    exact_files: set[str],
    lower_map: dict[str, str],
    *,
    base_url: str | None = None,
    base_is_external: bool = False,
    prepared_base: _PreparedDocumentBase | None = None,
) -> tuple[str, AuditIssue | None]:
    """Resolve one local HTML reference against exact-case files and Rapadura clean URLs."""
    ref = raw_ref.strip(URL_ASCII_TRIM)
    if "{{" in ref or "${" in ref:
        return "skip", None

    try:
        parts = urlsplit(ref)
    except ValueError as exc:
        return "error", AuditIssue(
            code="malformed_url",
            message=f"Malformed URL reference {ref!r}: {exc}",
        )
    if parts.scheme:
        scheme = parts.scheme.lower()
        if scheme in SKIP_URI_SCHEMES:
            return "skip", None
        host = (parts.hostname or "").lower()
        if host in LOCALHOST_HOSTS:
            return "error", AuditIssue(
                code="localhost_reference",
                message=f"Reference points to local host ({ref!r}), which will fail in production",
            )
        if scheme in ("http", "https"):
            return "skip", None
        return "skip", None

    if parts.netloc:
        host = (parts.hostname or "").lower()
        if host in LOCALHOST_HOSTS:
            return "error", AuditIssue(
                code="localhost_reference",
                message=f"Reference points to local host ({ref!r}), which will fail in production",
            )
        return "skip", None

    if prepared_base is not None:
        if prepared_base.base_is_external:
            return "skip", None
        if prepared_base.base_is_opaque:
            if not parts.path and not parts.query:
                return "skip", None
            return "error", AuditIssue(
                code="unresolvable_opaque_base",
                message=f"Reference {ref!r} cannot resolve against opaque <base href> {prepared_base.base_url!r}",
            )
        doc_path = prepared_base.doc_path
        effective_base_url = prepared_base.base_url
        base_parts = prepared_base.base_parts
        base_dir_depth = prepared_base.base_dir_depth
    else:
        if base_is_external:
            return "skip", None

        doc_url = _doc_url_for_rel_path(html_rel)
        effective_base_url = base_url or doc_url
        try:
            base_parts = urlsplit(effective_base_url)
        except ValueError as exc:
            return "error", AuditIssue(
                code="malformed_url",
                message=f"Malformed <base href> {effective_base_url!r}: {exc}",
            )

        if base_parts.scheme.lower() not in ("http", "https") or not base_parts.netloc:
            if not parts.path and not parts.query:
                return "skip", None
            return "error", AuditIssue(
                code="unresolvable_opaque_base",
                message=f"Reference {ref!r} cannot resolve against opaque <base href> {effective_base_url!r}",
            )

        norm_base_path = _normalize_encoded_dot_segments(base_parts.path)
        if norm_base_path != base_parts.path:
            try:
                effective_base_url = urljoin(
                    doc_url,
                    urlunsplit((base_parts.scheme, base_parts.netloc, norm_base_path, base_parts.query, base_parts.fragment)),
                )
                base_parts = urlsplit(effective_base_url)
            except ValueError as exc:
                return "error", AuditIssue(
                    code="malformed_url",
                    message=f"Malformed <base href> {effective_base_url!r}: {exc}",
                )
        doc_path = urlsplit(doc_url).path
        base_dir_path = base_parts.path if base_parts.path.endswith("/") else posixpath.dirname(base_parts.path)
        base_dir_depth = sum(1 for seg in base_dir_path.split("/") if seg and seg != ".")

    path_only = _normalize_encoded_dot_segments(parts.path)
    if not path_only:
        if base_parts.path == doc_path:
            return "skip", None
        target_path = base_parts.path
    else:
        if path_only.startswith("/"):
            raw_parts = [seg for seg in path_only.split("/") if seg and seg != "."]
            depth = 0
            for seg in raw_parts:
                if seg == "..":
                    depth -= 1
                    if depth < 0:
                        return "error", AuditIssue(
                            code="path_traversal",
                            message=f"Reference {ref!r} escapes site root with '..'",
                        )
                else:
                    depth += 1
        else:
            rel_parts = [seg for seg in path_only.split("/") if seg and seg != "."]
            depth = base_dir_depth
            for seg in rel_parts:
                if seg == "..":
                    depth -= 1
                    if depth < 0:
                        return "error", AuditIssue(
                            code="path_traversal",
                            message=f"Relative reference {ref!r} escapes site root with '..'",
                        )
                else:
                    depth += 1
        join_target = ref if path_only == parts.path else urlunsplit((parts.scheme, parts.netloc, path_only, parts.query, parts.fragment))
        try:
            resolved_parts = urlsplit(urljoin(effective_base_url, join_target))
        except ValueError as exc:
            return "error", AuditIssue(
                code="malformed_url",
                message=f"Malformed URL reference {ref!r}: {exc}",
            )
        target_path = resolved_parts.path

    is_dir_ref = target_path.endswith("/") or target_path in ("", "/")
    fs_rel = unquote(target_path).strip("/")
    if fs_rel == "_redirects":
        return "error", AuditIssue(
            code="broken_local_reference",
            message="Reference points to '/_redirects', which Rapadura never serves publicly",
        )

    candidates: list[str] = []
    if is_dir_ref:
        candidates.append("index.html" if not fs_rel else f"{fs_rel}/index.html")
    else:
        candidates.append(fs_rel)
        if not fs_rel.endswith(".html"):
            candidates.append(f"{fs_rel}.html")
        candidates.append(f"{fs_rel}/index.html")

    slash_path = "/" + fs_rel
    if (
        target_path in redirect_sources
        or slash_path in redirect_sources
        or (is_dir_ref and fs_rel and f"/{fs_rel}/" in redirect_sources)
    ):
        return "ok", None

    for cand in candidates:
        if cand in exact_files:
            return "ok", None

    for cand in candidates:
        matched = lower_map.get(cand.lower())
        if matched is not None and matched != cand:
            return "error", AuditIssue(
                code="case_mismatch",
                message=(
                    f"Case mismatch for {ref!r}: HTML references {cand!r} but disk has {matched!r} "
                    "(works on macOS/Windows, returns 404 on Linux)"
                ),
            )

    ext = posixpath.splitext(fs_rel)[1].lower()
    if has_spa_fallback and tag == "a" and ext not in STATIC_ASSET_EXTENSIONS:
        return "ok", None

    return "error", AuditIssue(
        code="broken_local_reference",
        message=f"Broken local reference {ref!r} (no matching file at {candidates[0]!r})",
    )


def _estimate_inline_mcp_request_bytes(site_dir: Path, rel_files: list[str]) -> int | None:
    """Measure the serialized JSON-RPC publish_site payload size including envelope and JSON escaping."""
    inline_files: list[dict[str, str]] = []
    for rel_file in rel_files:
        try:
            content = (site_dir / rel_file).read_bytes().decode("utf-8")
        except (OSError, UnicodeDecodeError):
            return None
        inline_files.append({"path": rel_file, "content": content})
    payload = {
        "jsonrpc": "2.0",
        "id": 1,
        "method": "tools/call",
        "params": {
            "name": "publish_site",
            "arguments": {
                "site": "a" * 63,
                "request_key": "00000000-0000-0000-0000-000000000000",
                "files": inline_files,
            },
        },
    }
    return len(json.dumps(payload, separators=(",", ":"), ensure_ascii=False).encode("utf-8"))


def audit_site(
    site_dir: Path,
    *,
    max_files: int = MAX_FILES_DEFAULT,
    max_file_mb: int = MAX_FILE_MB_DEFAULT,
    max_total_mb: int = MAX_TOTAL_MB_DEFAULT,
    inline_threshold_kb: int = INLINE_THRESHOLD_KB_DEFAULT,
    detected_framework: str | None = None,
) -> dict[str, object]:
    """Run full preflight audit against a static output directory."""
    errors: list[AuditIssue] = []
    warnings: list[AuditIssue] = []

    site_dir_raw = str(site_dir)
    try:
        site_dir_raw.encode("utf-8")
        site_dir_is_utf8 = True
    except UnicodeEncodeError:
        site_dir_is_utf8 = False
    display_site_dir = site_dir_raw if site_dir_is_utf8 else _safe_display_path(site_dir_raw)

    if site_dir.is_symlink():
        msg = f"Site root must not be a symlink: {display_site_dir}"
        errors.append(AuditIssue(code="symlink_forbidden", path=display_site_dir, message="Site root must not be a symlink"))
        return {
            "ok": False,
            "site_dir": site_dir_raw,
            "detected_framework": detected_framework,
            "summary": {"file_count": 0, "total_bytes": 0, "binary_count": 0},
            "transport_recommendation": {"mode": "unavailable", "reason": msg},
            "errors": [e.to_dict() for e in errors],
            "warnings": [],
        }

    if not site_dir.exists() or not site_dir.is_dir():
        msg = f"Static site directory not found: {display_site_dir}"
        if detected_framework:
            msg += f" (detected {detected_framework}; run your build command first)"
        errors.append(AuditIssue(code="missing_directory", message=msg, path=display_site_dir))
        return {
            "ok": False,
            "site_dir": site_dir_raw,
            "detected_framework": detected_framework,
            "summary": {"file_count": 0, "total_bytes": 0, "binary_count": 0},
            "transport_recommendation": {"mode": "unavailable", "reason": msg},
            "errors": [e.to_dict() for e in errors],
            "warnings": [],
        }

    if not site_dir_is_utf8:
        errors.append(
            AuditIssue(
                code="invalid_directory_encoding",
                path=display_site_dir,
                message=(
                    f"Site directory path '{display_site_dir}' contains non-UTF-8 bytes; "
                    "rename the directory to valid UTF-8 before publishing"
                ),
            )
        )

    exact_files: set[str] = set()
    lower_map: dict[str, str] = {}
    html_files: list[str] = []
    unhashed_top_assets: list[str] = []
    file_count = 0
    html_count = 0
    binary_count = 0
    total_bytes = 0
    max_file_bytes = max_file_mb * 1024 * 1024
    max_total_bytes = max_total_mb * 1024 * 1024
    has_404_html = False
    has_redirects = False
    redirects_rel: str | None = None
    all_valid_utf8_names = True

    def _on_walk_error(exc: OSError) -> None:
        bad_path = exc.filename or ""
        try:
            rel_bad = Path(bad_path).relative_to(site_dir).as_posix() if bad_path else ""
        except ValueError:
            rel_bad = bad_path
        safe_bad = _safe_display_path(rel_bad) if rel_bad else display_site_dir
        errors.append(
            AuditIssue(
                code="unreadable_directory",
                path=safe_bad,
                message=f"Could not inspect directory '{safe_bad}': {exc}",
            )
        )

    for dirpath, dirnames, filenames in os.walk(site_dir, topdown=True, followlinks=False, onerror=_on_walk_error):
        dir_p = Path(dirpath)
        rel_dir = "" if dir_p == site_dir else dir_p.relative_to(site_dir).as_posix()

        kept_dirs: list[str] = []
        for dname in sorted(dirnames):
            child_dir = dir_p / dname
            rel_child = f"{rel_dir}/{dname}" if rel_dir else dname
            display_child = _safe_display_path(rel_child)
            if child_dir.is_symlink():
                errors.append(AuditIssue(code="symlink_forbidden", path=display_child, message=f"Symlink directory forbidden: {display_child}"))
                continue
            if dname in FORBIDDEN_REPO_DIRS:
                errors.append(
                    AuditIssue(
                        code="forbidden_directory",
                        path=display_child,
                        message=f"Repository or dependency directory '{_safe_display_path(dname)}' must not be published",
                    )
                )
                continue
            kept_dirs.append(dname)
        dirnames[:] = kept_dirs

        for fname in sorted(filenames):
            file_p = dir_p / fname
            rel_file = f"{rel_dir}/{fname}" if rel_dir else fname
            display_rel = _safe_display_path(rel_file)
            try:
                rel_file.encode("utf-8")
                has_valid_utf8_name = True
            except UnicodeEncodeError:
                has_valid_utf8_name = False
            try:
                st = os.lstat(file_p)
            except OSError as exc:
                errors.append(
                    AuditIssue(
                        code="unreadable_file_metadata",
                        path=display_rel,
                        message=f"Could not inspect file '{display_rel}': {exc}",
                    )
                )
                continue
            if stat.S_ISLNK(st.st_mode):
                errors.append(AuditIssue(code="symlink_forbidden", path=display_rel, message=f"Symlink file forbidden: {display_rel}"))
                continue
            if not stat.S_ISREG(st.st_mode):
                errors.append(
                    AuditIssue(
                        code="non_regular_file_forbidden",
                        path=display_rel,
                        message=f"Non-regular file '{display_rel}' (FIFO/socket/device) must not be published",
                    )
                )
                continue

            exact_files.add(rel_file)
            lower_map.setdefault(rel_file.lower(), rel_file)
            file_count += 1
            size = st.st_size
            total_bytes += size

            if not has_valid_utf8_name:
                all_valid_utf8_names = False
                errors.append(
                    AuditIssue(
                        code="invalid_filename_encoding",
                        path=display_rel,
                        message=f"Filename '{display_rel}' is not valid UTF-8 and cannot be URL-encoded or published",
                    )
                )

            is_oversized = size > max_file_bytes
            if is_oversized:
                errors.append(
                    AuditIssue(
                        code="file_too_large",
                        path=display_rel,
                        message=f"File size ({size} bytes) exceeds {max_file_mb} MB per-file limit",
                    )
                )

            fname_lower = fname.lower()
            ext_lower = Path(fname).suffix.lower()

            if rel_file == "404.html":
                has_404_html = True
            if rel_file == "_redirects":
                has_redirects = True
            if ext_lower in (".html", ".htm"):
                html_count += 1

            if fname_lower in FORBIDDEN_SERVER_FILENAMES or ext_lower in FORBIDDEN_SERVER_EXTENSIONS:
                errors.append(
                    AuditIssue(
                        code="server_code_forbidden",
                        path=display_rel,
                        message="Rapadura static hotsites do not execute server-side scripts or .htaccess files",
                    )
                )

            if fname_lower == ".env" or (fname_lower.startswith(".env.") and fname_lower not in ALLOWED_ENV_EXAMPLES):
                errors.append(
                    AuditIssue(
                        code="sensitive_env_file",
                        path=display_rel,
                        message=f"Environment file '{display_rel}' must never be uploaded to a public static site",
                    )
                )
            elif fname_lower in ALLOWED_ENV_EXAMPLES:
                warnings.append(
                    AuditIssue(
                        code="env_example_present",
                        path=display_rel,
                        message="Sample environment file found; verify it contains no real credentials",
                    )
                )

            if fname_lower in FORBIDDEN_SENSITIVE_FILENAMES or ext_lower in FORBIDDEN_SENSITIVE_EXTENSIONS:
                errors.append(
                    AuditIssue(
                        code="sensitive_key_or_db_file",
                        path=display_rel,
                        message=f"Sensitive key, certificate, or database file '{display_rel}' must not be published",
                    )
                )

            if fname_lower in JUNK_OR_LOCK_FILENAMES:
                warnings.append(
                    AuditIssue(
                        code="junk_or_lockfile",
                        path=display_rel,
                        message=f"Exclude '{display_rel}' from production uploads if unneeded",
                    )
                )

            if "/" not in rel_file and ext_lower in (".css", ".js") and not HASHED_FILENAME_RE.search(fname):
                unhashed_top_assets.append(display_rel)

            if is_oversized:
                if ext_lower in BINARY_ASSET_EXTENSIONS:
                    binary_count += 1
            else:
                if rel_file == "_redirects":
                    redirects_rel = rel_file
                if ext_lower in (".html", ".htm") and has_valid_utf8_name:
                    html_files.append(rel_file)
                is_utf8_text = _scan_file_secrets(file_p, display_rel, ext_lower, errors, warnings)
                if ext_lower in BINARY_ASSET_EXTENSIONS or not is_utf8_text:
                    binary_count += 1

    if file_count > max_files:
        errors.append(
            AuditIssue(
                code="file_count_limit_exceeded",
                message=f"Site contains {file_count} files, exceeding member limit of {max_files} files",
            )
        )

    if total_bytes > max_total_bytes:
        errors.append(
            AuditIssue(
                code="total_size_limit_exceeded",
                message=f"Total size ({total_bytes} bytes) exceeds member limit of {max_total_mb} MB",
            )
        )

    if "index.html" not in exact_files:
        case_hit = lower_map.get("index.html")
        if case_hit:
            errors.append(
                AuditIssue(
                    code="index_case_mismatch",
                    path=case_hit,
                    message=f"Root entrypoint must be exact lowercase 'index.html' (found {case_hit!r})",
                )
            )
        else:
            errors.append(
                AuditIssue(
                    code="missing_root_index",
                    path="index.html",
                    message="Site root must contain an 'index.html' file",
                )
            )

    if not has_404_html:
        warnings.append(
            AuditIssue(
                code="missing_404_page",
                message="No root '404.html' found; missing pages will use the gateway default 404",
            )
        )

    if unhashed_top_assets:
        sample = ", ".join(unhashed_top_assets[:5])
        extra = f" (+{len(unhashed_top_assets) - 5} more)" if len(unhashed_top_assets) > 5 else ""
        warnings.append(
            AuditIssue(
                code="unhashed_cacheable_assets",
                message=(
                    f"Top-level unhashed assets ({sample}{extra}): Rapadura caches CSS/JS/images for 1 week "
                    "while HTML uses no-cache; version or content-hash filenames when changing them"
                ),
            )
        )

    redirect_sources: set[str] = set()
    has_spa_fallback = False
    if redirects_rel is not None:
        try:
            r_text = (site_dir / redirects_rel).read_text(encoding="utf-8", errors="replace")
            parsed_redirects = parse_redirects_text(r_text, rel_path=redirects_rel)
            errors.extend(parsed_redirects.errors)
            warnings.extend(parsed_redirects.warnings)
            redirect_sources = parsed_redirects.sources
            has_spa_fallback = parsed_redirects.has_spa_fallback
        except OSError as exc:
            errors.append(
                AuditIssue(
                    code="unreadable_redirects_file",
                    path=redirects_rel,
                    message=f"Could not read _redirects file: {exc}",
                )
            )

    for html_rel in html_files:
        display_html_rel = _safe_display_path(html_rel)
        html_path = site_dir / html_rel
        try:
            doc_url = _doc_url_for_rel_path(html_rel)
        except UnicodeEncodeError:
            errors.append(
                AuditIssue(
                    code="invalid_filename_encoding",
                    path=display_html_rel,
                    message=f"Filename '{display_html_rel}' is not valid UTF-8 and cannot be URL-encoded or published",
                )
            )
            continue
        try:
            if html_path.stat().st_size > MAX_HTML_SCAN_BYTES:
                warnings.append(
                    AuditIssue(
                        code="html_link_scan_skipped",
                        path=display_html_rel,
                        message=f"Skipped local link extraction for oversized HTML file (> {MAX_HTML_SCAN_BYTES} bytes)",
                    )
                )
                continue
            html_text = html_path.read_text(encoding="utf-8", errors="replace")
        except OSError as exc:
            errors.append(
                AuditIssue(
                    code="unreadable_html_file",
                    path=display_html_rel,
                    message=f"Could not read HTML file: {exc}",
                )
            )
            continue
        parser = _LinkExtractor()
        parser.feed(html_text)
        parser.close()
        prepared_base, base_issue = _prepare_document_base(parser.base_href, html_rel, doc_url=doc_url)
        if base_issue is not None:
            base_issue.path = display_html_rel
            base_issue.line = parser.base_line
            if base_issue.code in NON_BLOCKING_BASE_ISSUE_CODES:
                warnings.append(base_issue)
            else:
                errors.append(base_issue)
        for item in parser.refs:
            status, issue = _normalize_candidate_paths(
                item.value,
                html_rel,
                redirect_sources,
                has_spa_fallback,
                item.tag,
                exact_files,
                lower_map,
                prepared_base=prepared_base,
            )
            if status == "error" and issue is not None:
                issue.path = display_html_rel
                issue.line = item.line
                errors.append(issue)

    effective_inline_kb = max(0, min(inline_threshold_kb, HOSTED_INLINE_CAP_KB))
    inline_limit_bytes = effective_inline_kb * 1024
    if not site_dir_is_utf8:
        transport: dict[str, object] = {
            "mode": "unavailable",
            "reason": (
                f"Site directory path '{display_site_dir}' contains non-UTF-8 bytes; "
                "rename the directory to valid UTF-8 before publishing"
            ),
        }
    elif errors:
        transport = {
            "mode": "unavailable",
            "reason": f"Resolve {len(errors)} blocking preflight error(s) before publishing",
        }
    else:
        encoded_inline_bytes: int | None = None
        estimation_attempted = (
            all_valid_utf8_names
            and total_bytes <= inline_limit_bytes
            and file_count <= 50
            and binary_count == 0
        )
        if estimation_attempted:
            encoded_inline_bytes = _estimate_inline_mcp_request_bytes(site_dir, sorted(exact_files))
        if (
            total_bytes > inline_limit_bytes
            or file_count > 50
            or binary_count > 0
            or not all_valid_utf8_names
            or encoded_inline_bytes is None
            or encoded_inline_bytes > inline_limit_bytes
        ):
            reasons: list[str] = []
            if total_bytes > inline_limit_bytes:
                reasons.append(f"total size {total_bytes / 1024:.1f} KiB > {effective_inline_kb} KiB")
            elif estimation_attempted and encoded_inline_bytes is not None and encoded_inline_bytes > inline_limit_bytes:
                reasons.append(f"encoded MCP payload {encoded_inline_bytes / 1024:.1f} KiB > {effective_inline_kb} KiB")
            elif estimation_attempted and encoded_inline_bytes is None:
                reasons.append("could not encode files as inline UTF-8 JSON payload")
            if not all_valid_utf8_names:
                reasons.append("non-UTF-8 filename(s) present")
            if file_count > 50:
                reasons.append(f"{file_count} files > 50")
            if binary_count > 0:
                reasons.append(f"{binary_count} binary or non-UTF-8 asset(s)")
            publish_cmd = f'rapadura publish {shlex.quote(site_dir_raw)} --site "${{SITE_SLUG:?set SITE_SLUG}}" --json'
            command_env_hint = "Set SITE_SLUG to your target site slug (for example: SITE_SLUG=my-site) before running command."
            transport = {
                "mode": "cli_or_stdio",
                "reason": "; ".join(reasons),
                "command": publish_cmd,
                "command_env_hint": command_env_hint,
            }
            warnings.append(
                AuditIssue(
                    code="prefer_cli_or_stdio_transport",
                    message=(
                        f"Prefer CLI (set SITE_SLUG first, e.g. `SITE_SLUG=my-site`, then run `{publish_cmd}`) "
                        f"or local `rapadura mcp` stdio with `path` over inline hosted `/mcp` `files` ({transport['reason']})"
                    ),
                )
            )
        else:
            transport = {
                "mode": "hosted_inline_ok",
                "reason": (
                    f"{file_count} text files totaling {total_bytes} bytes "
                    f"({encoded_inline_bytes} bytes JSON-RPC inline) fit cleanly within {effective_inline_kb} KiB"
                ),
            }

    return {
        "ok": len(errors) == 0,
        "site_dir": site_dir_raw,
        "detected_framework": detected_framework,
        "summary": {
            "file_count": file_count,
            "total_bytes": total_bytes,
            "binary_count": binary_count,
            "html_count": html_count,
            "has_404_html": has_404_html,
            "has_redirects": has_redirects,
            "has_spa_fallback": has_spa_fallback,
        },
        "transport_recommendation": transport,
        "errors": [e.to_dict() for e in errors],
        "warnings": [w.to_dict() for w in warnings],
    }


def _format_human(report: dict[str, object]) -> str:
    summary = report["summary"]
    assert isinstance(summary, dict)
    transport = report["transport_recommendation"]
    assert isinstance(transport, dict)
    lines = [
        f"Rapadura static-site preflight: {'PASS' if report['ok'] else 'FAIL'}",
        f"Site directory: {_safe_display_path(str(report['site_dir']))}",
    ]
    if report.get("detected_framework"):
        lines.append(f"Detected framework: {report['detected_framework']}")
    lines.append(
        f"Files: {summary.get('file_count', 0)} | Total bytes: {summary.get('total_bytes', 0)} | "
        f"Binary assets: {summary.get('binary_count', 0)}"
    )
    lines.append(f"Transport recommendation: {transport.get('mode')} ({transport.get('reason')})")

    errors = report["errors"]
    warnings = report["warnings"]
    assert isinstance(errors, list) and isinstance(warnings, list)
    if errors:
        lines.append(f"\nBlocking errors ({len(errors)}):")
        for err in errors:
            loc = f"{err['path']}:{err['line']} " if err.get("path") and err.get("line") else (f"{err['path']} " if err.get("path") else "")
            lines.append(f"  - [{err['code']}] {loc}{err['message']}")
    if warnings:
        lines.append(f"\nWarnings ({len(warnings)}):")
        for warn in warnings:
            loc = f"{warn['path']}:{warn['line']} " if warn.get("path") and warn.get("line") else (f"{warn['path']} " if warn.get("path") else "")
            lines.append(f"  - [{warn['code']}] {loc}{warn['message']}")
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", nargs="?", default=".", help="Static output directory (or project root with --detect)")
    parser.add_argument("--detect", action="store_true", help="Auto-detect static generator output folder inside directory")
    parser.add_argument("--json", action="store_true", help="Emit JSON report")
    parser.add_argument("--max-files", type=int, default=MAX_FILES_DEFAULT)
    parser.add_argument("--max-file-mb", type=int, default=MAX_FILE_MB_DEFAULT)
    parser.add_argument("--max-total-mb", type=int, default=MAX_TOTAL_MB_DEFAULT)
    parser.add_argument(
        "--inline-threshold-kb",
        type=int,
        default=INLINE_THRESHOLD_KB_DEFAULT,
        help=f"Inline hosted MCP size threshold in KiB (capped at {HOSTED_INLINE_CAP_KB} KiB)",
    )
    args = parser.parse_args(argv)

    raw_input = Path(args.directory)
    try:
        is_direct_symlink = raw_input.is_symlink()
        if is_direct_symlink:
            raw_dir = raw_input.parent.resolve() / raw_input.name
        else:
            raw_dir = raw_input.resolve()
    except (RuntimeError, OSError) as exc:
        display_arg_dir = _safe_display_path(args.directory)
        msg = f"Could not resolve site directory path {display_arg_dir!r}: {exc}"
        report = {
            "ok": False,
            "site_dir": args.directory,
            "detected_framework": None,
            "summary": {"file_count": 0, "total_bytes": 0, "binary_count": 0},
            "transport_recommendation": {"mode": "unavailable", "reason": msg},
            "errors": [AuditIssue(code="invalid_directory_path", path=display_arg_dir, message=msg).to_dict()],
            "warnings": [],
        }
        if args.json:
            print(json.dumps(report, indent=2))
        else:
            print(_format_human(report))
        return 1

    detected_framework: str | None = None
    target_dir = raw_dir
    if args.detect and not is_direct_symlink:
        detected_framework, target_dir = detect_site_directory(raw_dir)

    report = audit_site(
        target_dir,
        max_files=args.max_files,
        max_file_mb=args.max_file_mb,
        max_total_mb=args.max_total_mb,
        inline_threshold_kb=args.inline_threshold_kb,
        detected_framework=detected_framework,
    )

    if args.json:
        print(json.dumps(report, indent=2))
    else:
        print(_format_human(report))
    return 0 if report["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
