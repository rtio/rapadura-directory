#!/usr/bin/env python3
"""Build a deterministic, whitelist-only ChatGPT plugin ZIP package."""

import argparse
import binascii
import ipaddress
import json
import re
import struct
import sys
import zipfile
import zlib
from pathlib import Path
from urllib.parse import parse_qsl, urlsplit


PACKAGE_DIR = Path(__file__).resolve().parent
PLUGIN_TEMPLATE = PACKAGE_DIR / "plugin.template.json"
MCP_TEMPLATE = PACKAGE_DIR / "mcp.template.json"
REQUIRED_FIELDS = (
    "displayName",
    "shortDescription",
    "longDescription",
    "developerName",
    "category",
    "logoFile",
    "websiteURL",
    "supportURL",
    "privacyPolicyURL",
    "termsOfServiceURL",
    "gatewayURL",
)
SECRET_KEY = re.compile(r"(?:secret|token|password|credential|authorization|api[_-]?key)", re.I)
PLACEHOLDER = re.compile(
    r"(?:example|\.invalid|\.test(?:/|$)|placeholder|todo|change[_ -]?me|replace[_ -]?|"
    r"\byour[_ -](?:name|company|developer|publisher|identity|org(?:anization)?|domain|host(?:name)?|gateway|url|website|support|privacy|terms|email|category|description|logo|icon)\b|"
    r"<[^>]+>)",
    re.I,
)
PNG_SIGNATURE = b"\x89PNG\r\n\x1a\n"


def fail(message):
    raise ValueError(message)


def validate_png(data):
    if not data.startswith(PNG_SIGNATURE):
        fail("logoFile must be a PNG; unsupported image formats are refused")
    offset = len(PNG_SIGNATURE)
    image_header = None
    image_data = bytearray()
    saw_end = False
    while offset < len(data):
        if offset + 12 > len(data):
            fail("logoFile is a malformed PNG")
        length = struct.unpack(">I", data[offset : offset + 4])[0]
        chunk_type = data[offset + 4 : offset + 8]
        end = offset + 12 + length
        if end > len(data):
            fail("logoFile is a malformed PNG")
        chunk = data[offset + 4 : end - 4]
        checksum = struct.unpack(">I", data[end - 4 : end])[0]
        if binascii.crc32(chunk) & 0xFFFFFFFF != checksum:
            fail("logoFile has an invalid PNG checksum")
        contents = data[offset + 8 : end - 4]
        if chunk_type == b"IHDR":
            if image_header is not None or length != 13 or offset != len(PNG_SIGNATURE):
                fail("logoFile has an invalid PNG header")
            image_header = struct.unpack(">IIBBBBB", contents)
        elif chunk_type == b"IDAT":
            image_data.extend(contents)
        elif chunk_type == b"IEND":
            if length != 0 or end != len(data):
                fail("logoFile has an invalid PNG ending")
            saw_end = True
            break
        offset = end
    if image_header is None or not saw_end or not image_data:
        fail("logoFile is an incomplete PNG")
    width, height, bit_depth, color_type, compression, filtering, interlace = image_header
    if width < 48 or height < 48 or width != height or width > 4096 or height > 4096:
        fail("logoFile must be square and between 48 and 4096 pixels per side")
    channels_by_color = {0: 1, 2: 3, 4: 2, 6: 4}
    if bit_depth != 8 or color_type not in channels_by_color or compression or filtering or interlace != 0:
        fail("logoFile uses an unsupported PNG encoding")
    try:
        decoded = zlib.decompress(image_data)
    except zlib.error:
        fail("logoFile has invalid compressed PNG data")
    row_bytes = width * channels_by_color[color_type]
    if len(decoded) != height * (row_bytes + 1):
        fail("logoFile has invalid PNG image data")
    if any(decoded[row * (row_bytes + 1)] > 4 for row in range(height)):
        fail("logoFile has an invalid PNG row filter")


