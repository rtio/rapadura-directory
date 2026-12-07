# Adding a new assistant directory

Use this playbook when adding Rapadura to a new assistant marketplace or directory—such as **Grokbot**, **Muse**, **Antigravity (Anti Gravity)**, or others.

The repository already connects ChatGPT/Codex and Claude through [how-it-works.md](how-it-works.md) and [releasing.md](releasing.md). Every new directory follows the same pattern: point at the one shared server, automate every consistency check that can run without credentials, and document honestly where git stops and manual portal work starts.

## Shared architecture (one server, N directories)

Every assistant client talks to the same remote MCP endpoint:

- **Endpoint:** `https://agents.rapadura.net/mcp/pages`
- **Auth:** OAuth 2.1 with Dynamic Client Registration (`dcr`), PKCE `S256`, RFC 9207 `iss` parameter, and scope `pages` alone
- **Tools & UI views:** 7 tools served from `rtio/rapadura` (plus optional `ui://rapadura/*-vN.html` MCP Apps views)

This public repository holds **zero server code** and **zero secrets**. Adding a new directory means adding that directory's packaging, field map, validation, and release automation here while keeping the gateway server shared.

## Step 1 — Classify the player's sync and update model

Before writing packaging code, determine how the target marketplace receives updates after launch. Existing directories fall into three models:

1. **Git-tracked branch or registry** (e.g., **Claude Plugin bundle** tracking `origin/release` via webhook or ~6h poll with `Auto-publish: Yes`, or this repo's **Claude Code marketplace** tracking `main`):
   - Tagging `vX.Y.Z` (or merging to `main`) feeds the directory automatically.
   - Check whether v1 still requires a manual action after the first security scan (Claude's plugin bundle stops in **Needs you** until **Request publishing** is clicked once), and which fields lock permanently after the first submit (Claude locks the plugin's listing icon).
2. **Portal form-managed listing** (e.g., **Claude MCP connector** at `/directory/manage/rapadura/edit`):
   - **Not git-tracked.** Every listing edit (copy, icon, docs/legal URLs) is manual in the portal, tool snapshot refreshes require a manual portal re-sync, and MCP URL or OAuth scope changes require a **gateway deploy + portal edit**.
   - Keep `<player>/submission.md` in git as the version-controlled field map so portal values never depend on memory.
3. **Uploadable package archive** (e.g., **OpenAI Plugins ZIP** for ChatGPT and Codex):
   - If the vendor exposes no upload API or CLI, CI builds a deterministic archive on `vX.Y.Z` tags and attaches it to the GitHub Release; a human uploads it, submits for review, and publishes in the dashboard.
   - If the vendor provides a documented publish API or CLI, wire it as an isolated `release.yml` job using scoped CI secrets without weakening other channels.

Once verified against the portal, document three questions for the new player in [README.md](../README.md) and [how-it-works.md](how-it-works.md):

| Change type | Example propagation to document per channel |
|---|---|
| **Gateway tools, behavior, annotations, or UI views** (`rtio/rapadura`) | Does the directory discover live on connect, rescan on a schedule (with review gating on new tools), or require a manual portal re-sync for its snapshot? |
| **Listing copy, prompts, icon, legal URLs, or manifest** (`rtio/rapadura-directory`) | Automatic on `vX.Y.Z` / branch fast-forward, manual in portal (form-managed), or manual/CLI package upload? Which fields lock after first submit? |
| **MCP URL or OAuth scope** | Gateway deploy + (`vX.Y.Z` tag here \| manual portal edit \| manual archive upload + vendor support)? |

## Step 2 — Repository files and invariants to add

Create a self-contained directory `<player>/` (for example `grokbot/`, `muse/`, `antigravity/`) matching the existing channel layout:

1. **Channel overview (`<player>/README.md`):**
   - Purpose, build/validation commands, host confirmation/security behavior, verified repository facts, and an **Owner-only blockers** table where unverified items stay visibly blank (`____________________`) until portal verification is completed.
2. **Manifest templates, strict builder, and unit tests:**
   - Reuse standard-library Python where possible (see [chatgpt/](../chatgpt/)). Build deterministically from allowlisted files only (never zip a directory recursively).
   - Reject `REPLACE …` placeholders, secret-bearing keys, URL credentials, non-HTTPS URLs, unknown fields, and invalid icon dimensions/formats.
   - Provide `<player>/*_test.py` unit tests covering valid builds, placeholder rejection, strict limits, and secret rejection.
3. **Portal field map and review cases (`<player>/submission.md`, `<player>/review-cases.md`):**
   - Map every portal step/field to verified copy and URLs, include the public-policy checklist, and keep dated status evidence separate from acceptance/publication claims.
   - Pair synthetic reviewer prompts with the 7 `/mcp/pages` tools (and screenshots if the portal accepts them).
4. **Reuse shared brand and media assets:**
   - Reuse [`assets/rapadura-icon-1024.png`](../assets/rapadura-icon-1024.png) and [`assets/screenshots/`](../assets/screenshots/) (`01`–`04`, PNG, `>= 1000 px` wide checked by [`tests/screenshots_test.py`](../tests/screenshots_test.py)) instead of duplicating brand artwork under a new player directory.
5. **Cross-package consistency tests ([`tests/consistency_test.py`](../tests/consistency_test.py)):**
   - Add assertions ensuring the new player agrees with existing listings on:
     - exact gateway MCP endpoint (`gatewayURL` + `/mcp/pages`), with no static auth headers or embedded secrets;
     - `version` (whenever the player uses the repo's unified `vX.Y.Z` release cadence);
     - legal URLs (`https://rapadura.net/privacy`, and `termsOfServiceURL` if declared);
     - OAuth scope (`pages` alone);
     - byte-for-byte identity with `assets/rapadura-icon-1024.png` (no symlinks).
6. **Live contract check ([`contract/check_contract.py`](../contract/check_contract.py) & `contract/*_test.py`):**
   - If the new player inspects extra fields on `/.well-known/oauth-protected-resource/mcp/pages`, `/.well-known/oauth-authorization-server`, or the anonymous `401` `WWW-Authenticate` challenge, add them cleanly to `check()`.
   - Keep `check_contract.py` strictly **discovery-only** (no tokens, no `tools/list`, no reviewer credentials in CI).

## Step 3 — CI and decoupled release jobs

1. **Continuous validation ([`.github/workflows/ci.yml`](../.github/workflows/ci.yml)):**
   - Run the new player's unit tests, validator CLI (pin any external CLI tool version like `CLAUDE_CODE_VERSION`), and strict package build (no `--allow-synthetic` for committed facts).
   - `ci.yml` already runs daily at `09:17 UTC` so gateway drift in `rtio/rapadura` surfaces here immediately.
2. **Decoupled release jobs ([`.github/workflows/release.yml`](../.github/workflows/release.yml)):**
   - Keep `verify` as the single gate on `main` ancestry, version tag parity, unit tests, strict validators, and live `check_contract.py`.
   - Add the new player's release step as an **independent job with `needs: verify`** (or `needs: [verify, github-release]` when uploading release artifacts). Never serialize unrelated marketplaces behind one another—a blocked upload or missing owner fact in one channel must not halt releases for other channels.
3. **Pull request and review gate:**
   - Open all changes as GPG-signed commits in a pull request against `main`.
   - Wait for **all CI checks** and **code review (including CodeRabbit)** to pass before merging. Tag `vX.Y.Z` on `main` only when releasing listing or manifest changes.

## Step 4 — Portal onboarding and first submission checklist

Work through these steps in order when bringing up a new developer portal:

1. **Rapadura-owned organization and developer identity:** Complete publisher/developer verification only inside a Rapadura-owned account or organization—never an employer, personal third-party, or shared non-Rapadura organization.
2. **Domain verification (`/.well-known/*`):**
   - Add an environment variable / CLI flag to the gateway in `rtio/rapadura` (following the `RAPADURA_OPENAI_APPS_CHALLENGE` pattern) that serves `text/plain` when set and `404` when empty.
   - Set the challenge value only in deployment config—**never** commit live verification tokens to this public repository.
   - Confirm multiple consecutive `curl -i` checks against production return HTTP `200` with the exact trimmed token before clicking **Verify** in the portal.
3. **Validate against the live portal importer early:**
   - Public schemas and portal forms frequently diverge. Upload/connect a real package early in draft mode before finalizing templates.
   - *(Lesson from OpenAI)*: `agent-plugins.org`'s portable `mcp.schema.json` rejects `extensions`, yet OpenAI's live importer parses `mcpServers.<name>.extensions["com.openai"].auth` and explicitly requires `authorizationUrl` and `tokenUrl` (paired with `registrationUrl`) to avoid upload rejection.
4. **Live tool, annotation, and UI view inspection:**
   - Trigger the portal's live server connect / scan and verify it discovers all 7 tools (`list_pages`, `get_page`, `publishing_options`, `reserve_page`, `publish_page`, `get_publish_status`, `list_publish_operations`) and all `ui://rapadura/*-v1.html` resources cleanly.
   - Check tool annotations (`readOnlyHint`, `destructiveHint`, `openWorldHint`, `idempotentHint`, plus `annotations.title` if the portal warns on missing display titles).
5. **Dedicated reviewer credentials and walkthroughs:**
   - Provision a dedicated, non-MFA demo/test reviewer account seeded with synthetic pages only. Enter credentials **only** inside the vendor portal's secure reviewer drawer with an owner and cleanup/expiry plan—never in git, PRs, screenshots, or recordings.
   - Record an accessible demo walkthrough video using synthetic pages if the portal requires one.
6. **Submit and record dated evidence accurately:**
   - Update `<player>/submission.md` and add `release-evidence/<player>.md` distinguishing observed submission states (`Draft`, `Scanning`, `In review`, `Publish requested`) from actual `Approved` or publicly listed status.
   - Run the acceptance matrix (create/replace page, inventory exclusions, cross-client parity with Claude/ChatGPT, refusals, disconnect/revocation).

## Step 5 — Pitfalls learned from Claude and OpenAI

Keep these hard-won lessons in mind for Grokbot, Muse, Antigravity, and future directories:

- **Icon corners and dark-mode rendering:** Rounded SVG favicons fetched through third-party proxies (like Google `s2/favicons`) can be flattened into indexed PNGs with opaque white corners that look broken on dark sidebars. Prefer clean high-res assets (`assets/rapadura-icon-1024.png`, full-bleed `#e8884a` 1024×1024 RGB PNG) or a verified transparent rounded SVG URL (`https://rapadura.net/_landing/favicon.svg`), and check whether the portal **locks the listing icon after the first submit**.
- **Form-managed vs. git-tracked state:** Some portals (like Claude's MCP connector at `/directory/manage/rapadura/edit`) do not read listing fields or tool lists automatically from git. Document clearly what requires manual portal clicks versus a `vX.Y.Z` tag or gateway deploy.
- **First-submit manual publish trigger:** Even portals with `Auto-publish: Yes` for later versions can pause after the initial v1 security scan waiting for an explicit human click (e.g., Claude Plugin bundle's **Request publishing**).
- **Host confirmation settings vs. server enforcement:** Assistants can let users toggle "Always allow" for writes (observed in ChatGPT), bypassing host prompts. Rely on the gateway's mandatory authorization, ownership, `expected_version`, `request_key`, and version-retention guards—never host hints alone.
- **Quota and visibility disclosures:** State clearly in listing copy and reviewer notes that `reserve_page` consumes a site quota slot before any version is published (so used slots in `publishing_options` can exceed `list_pages`), and that published static pages are **publicly reachable** to anyone with the URL.
- **Canonical URLs and subdomain links:** Link exact HTTP `200` documentation URLs (for example `https://agents.rapadura.net/docs/en/claude.html` and `https://agents.rapadura.net/docs/en/chatgpt.html`, since extensionless paths return `404`). Published pages live across per-site subdomains (`*.rapadura.space`, `*.rapadura.net`), so do not configure link allowlists that fail to match subdomains if confirmation modals are desired.
- **MCP URL immutability:** Treat `https://agents.rapadura.net/mcp/pages` as stable once listed. Changing a listed MCP URL later requires coordinated gateway deployment, manual portal edits or package uploads, and sometimes vendor support intervention.
