#!/usr/bin/env python3
"""Check that the live gateway still serves what the directory packages assume.

Discovery only: no token, no tools/list answer. By default, checks every public
service declared in catalog/services.json (/mcp/pages and /mcp) plus the shared
gatewayURL from chatgpt/listing.json. Passing --listing/--template without
--services checks that single legacy endpoint/scope pair cleanly.

Exit 0 when the contract holds, 1 when it is broken, 2 when the check could
not run (the gateway unreachable, a document missing or not JSON).
"""

import argparse
import json
import sys
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
LISTING = ROOT / "chatgpt/listing.json"
MCP_TEMPLATE = ROOT / "chatgpt/mcp.template.json"
SERVICES = ROOT / "catalog/services.json"
BRAND = ROOT / "catalog/brand.json"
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


def check_auth_server(gateway, required_scopes, fetch):
    """Validate /.well-known/oauth-authorization-server once for the gateway."""
    gateway = gateway.rstrip("/")
    problems = []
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
    server_scopes = listed(server, "scopes_supported")
    for scope in required_scopes:
        if scope not in server_scopes:
            problems.append(f"authorization server does not list scope {scope!r}")
    return problems


def check_service_endpoint(gateway, service, fetch):
    """Validate protected-resource metadata and anonymous 401 challenge for one service."""
    gateway = gateway.rstrip("/")
    endpoint_path = service["endpointPath"]
    prm_path = service["resourceMetadataPath"]
    scope = service["oauthScope"]

    resource = gateway + endpoint_path
    resource_metadata_url = gateway + prm_path
    problems = []

    resource_metadata = get_json(fetch, resource_metadata_url)
    if resource_metadata.get("resource") != resource:
        problems.append(
            f"{endpoint_path}: protected resource is {resource_metadata.get('resource')!r}, want {resource!r}"
        )
    if gateway not in listed(resource_metadata, "authorization_servers"):
        problems.append(f"{endpoint_path}: authorization_servers do not name {gateway!r}")
    if scope not in listed(resource_metadata, "scopes_supported"):
        problems.append(f"{endpoint_path}: resource metadata does not list scope {scope!r}")

    status, headers, _ = fetch("POST", resource, {"jsonrpc": "2.0", "id": 1, "method": "tools/list"})
    if status != 401:
        problems.append(f"{endpoint_path}: anonymous POST {resource}: status {status}, want 401")
    else:
        challenge = headers.get("www-authenticate", "")
        if not challenge.lower().startswith("bearer") or f'resource_metadata="{resource_metadata_url}"' not in challenge:
            problems.append(f"{endpoint_path}: WWW-Authenticate {challenge!r} does not point at {resource_metadata_url}")
    return problems


def check(gateway, scope, fetch):
    """Legacy single-service check for /mcp/pages."""
    gateway = gateway.rstrip("/")
    service = {
        "endpointPath": "/mcp/pages",
        "resourceMetadataPath": "/.well-known/oauth-protected-resource/mcp/pages",
        "oauthScope": scope,
    }
    problems = check_service_endpoint(gateway, service, fetch)
    problems.extend(check_auth_server(gateway, [scope], fetch))
    return problems


def check_services(gateway, services, fetch):
    """Check every declared service endpoint plus shared OAuth authorization server metadata."""
    services = list(services)
    required_scopes = []
    for svc in services:
        for scope in svc.get("oauthScopesSupported", [svc["oauthScope"]]):
            if scope not in required_scopes:
                required_scopes.append(scope)
    # Independent reads can overlap. Keep each service's metadata before
    # its challenge, and report failures in catalog order regardless of latency.
    with ThreadPoolExecutor(max_workers=3) as pool:
        checks = [pool.submit(check_service_endpoint, gateway, svc, fetch) for svc in services]
        checks.append(pool.submit(check_auth_server, gateway, required_scopes, fetch))
        return [problem for check in checks for problem in check.result()]


def load_inputs(listing_path, template_path):
    listing = json.loads(Path(listing_path).read_text(encoding="utf-8"))
    template = json.loads(Path(template_path).read_text(encoding="utf-8"))
    scopes = template["mcpServers"]["rapadura"]["extensions"]["com.openai"]["auth"]["baseScopes"]
    if not isinstance(scopes, list) or len(scopes) != 1:
        raise ContractError("mcp.template.json must name exactly one base scope")
    return listing["gatewayURL"], scopes[0]


def load_service_inputs(services_path, brand_path):
    brand = json.loads(Path(brand_path).read_text(encoding="utf-8"))
    services = json.loads(Path(services_path).read_text(encoding="utf-8"))
    if not isinstance(services, list) or not services:
        raise ContractError("catalog/services.json must be a non-empty list")
    return brand["gatewayURL"], services


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--listing", help="listing config holding gatewayURL (single-service mode)")
    parser.add_argument("--template", help="mcp.json template holding the scope (single-service mode)")
    parser.add_argument("--services", help="catalog/services.json path for multi-service checking")
    parser.add_argument("--brand", default=str(BRAND), help="catalog/brand.json path holding gatewayURL")
    args = parser.parse_args(argv)
    try:
        if args.listing or args.template:
            gateway, scope = load_inputs(args.listing or str(LISTING), args.template or str(MCP_TEMPLATE))
            problems = check(gateway, scope, http_fetch)
            summary = f"{gateway.rstrip('/')}/mcp/pages, scope {scope}"
        else:
            services_path = Path(args.services) if args.services else SERVICES
            if services_path.is_file():
                gateway, services = load_service_inputs(services_path, args.brand)
                problems = check_services(gateway, services, http_fetch)
                names = ", ".join(f"{s['endpointPath']}({s['oauthScope']})" for s in services)
                summary = f"{gateway.rstrip('/')} [{names}]"
            else:
                gateway, scope = load_inputs(LISTING, MCP_TEMPLATE)
                problems = check(gateway, scope, http_fetch)
                summary = f"{gateway.rstrip('/')}/mcp/pages, scope {scope}"
    except (OSError, ValueError, KeyError, TypeError, ContractError) as error:
        print(f"contract check failed: {error}", file=sys.stderr)
        return 2
    for problem in problems:
        print(f"contract broken: {problem}", file=sys.stderr)
    if problems:
        return 1
    print(f"contract ok: {summary}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