def validate_config(config, config_dir, allow_synthetic=False):
    if not isinstance(config, dict):
        fail("config must be a JSON object")
    secret_keys = [key for key in config if SECRET_KEY.search(key)]
    if secret_keys:
        fail("secret-bearing keys are forbidden: " + ", ".join(sorted(secret_keys)))
    allowed = set(REQUIRED_FIELDS)
    unknown = set(config) - allowed
    if unknown:
        fail("unknown config fields (including extra files/inputs) are forbidden: " + ", ".join(sorted(unknown)))
    missing = [field for field in REQUIRED_FIELDS if not isinstance(config.get(field), str) or not config[field].strip()]
    if missing:
        fail("missing required fields: " + ", ".join(missing))
    limits = {
        "displayName": 30,
        "shortDescription": 30,
        "longDescription": 4000,
        "developerName": 80,
        "websiteURL": 1024,
        "supportURL": 1024,
        "privacyPolicyURL": 1024,
        "termsOfServiceURL": 1024,
    }
    for field, maximum in limits.items():
        if config[field] != config[field].strip():
            fail(f"{field} must not have leading or trailing whitespace")
        if len(config[field]) > maximum:
            fail(f"{field} exceeds the OpenAI submission limit of {maximum} characters")
    for field in ("displayName", "shortDescription", "developerName"):
        if "\n" in config[field] or "\r" in config[field]:
            fail(f"{field} must fit on one line")
    for field in REQUIRED_FIELDS:
        value = config[field]
        if PLACEHOLDER.search(value) and not allow_synthetic:
            fail(f"placeholder value is not allowed for {field}")
        if field.endswith("URL"):
            if any(character.isspace() for character in value):
                fail(f"{field} must not contain whitespace")
            parts = urlsplit(value)
            if parts.scheme.lower() != "https" or not parts.hostname:
                fail(f"{field} must be an absolute HTTPS URL")
            if parts.username is not None or parts.password is not None:
                fail(f"{field} must not contain URL credentials")
            if parts.fragment:
                fail(f"{field} must not contain a fragment")
            if parts.netloc.endswith(":"):
                fail(f"{field} contains an invalid port")
            try:
                parts.port
            except ValueError:
                fail(f"{field} contains an invalid port")
            if any(SECRET_KEY.search(key) for key, _ in parse_qsl(parts.query, keep_blank_values=True)):
                fail(f"{field} must not contain credential query parameters")
            try:
                hostname = parts.hostname.encode("idna").decode("ascii").lower()
                ipaddress.ip_address(hostname)
                fail(f"{field} must use a public DNS hostname, not an IP address")
            except ValueError as error:
                if str(error).startswith(field):
                    raise
            if hostname == "localhost" or "." not in hostname or any(
                not label
                or len(label) > 63
                or label.startswith("-")
                or label.endswith("-")
                or not re.fullmatch(r"[a-z0-9-]+", label)
                for label in hostname.rstrip(".").split(".")
            ):
                fail(f"{field} must use a valid public DNS hostname")
    gateway = urlsplit(config["gatewayURL"])
    if gateway.query or gateway.fragment:
        fail("gatewayURL must not contain a query or fragment")
    if gateway.path not in ("", "/"):
        fail("gatewayURL must be an origin without a path")
    logo_path = Path(config["logoFile"])
    if not logo_path.is_absolute():
        logo_path = config_dir / logo_path
    if logo_path.is_symlink() or not logo_path.is_file():
        fail("logoFile must point to one regular, non-symlink file")
    logo_bytes = logo_path.read_bytes()
    if not logo_bytes or len(logo_bytes) > 5 * 1024 * 1024:
        fail("logoFile must be non-empty and no larger than 5 MiB")
    validate_png(logo_bytes)
    return logo_bytes


def encode_json(value):
    return (json.dumps(value, ensure_ascii=False, indent=2, sort_keys=False) + "\n").encode("utf-8")


def build(config_path, output_path, allow_synthetic=False):
    config_path = Path(config_path)
    output_path = Path(output_path)
    try:
        config = json.loads(config_path.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, json.JSONDecodeError) as error:
        fail(f"cannot read JSON config: {error}")
    logo_bytes = validate_config(config, config_path.resolve().parent, allow_synthetic=allow_synthetic)

    plugin = json.loads(PLUGIN_TEMPLATE.read_text(encoding="utf-8"))
    plugin["author"]["name"] = config["developerName"]
    interface = plugin["extensions"]["com.openai"]["interface"]
    mappings = {
        "displayName": "displayName",
        "shortDescription": "shortDescription",
        "longDescription": "longDescription",
        "developerName": "developerName",
        "category": "category",
        "websiteURL": "websiteURL",
        "supportURL": "supportURL",
        "privacyPolicyURL": "privacyPolicyURL",
        "termsOfServiceURL": "termsOfServiceURL",
    }
    for manifest_field, config_field in mappings.items():
        interface[manifest_field] = config[config_field].strip()
    if any(len(prompt) > 128 or "\n" in prompt or "\r" in prompt for prompt in interface["defaultPrompt"]):
        fail("defaultPrompt entries must be single-line strings of at most 128 characters")

    gateway_origin = config["gatewayURL"].rstrip("/")
    mcp = json.loads(MCP_TEMPLATE.read_text(encoding="utf-8"))
    rapadura_server = mcp["mcpServers"]["rapadura"]
    rapadura_server["url"] = gateway_origin + "/mcp/pages"
    oauth = rapadura_server["extensions"]["com.openai"]["auth"]
    oauth["authorizationUrl"] = gateway_origin + "/oauth/authorize"
    oauth["tokenUrl"] = gateway_origin + "/oauth/token"
    oauth["registrationUrl"] = gateway_origin + "/oauth/register"
    oauth["resource"] = gateway_origin + "/mcp/pages"

    output_path.parent.mkdir(parents=True, exist_ok=True)
    files = (
        ("plugin.json", encode_json(plugin)),
        ("mcp.json", encode_json(mcp)),
        ("assets/icon.png", logo_bytes),
        ("assets/logo.png", logo_bytes),
    )
    with zipfile.ZipFile(output_path, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=9) as archive:
        for name, contents in files:
            info = zipfile.ZipInfo(name, date_time=(2020, 1, 1, 0, 0, 0))
            info.compress_type = zipfile.ZIP_DEFLATED
            info.create_system = 3
            info.external_attr = 0o100644 << 16
            archive.writestr(info, contents, compress_type=zipfile.ZIP_DEFLATED, compresslevel=9)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", required=True, help="JSON containing public listing facts")
    parser.add_argument("--output", required=True, help="destination ZIP path")
    parser.add_argument("--allow-synthetic", action="store_true", help="test-only: permit conspicuous example values")
    args = parser.parse_args()
    try:
        build(args.config, args.output, allow_synthetic=args.allow_synthetic)
    except (OSError, ValueError, KeyError, zipfile.BadZipFile) as error:
        print(f"build failed: {error}", file=sys.stderr)
        return 2
    print(f"Wrote {args.output}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
