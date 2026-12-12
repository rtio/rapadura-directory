import copy
import io
import json
import sys
import threading
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))

import check_contract  # noqa: E402


GATEWAY = "https://gateway.example"
PRM_PAGES_URL = GATEWAY + "/.well-known/oauth-protected-resource/mcp/pages"
PRM_MCP_URL = GATEWAY + "/.well-known/oauth-protected-resource/mcp"
ASM_URL = GATEWAY + "/.well-known/oauth-authorization-server"
RESOURCE_PAGES = GATEWAY + "/mcp/pages"
RESOURCE_MCP = GATEWAY + "/mcp"


def healthy_gateway():
    """Synthetic gateway responses covering both /mcp/pages and /mcp."""
    return {
        ("GET", PRM_PAGES_URL): (
            200,
            {},
            {
                "resource": RESOURCE_PAGES,
                "authorization_servers": [GATEWAY],
                "scopes_supported": ["pages"],
                "bearer_methods_supported": ["header"],
            },
        ),
        ("GET", PRM_MCP_URL): (
            200,
            {},
            {
                "resource": RESOURCE_MCP,
                "authorization_servers": [GATEWAY],
                "scopes_supported": ["mcp"],
                "bearer_methods_supported": ["header"],
            },
        ),
        ("GET", ASM_URL): (
            200,
            {},
            {
                "issuer": GATEWAY,
                "authorization_endpoint": GATEWAY + "/oauth/authorize",
                "token_endpoint": GATEWAY + "/oauth/token",
                "registration_endpoint": GATEWAY + "/oauth/register",
                "code_challenge_methods_supported": ["S256"],
                "scopes_supported": ["mcp", "mcp:read", "mcp:publish", "mcp:write", "mcp:admin", "pages"],
                "authorization_response_iss_parameter_supported": True,
            },
        ),
        ("POST", RESOURCE_PAGES): (
            401,
            {"www-authenticate": f'Bearer realm="rapadura", resource_metadata="{PRM_PAGES_URL}"'},
            {"error": "unauthorized"},
        ),
        ("POST", RESOURCE_MCP): (
            401,
            {"www-authenticate": f'Bearer realm="rapadura", resource_metadata="{PRM_MCP_URL}"'},
            {"error": "unauthorized"},
        ),
    }


def fake_fetch(routes):
    calls = []

    def fetch(method, url, body=None):
        calls.append((method, url, body))
        if (method, url) not in routes:
            return 404, {}, b"not found"
        status, headers, payload = routes[(method, url)]
        if isinstance(payload, bytes):
            return status, headers, payload
        return status, headers, json.dumps(payload).encode()

    fetch.calls = calls
    return fetch


