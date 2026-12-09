# ChatGPT package

This directory contains a deterministic package builder for OpenAI's universal **Plugins** directory (shared by ChatGPT and Codex). It uses only Python's standard library. It writes `plugin.json`, `mcp.json`, and the allowlisted logo asset (`assets/icon.png` and `assets/logo.png`). It never archives a directory recursively, and includes no `skills/`, `.app.json`, lifecycle hooks, nonempty server `headers`, UI, local executable, API key, or secret.

## Build

The release builds from `chatgpt/listing.json`, committed in this repository: the public listing facts and nothing else. Values the owner has not verified yet stay `REPLACE …` placeholders, and the builder refuses them, so a release fails until they are filled.

1. Fill every placeholder in `chatgpt/listing.json` with verified, public facts. Do not add credentials, reviewer instructions, or extra fields.
2. Build locally with `python3 chatgpt/build.py --config chatgpt/listing.json --output dist/rapadura-chatgpt.zip`. The release workflow runs the same command on a tag.
3. Inspect the ZIP entries and validate both manifests in the OpenAI Plugins portal (`https://platform.openai.com/plugins`, **With MCP**) before use.

`listing.example.json` stays as the annotated template.

A `vX.Y.Z` tag builds the release ZIP in CI and attaches it to the GitHub Release; uploading it to OpenAI stays manual. See [docs/releasing.md](../docs/releasing.md).

The config requires OpenAI's current `displayName`, `shortDescription`, `longDescription`, `developerName`, `category`, `logoFile`, `websiteURL`, `supportURL`, `privacyPolicyURL`, and `termsOfServiceURL`, plus `gatewayURL`. Choose `category` from the current dashboard; this builder does not invent or hard-code categories. The logo is `assets/rapadura-icon-1024.png` (the design-system mark, 1024×1024 RGB, rendered from `favicon.svg`); the builder checks its PNG structure, square dimensions (48–4096 px), and 5 MiB size limit, then writes it only to the allowlisted icon/logo paths. OpenAI metadata character limits are also enforced (`displayName` and `shortDescription` 30 chars, `longDescription` 4000 chars, `developerName` 80 chars, URLs 1024 chars, up to three unique single-line `defaultPrompt` entries of at most 128 chars). Every URL must be absolute HTTPS, use a valid public DNS hostname, and be free of URL credentials or credential query parameters; the gateway must be an origin. The builder rejects placeholders, secret-bearing keys, unknown fields, and extra file/input declarations. `--allow-synthetic` exists only for synthetic tests and must never be used for release output.

OpenAI's manifest field reference requires `defaultPrompt` entries to omit app `@` mentions; `plugin.template.json` keeps `defaultPrompt` `@`-free while naming `Rapadura`, whereas manual prompts in `review-cases.md` pick `@Rapadura` explicitly so ChatGPT does not route page queries to ChatGPT's built-in `Pages` feature.

**Quota and listing note:** Reserving a page hostname via `reserve_page` consumes a site quota slot immediately, even before any version is published, while `list_pages` lists only live published static pages. Listing copy should state this explicitly so ChatGPT can explain slot totals (for example, `5 of 21 site slots used` in `publishing_options` when 4 pages are published and 1 slot is an empty reservation).

The MCP server points to `https://<gateway-origin>/mcp/pages`, uses only the `pages` OAuth scope, and uses OAuth 2.1 with PKCE (`S256`) and Dynamic Client Registration (`dcr`). Authorization, token, revocation, and registration endpoints come from `/.well-known/oauth-protected-resource/mcp/pages` and `/.well-known/oauth-authorization-server` (`authorization_response_iss_parameter_supported: true`; CIMD is not advertised). The package includes only the public OAuth fields derived from `gatewayURL` (`authorizationUrl`, `tokenUrl`, `registrationUrl`, and `resource` plus `"defaultScopes": []` alongside `"baseScopes": ["pages"]` so OpenAI does not fall back to default scopes outside `pages`) required by OpenAI's plugin importer, and never contains client secrets or reviewer credentials (OpenAI's ZIP importer rejects `test_credentials` and `reviewer_instructions`; reviewer access is entered in the portal's **Review details** drawer).

## Schema compatibility gate

