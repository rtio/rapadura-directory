#!/usr/bin/env python3
"""Check that the live gateway still serves what the directory packages assume.

Discovery only: no token, no tools/list answer. The gateway origin comes from
chatgpt/listing.json and the OAuth scope from chatgpt/mcp.template.json, the
same values the ChatGPT package is built from. Three things are checked:

1. the protected-resource metadata of /mcp/pages (resource, server, scope);
2. the authorization-server metadata (issuer, endpoints on the gateway,
   dynamic registration, PKCE S256, RFC 9207 iss, the scope);
3. an anonymous call to /mcp/pages is refused with 401 and a challenge that
   points at (1), which is how ChatGPT and Claude find the OAuth flow.

Exit 0 when the contract holds, 1 when it is broken, 2 when the check could
not run (the gateway unreachable, a document missing or not JSON).
"""

import argparse
import json
import sys
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
LISTING = ROOT / "chatgpt/listing.json"
MCP_TEMPLATE = ROOT / "chatgpt/mcp.template.json"
TIMEOUT_SECONDS = 15
MAX_BODY_BYTES = 1 << 20


class ContractError(Exception):
    """The check could not run."""


def http_fetch(method, url, body=None):
    headers = {
        "Accept": "application/json, text/event-stream",
        "User-Agent": "rapadura-directory-contract-check",
    }
    data = None
    if body is not None:
        data = json.dumps(body).encode()
        headers["Content-Type"] = "application/json"
    request = urllib.request.Request(url, data=data, method=method, headers=headers)
    try:
        with urllib.request.urlopen(request, timeout=TIMEOUT_SECONDS) as response:
            return response.status, lower_keys(response.headers), response.read(MAX_BODY_BYTES)
    except urllib.error.HTTPError as error:
        return error.code, lower_keys(error.headers), error.read(MAX_BODY_BYTES)


def lower_keys(headers):
    return {key.lower(): value for key, value in headers.items()}


def get_json(fetch, url):
    status, _, body = fetch("GET", url)
    if status != 200:
        raise ContractError(f"GET {url}: status {status}, want 200")
    try:
        document = json.loads(body)
    except ValueError:
        raise ContractError(f"GET {url}: not JSON") from None
    if not isinstance(document, dict):
        raise ContractError(f"GET {url}: not a JSON object")
    return document


def listed(document, field):
    value = document.get(field)
    return value if isinstance(value, list) else []


def check(gateway, scope, fetch):
    """Return the contract's problems; an empty list means it holds."""
    gateway = gateway.rstrip("/")
    resource = gateway + "/mcp/pages"
    resource_metadata_url = gateway + "/.well-known/oauth-protected-resource/mcp/pages"
    problems = []

    resource_metadata = get_json(fetch, resource_metadata_url)
    if resource_metadata.get("resource") != resource:
        problems.append(f"protected resource is {resource_metadata.get('resource')!r}, want {resource!r}")
    if gateway not in listed(resource_metadata, "authorization_servers"):
        problems.append(f"authorization_servers do not name {gateway!r}")
    if scope not in listed(resource_metadata, "scopes_supported"):
        problems.append(f"resource metadata does not list scope {scope!r}")

    server = get_json(fetch, gateway + "/.well-known/oauth-authorization-server")
    if server.get("issuer") != gateway:
        problems.append(f"issuer is {server.get('issuer')!r}, want {gateway!r}")
    expected_endpoints = {
        "authorization_endpoint": gateway + "/oauth/authorize",
        "token_endpoint": gateway + "/oauth/token",
        "registration_endpoint": gateway + "/oauth/register",
    }
    for field, expected in expected_endpoints.items():
        endpoint = server.get(field)
        if endpoint != expected:
            problems.append(f"{field} is {endpoint!r}, want {expected!r}")
    if "S256" not in listed(server, "code_challenge_methods_supported"):
        problems.append("code_challenge_methods_supported lacks S256")
    if server.get("authorization_response_iss_parameter_supported") is not True:
        problems.append("authorization_response_iss_parameter_supported is not true")
    if scope not in listed(server, "scopes_supported"):
        problems.append(f"authorization server does not list scope {scope!r}")

    status, headers, _ = fetch("POST", resource, {"jsonrpc": "2.0", "id": 1, "method": "tools/list"})
    if status != 401:
        problems.append(f"anonymous POST {resource}: status {status}, want 401")
    else:
        challenge = headers.get("www-authenticate", "")
        if not challenge.lower().startswith("bearer") or f'resource_metadata="{resource_metadata_url}"' not in challenge:
            problems.append(f"WWW-Authenticate {challenge!r} does not point at {resource_metadata_url}")
    return problems


def load_inputs(listing_path, template_path):
    listing = json.loads(Path(listing_path).read_text(encoding="utf-8"))
    template = json.loads(Path(template_path).read_text(encoding="utf-8"))
    scopes = template["mcpServers"]["rapadura"]["extensions"]["com.openai"]["auth"]["baseScopes"]
    if not isinstance(scopes, list) or len(scopes) != 1:
        raise ContractError("mcp.template.json must name exactly one base scope")
    return listing["gatewayURL"], scopes[0]


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--listing", default=str(LISTING), help="listing config holding gatewayURL")
    parser.add_argument("--template", default=str(MCP_TEMPLATE), help="mcp.json template holding the scope")
    args = parser.parse_args(argv)
    try:
        gateway, scope = load_inputs(args.listing, args.template)
        problems = check(gateway, scope, http_fetch)
    except (OSError, ValueError, KeyError, TypeError, ContractError) as error:
        print(f"contract check failed: {error}", file=sys.stderr)
        return 2
    for problem in problems:
        print(f"contract broken: {problem}", file=sys.stderr)
    if problems:
        return 1
    print(f"contract ok: {gateway.rstrip('/')}/mcp/pages, scope {scope}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