class CheckTests(unittest.TestCase):
    def problems_with(self, change):
        routes = copy.deepcopy(healthy_gateway())
        change(routes)
        return check_contract.check(GATEWAY, "pages", fake_fetch(routes))

    def assert_problem(self, change, fragment):
        problems = self.problems_with(change)
        self.assertTrue(
            any(fragment in problem for problem in problems),
            f"want a problem containing {fragment!r}, got {problems!r}",
        )

    def test_healthy_gateway_has_no_problems(self):
        self.assertEqual(self.problems_with(lambda routes: None), [])

    def test_trailing_slash_on_gateway_is_the_same_origin(self):
        problems = check_contract.check(GATEWAY + "/", "pages", fake_fetch(healthy_gateway()))
        self.assertEqual(problems, [])

    def test_anonymous_call_sends_no_credentials_and_lists_tools(self):
        fetch = fake_fetch(healthy_gateway())
        check_contract.check(GATEWAY, "pages", fetch)
        posts = [call for call in fetch.calls if call[0] == "POST"]
        self.assertEqual(len(posts), 1)
        self.assertEqual(posts[0][2]["method"], "tools/list")

    def test_wrong_resource(self):
        def change(routes):
            routes[("GET", PRM_PAGES_URL)][2]["resource"] = GATEWAY + "/mcp"

        self.assert_problem(change, "protected resource")

    def test_scope_missing_from_resource_metadata(self):
        def change(routes):
            routes[("GET", PRM_PAGES_URL)][2]["scopes_supported"] = ["mcp"]

        self.assert_problem(change, "resource metadata does not list scope 'pages'")

    def test_foreign_authorization_server(self):
        def change(routes):
            routes[("GET", PRM_PAGES_URL)][2]["authorization_servers"] = ["https://other.example"]

        self.assert_problem(change, "authorization_servers")

    def test_issuer_mismatch(self):
        def change(routes):
            routes[("GET", ASM_URL)][2]["issuer"] = "https://other.example"

        self.assert_problem(change, "issuer")

    def test_registration_endpoint_missing_breaks_dynamic_registration(self):
        def change(routes):
            del routes[("GET", ASM_URL)][2]["registration_endpoint"]

        self.assert_problem(change, "registration_endpoint")

    def test_endpoint_on_another_host(self):
        def change(routes):
            routes[("GET", ASM_URL)][2]["token_endpoint"] = "https://other.example/oauth/token"

        self.assert_problem(change, "token_endpoint")

    def test_endpoint_on_a_lookalike_host(self):
        def change(routes):
            routes[("GET", ASM_URL)][2]["token_endpoint"] = GATEWAY + ".evil.example/oauth/token"

        self.assert_problem(change, "token_endpoint")

    def test_no_s256(self):
        def change(routes):
            routes[("GET", ASM_URL)][2]["code_challenge_methods_supported"] = ["plain"]

        self.assert_problem(change, "S256")

    def test_iss_parameter_off(self):
        def change(routes):
            routes[("GET", ASM_URL)][2]["authorization_response_iss_parameter_supported"] = False

        self.assert_problem(change, "authorization_response_iss_parameter_supported")

    def test_scope_missing_from_server_metadata(self):
        def change(routes):
            routes[("GET", ASM_URL)][2]["scopes_supported"] = ["mcp"]

        self.assert_problem(change, "authorization server does not list scope 'pages'")

    def test_anonymous_call_answered(self):
        def change(routes):
            routes[("POST", RESOURCE_PAGES)] = (200, {}, {"jsonrpc": "2.0", "id": 1, "result": {"tools": []}})

        self.assert_problem(change, "want 401")

    def test_challenge_without_resource_metadata(self):
        def change(routes):
            routes[("POST", RESOURCE_PAGES)] = (401, {"www-authenticate": 'Bearer realm="rapadura"'}, {})

        self.assert_problem(change, "WWW-Authenticate")

    def test_resource_metadata_missing_stops_the_check(self):
        routes = healthy_gateway()
        del routes[("GET", PRM_PAGES_URL)]
        with self.assertRaisesRegex(check_contract.ContractError, "status 404"):
            check_contract.check(GATEWAY, "pages", fake_fetch(routes))

    def test_metadata_not_json_stops_the_check(self):
        routes = healthy_gateway()
        routes[("GET", ASM_URL)] = (200, {}, b"<html>maintenance</html>")
        with self.assertRaisesRegex(check_contract.ContractError, "not JSON"):
            check_contract.check(GATEWAY, "pages", fake_fetch(routes))

    def test_metadata_requests_overlap_and_problems_follow_catalog_order(self):
        _, services = check_contract.load_service_inputs(check_contract.SERVICES, check_contract.BRAND)
        routes = healthy_gateway()
        routes[("GET", PRM_PAGES_URL)][2]["resource"] = "wrong"
        routes[("GET", PRM_MCP_URL)][2]["resource"] = "wrong"
        routes[("GET", ASM_URL)][2]["issuer"] = "wrong"
        fetch = fake_fetch(routes)
        ready = threading.Barrier(3, timeout=3)

        def wait_for_all_metadata(method, url, body=None):
            if method == "GET":
                ready.wait()
            return fetch(method, url, body)

        problems = check_contract.check_services(GATEWAY, iter(services), wait_for_all_metadata)
        self.assertEqual([p.split()[0] for p in problems], ["/mcp/pages:", "/mcp:", "issuer"])
        self.assertCountEqual([(m, url) for m, url, _ in fetch.calls], list(routes))

    def test_multi_service_check_propagates_discovery_errors_in_catalog_order(self):
        _, services = check_contract.load_service_inputs(check_contract.SERVICES, check_contract.BRAND)
        with self.assertRaises(check_contract.ContractError) as error:
            check_contract.check_services(GATEWAY, services, fake_fetch({}))
        self.assertIn(PRM_PAGES_URL, str(error.exception))

    def test_multi_service_catalog_checks_all_services(self):
        _, services = check_contract.load_service_inputs(check_contract.SERVICES, check_contract.BRAND)
        fetch = fake_fetch(healthy_gateway())
        problems = check_contract.check_services(GATEWAY, services, fetch)
        self.assertEqual(problems, [])
        posts = {call[1] for call in fetch.calls if call[0] == "POST"}
        self.assertEqual(posts, {RESOURCE_PAGES, RESOURCE_MCP})


class InputTests(unittest.TestCase):
    def test_reads_gateway_and_scope_from_the_packages(self):
        gateway, scope = check_contract.load_inputs(check_contract.LISTING, check_contract.MCP_TEMPLATE)
        self.assertEqual(gateway, "https://agents.rapadura.net")
        self.assertEqual(scope, "pages")

    def test_reads_multi_service_catalog(self):
        gateway, services = check_contract.load_service_inputs(check_contract.SERVICES, check_contract.BRAND)
        self.assertEqual(gateway, "https://agents.rapadura.net")
        self.assertEqual([s["id"] for s in services], ["pages", "mcp"])


class MainTests(unittest.TestCase):
    def run_main(self, routes, argv=None):
        out, err = io.StringIO(), io.StringIO()
        _, services = check_contract.load_service_inputs(check_contract.SERVICES, check_contract.BRAND)
        with mock.patch.object(check_contract, "http_fetch", fake_fetch(routes)), mock.patch.object(
            check_contract, "load_inputs", return_value=(GATEWAY, "pages")
        ), mock.patch.object(
            check_contract, "load_service_inputs", return_value=(GATEWAY, services)
        ), redirect_stdout(out), redirect_stderr(err):
            code = check_contract.main(argv or [])
        return code, out.getvalue(), err.getvalue()

    def test_ok(self):
        code, out, _ = self.run_main(healthy_gateway())
        self.assertEqual(code, 0)
        self.assertIn("contract ok", out)
        self.assertIn("/mcp/pages(pages)", out)
        self.assertIn("/mcp(mcp)", out)

    def test_legacy_single_service_mode(self):
        code, out, _ = self.run_main(healthy_gateway(), ["--listing", str(check_contract.LISTING)])
        self.assertEqual(code, 0)
        self.assertIn("contract ok", out)

    def test_problems_exit_1(self):
        routes = healthy_gateway()
        routes[("GET", ASM_URL)][2]["code_challenge_methods_supported"] = []
        code, _, err = self.run_main(routes)
        self.assertEqual(code, 1)
        self.assertIn("S256", err)

    def test_unreachable_exit_2(self):
        code, _, err = self.run_main({})
        self.assertEqual(code, 2)
        self.assertIn("contract check failed", err)


if __name__ == "__main__":
    unittest.main()