Checked against OpenAI's Plugins documentation and live uploader on 2026-12-07: uploading `v0.1.2` without explicit `authorizationUrl`/`tokenUrl` failed in OpenAI's portal with `"Update the MCP authentication settings — Declare both authorizationUrl and tokenUrl for OAuth."`, proving OpenAI's live importer parses `mcpServers.<name>.extensions["com.openai"].auth` directly and requires those public endpoint URLs (`authorizationUrl`, `tokenUrl`, paired here with `registrationUrl`, `resource`, and `"defaultScopes": []`). Meanwhile, the portable MCP schema at `https://agent-plugins.org/schemas/1.0.0/mcp.schema.json` still defines `streamableHttpServer` with `additionalProperties: false`, permitting only `type`, `url`, and `headers` (rejecting `extensions`). `mcp.template.json` retains `extensions.com.openai.auth` with `authorizationUrl`, `tokenUrl`, `registrationUrl`, and `resource` derived from `gatewayURL` in `build.py` (and `contract/check_contract.py` asserts exact endpoint parity against live `/.well-known/oauth-authorization-server`). Do not claim portable-schema validation until upstream schemas reconcile `extensions`. The portable plugin schema (`plugin.schema.json`) permits the `extensions` container, but does not validate the contents of `extensions.com.openai`.

## Host and server confirmation behavior

OpenAI's Plugins guidelines (§6.3) and MCP server guide state that tool annotations (`readOnlyHint`, `destructiveHint`, `openWorldHint`) help ChatGPT and Codex choose confirmation behavior, and do **not** replace server-side authorization, validation, or confirmation for irreversible operations.

In rtio/rapadura's `internal/mcpserver/pages.go` (pinned by `TestPagesToolContract`), the seven `/mcp/pages` tools declare:
- Read-only (`readOnlyHint: true`, `destructiveHint: false`, `openWorldHint: false`, `idempotentHint: true`): `list_pages`, `get_page`, `publishing_options`, `get_publish_status`, `list_publish_operations`.
- State-changing writes (`readOnlyHint: false`, `destructiveHint: true`, `idempotentHint: true`): `reserve_page` (`openWorldHint: false`; allocates a quota slot) and `publish_page` (`openWorldHint: true`; complete replacement of public live files).

Observed ChatGPT behavior (rtio/rapadura#125): when the Rapadura plugin was set to **Always allow** in ChatGPT, writes executed without a host confirmation prompt; once **Always allow** was turned off, ChatGPT prompted the user to confirm before each write.

Server-side controls enforced by the gateway in rtio/rapadura (`internal/mcpserver/pages.go`, `internal/gateway/core_pages*.go`, `internal/gateway/core.go`):
- **Authorization and freshness:** OAuth tokens are bound to the `/mcp/pages` resource and `AgentProfilePages` grant (`requirePages`), checked against active `PHPcomRapadura` GitHub organization membership (60 s poll, 120 s max evidence age), and gated by `RAPADURA_PAGES_ENABLED`, `RAPADURA_PAGES_WRITES_ENABLED`, and `RAPADURA_AGENT_MUTATIONS`.
- **Ownership and isolation:** `ownedPageSite` restricts reads and writes to the signed-in caller's own static sites (foreign sites and `KindApp` sites return `not_found`, even for operators). `/mcp/pages` exposes no site-deletion tool, and `publish_page` retains earlier live versions (up to 20 per site) for rollback.
- **Pre-accept validation and concurrency:** `validatePageFiles` rejects invalid paths/types/sizes (`pagesExplained`) before creating an operation; `publish_page` requires explicit non-negative `expected_version` (`version_conflict` 409 on stale writes) and `request_key` (`request_key_conflict` on payload reuse mismatch).
- **Operation states and holds:** `pageOperationView` accurately surfaces non-final (`queued`, `running`, `awaiting_approval`, `needs_attention`) and `held` outcomes (`ReasonHeld`: "The version is held for review; it is not published.") as tested in `TestPagesMCPOperationStates`. Note that static-site writes via `/mcp/pages` do **not** create a server-side approval hold (`ReasonHeld` / `awaiting_approval` applies to agent writes on container apps with secrets on `/mcp`) and `/mcp/pages` does not use MCP elicitation. Confirming with OpenAI's review team whether `destructiveHint: true` plus these server-side guards satisfies their confirmation requirement—given ChatGPT's user-configurable **Always allow** setting—is an open owner-only portal check.

## Public listing facts and owner-only blockers

### Verified repository facts

- Service / publisher name in repo legal pages and UI: `Rapadura Network` (`landing/site/privacy.html`, `landing/site/terms.html`)
- Public website URL: `https://rapadura.net` (live HTTP 200)
- Public ChatGPT support / help page URL: `https://agents.rapadura.net/docs/en/chatgpt.html` (live HTTP 200; note `/docs/en/chatgpt` without `.html` returns 404)
- Public privacy-policy URL: `https://rapadura.net/privacy` (`landing/site/privacy.html`)
- Public terms URL: `https://rapadura.net/terms` (`landing/site/terms.html`)
- Public contact email: `r@rapadura.net` (`landing/site/privacy.html`, `landing/site/terms.html`, `docs/en/chatgpt.md`)
- Directory icon/logo asset: `assets/rapadura-icon-1024.png` (1024×1024 RGB PNG)

### Owner-only blockers (remain blank until owner completes portal steps and supplies evidence)

- Remaining placeholders in `chatgpt/listing.json` filled from the signed-in OpenAI dashboard and strict release ZIP verified (`developerName`, OpenAI dashboard `category`): `developerName: "Rapadura Network"`, `category: "Developer Tools"` (`2026-12-07`; strict `chatgpt/build.py` verified).
- OpenAI verified **Developer identity** in organization settings (`https://platform.openai.com/settings/organization/general`): **Verified** on `Personal` organization (**Individual: Approved**, `2026-12-07`).
- Verified publisher domain and live `/.well-known/openai-apps-challenge` token verification evidence: **`agents.rapadura.net` verified (`Domain verified`)** in the `Personal` org portal on `2026-12-08`, backed by live `/.well-known/openai-apps-challenge` HTTP `200` (without committing the token).
- Approved public access-request route (currently email `r@rapadura.net`): ____________________
- OpenAI portal ZIP upload & live schema check (`mcpServers.rapadura.extensions.com.openai.auth` vs discovery-only `mcp.json`): **`v0.1.5` ZIP verified live on `2026-12-08`** (`plugin_asdk_app_6b185cc46e0c8191840d8c939c2089cd`, `0.1.5 · Draft`): `Domain verified`, **MCPs → `rapadura` → Connect** succeeded via DCR (`pages`-only consent) with `Authentication: Authorized`, server instructions and all 7 tools discovered (`get_page`, `get_publish_status`, `list_pages`, `list_publish_operations`, `publish_page`, `publishing_options`, `reserve_page`), and `No findings in the latest MCP scan.`; `5/5` positive & `3/3` negative test cases loaded; **Review information** saved (`0` findings).
- OpenAI review confirmation check (`destructiveHint: true` + server-side guards vs ChatGPT **Always allow**): ____________________
- Dedicated reviewer account and sign-in steps entered only in OpenAI portal **Review details** (no MFA/email code barrier; never stored in repo): Entered in OpenAI portal **Review information** on `2026-12-08` (non-MFA GitHub OAuth test account in `PHPcomRapadura`; not stored in repo).
- Public-directory eligibility disclosure for manually admitted GitHub org community (R-01): ____________________
- Live ChatGPT desktop/mobile acceptance runs (rtio/rapadura#123), accessible walkthrough video, automated scan findings, submission receipt, approval evidence, and public listing URL: Walkthrough video recorded and attached on GitHub Release (`https://github.com/rtio/rapadura-directory/releases/download/v0.1.5/rapadura-chatgpt-walkthrough-v0.1.5.mp4`), **`0.1.5 · In review`** submitted on `2026-12-08` (`plugin_asdk_app_6b185cc46e0c8191840d8c939c2089cd`, `Review status: In review`); live mobile acceptance runs (`rtio/rapadura#123`), OpenAI review disposition, approval, and public listing URL remain pending.

Blank fields are release blockers, not assumed successes. Package generation does not establish provider review, approval, verification, eligibility, or publication.

## References

- OpenAI plugin packaging: https://developers.openai.com/plugins/build/plugins
- OpenAI plugin submission: https://developers.openai.com/plugins/deploy/submission
- OpenAI ChatGPT connection & testing: https://developers.openai.com/plugins/deploy/connect-chatgpt
- OpenAI plugin guidelines: https://developers.openai.com/plugins/plugin-guidelines
- Portable plugin schema: https://agent-plugins.org/schemas/1.0.0/plugin.schema.json
- Portable MCP schema: https://agent-plugins.org/schemas/1.0.0/mcp.schema.json
- Rapadura pages and membership help: https://github.com/rtio/rapadura-docs/blob/main/docs/en/chatgpt.md
- Shared assistant help: https://github.com/rtio/rapadura-docs/blob/main/docs/en/assistant-pages.md
- ChatGPT release evidence record: [release-evidence/chatgpt.md](../release-evidence/chatgpt.md)
