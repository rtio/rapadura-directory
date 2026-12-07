# How it works

## One server, several listings

Every client talks to the same hosted gateway (`https://agents.rapadura.net`, served by `rtio/rapadura`) across two public member endpoints using OAuth 2.1 with Dynamic Client Registration and PKCE `S256`:

```
ChatGPT / Codex / Dots / Claude Web / Duet / M365 / Muse ─> /mcp/pages  (scope "pages", 7 tools + MCP Apps cards)
Cursor / Claude Code / Grok / Gemini CLI / Antigravity /  ─> /mcp        (scope "mcp", 20 site, domain & version tools)
Copilot / VS Code / Muse Code / Windsurf / Zed / OpenCode
```

A single structured catalog (`catalog/brand.json`, `catalog/services.json`, `catalog/platforms.json`) plus shared Agent Skills (`skills/`) drives every platform manifest, client config, Official MCP Registry `server.*.json`, deeplink, and [compatibility-matrix.md](compatibility-matrix.md) via `tools/adapters/` and `python3 tools/generate.py`:

- **ChatGPT package** (`chatgpt/`): `plugin.json`, `mcp.json` (`oauth` + `dcr`, base scope `pages`, explicit OAuth endpoints), and logo, zipped for OpenAI Plugins (ChatGPT, Codex & Dots).
- **Claude plugin** (`claude/plugin/`) & **Claude Code marketplace** (`.claude-plugin/marketplace.json`): `rapadura` (`/mcp/pages`, submitted to Claude Directory as a plugin bundle + used by Claude Duet) and `rapadura-sites` (`/mcp`, installable immediately in Claude Code).
- **Claude connector**: portal entry pointing at `https://agents.rapadura.net/mcp/pages`. Its field map is `claude/submission.md`.
- **Platform bundles & configs** (`platforms/`): Cursor (`.cursor-plugin/` + `.mdc` + `cursor://`), Codex (`.agents/plugins/` + `.codex-plugin/`), Grok (`.grok-plugin/` + `xai-org/plugin-marketplace` entry), Gemini CLI (`gemini-extension.json`), Google Antigravity (`plugin.json` + `mcp_config.json`), GitHub Copilot & VS Code (Agent Plugins 1.0 + `vscode:` deeplinks), Microsoft 365 Copilot (`RemoteMCPServer`), Meta Muse (`muse-code-settings.json` + `platform.muse.ai` kit), Official MCP Registry (`server.*.json`), and universal clients (`platforms/clients/`).

None of them contains a tool. The clients read tools and in-chat views from the server when they connect, while directory portals differ in whether they follow git, require a manual upload, or are form-managed:

| What changed | Claude **Plugin bundle** | Claude **MCP connector** | OpenAI **Plugins (ChatGPT & Codex)** |
|---|---|---|---|
| **Gateway tools, behavior, annotations, or MCP App views (`ui://rapadura/*-vN.html`) in `rtio/rapadura`** | **Automatic on gateway deploy.** Clients discover tools and views live from `/mcp/pages`; no release here needed. | **Live tools update on gateway deploy.** The directory's stored snapshot of tools/descriptions refreshes only when re-synced in `/directory/manage/rapadura/edit`. | **Automatic scan, review-gated.** OpenAI's daily/continuous scan detects tool and view (`_meta.ui`) updates; new tools wait for OpenAI approval before going live. Cut a release here only to retake `assets/screenshots/` or review cases for a new view version. |
| **Listing copy, prompts, icon, legal URLs, or manifest (`plugin.json` / `mcp.json`) in `rtio/rapadura-directory`** | **Automatic after tagging `vX.Y.Z`.** `.github/workflows/release.yml` fast-forwards `origin/release`, and Claude checks `release` automatically (~every 6h, or on demand via **Check for new commits**). With `Auto-publish: Yes`, later versions that pass checks can publish or enter Anthropic review automatically *(v1 requires clicking **Request publishing** once the security scan passes)*. *(Exception: Claude locks the plugin's listing icon after the first submit; changing `icon.png` later does not change the listing.)* | **Manual in portal.** `/directory/manage/rapadura/edit` is form-managed, not git-tracked. Keep `claude/submission.md` updated in git as the field map, then apply edits in the portal. | **Manual upload.** OpenAI documents no upload API or CLI. Tagging `vX.Y.Z` builds and attaches `rapadura-chatgpt-vX.Y.Z.zip` to the GitHub Release; download it and run **Upload plugin to make changes** / **Upload new version** → **Submit for review** → **Publish** on `platform.openai.com/plugins`. |
| **MCP URL or OAuth scope** | **Gateway deploy + `vX.Y.Z` tag here.** | **Gateway deploy + portal edit** (`/directory/manage/rapadura/edit`). | **Gateway deploy + manual ZIP upload.** *(Changing the MCP URL of an existing OpenAI listing also requires OpenAI support.)* |

Separate from the public directories, the **Claude Code marketplace** (this repository itself) updates as soon as changes merge to `main`, and installed copies upgrade when `version` changes.

## The contract

The listings assume three things about each gateway service listed in `catalog/services.json` (`/mcp/pages` and `/mcp`). If the gateway changes any of them, the listings go stale and nothing in rapadura's own tests would say so:

1. `resourceMetadataPath` (`/.well-known/oauth-protected-resource/mcp/pages` and `/.well-known/oauth-protected-resource/mcp`) names the resource URL, this gateway as its authorization server, and the expected `oauthScope`.
2. `/.well-known/oauth-authorization-server` has this gateway as issuer, exact `/oauth/authorize`, `/oauth/token`, and `/oauth/register` endpoints derived from `gatewayURL` (dynamic registration), `S256`, `iss` in the response, and every supported scope declared in `oauthScopesSupported`.
3. An anonymous call to each endpoint gets `401` with `WWW-Authenticate: Bearer … resource_metadata="…/.well-known/oauth-protected-resource/…"`. That challenge is how ChatGPT, Claude, Cursor, VS Code, Codex, Grok, Gemini CLI, and other MCP clients discover OAuth automatically.

`contract/check_contract.py` verifies every service in `catalog/services.json` against live production on every push, PR, release, and daily at `09:17 UTC`. (When `--services` is disabled, `--listing` and `--template` still test `/mcp/pages` standalone.)

It uses discovery only, on purpose. Listing tools would need a signed-in token, which means storing a credential in CI. In exchange, the check cannot inspect live tool names; gateway tests in `rtio/rapadura` (`TestPagesToolContract`) enforce the server's tool schemas directly.

| Exit | Meaning |
|---|---|
| 0 | The contract holds |
| 1 | The contract is broken. Each problem is printed (`contract broken: …`). |
| 2 | The check could not run: the gateway is unreachable, or a document is missing or is not JSON |

## The packages agree with each other

Each package names the same facts in its own file. `tests/consistency_test.py` fails if any of these drift apart:

- the Claude plugin's server URL is `gatewayURL` + `/mcp/pages`, with no headers;
- both packages carry the same `version` and privacy policy;
- the ChatGPT package asks for the `pages` scope alone;
- the plugin's icon is the shared icon, byte for byte;
- the marketplace lists the plugin by its own name, at a path that exists.

## What CI runs

`ci.yml`: on every push to `main`, every pull request, daily at 09:17 UTC, and on demand.

| Job | What it proves |
|---|---|
| `test` | The ChatGPT builder, multi-service contract checks, cross-package consistency tests, screenshot checks, and `tools/tests/` (catalog, icons, generator, validator, packager, extensibility) |
| `generate-and-validate` | Zero icon drift (`build_icons.py --check`), zero catalog/platform drift (`generate.py --check`), strict schema/skill/deeplink/privacy validation (`validate.py`), and valid relative Markdown links |
| `claude-plugin` | `claude plugin validate --profile directory --strict` on `claude/plugin`, `--strict` on `platforms/claude-code/rapadura-sites`, and `--strict` on the marketplace (pinned via `CLAUDE_CODE_VERSION`) |
| `chatgpt-package` | Builds `dist/rapadura-chatgpt-ci.zip` strictly without `--allow-synthetic` and builds all deterministic `tools/build_packages.py` archives, uploading them as 7-day CI artifacts |
| `contract` | Live discovery contract across both `/mcp/pages` and `/mcp` |

`release.yml`: on a `vX.Y.Z` tag. See [releasing.md](releasing.md).

## Why the ChatGPT upload is manual

OpenAI documents no API or CLI for the Plugins directory. Each package version is a ZIP uploaded in the dashboard, checked, reviewed and then published. CI produces the exact ZIP and stops there. The Claude directory plugin bundle, by contrast, follows the `release` branch of this public repository so CI can publish commits to it, while the Claude MCP connector is form-managed in the portal (`/directory/manage/rapadura/edit`).

To add a new Rapadura MCP service or onboard a new AI platform (keeping everything driven cleanly from `catalog/` and `skills/`), follow [adding-a-directory.md](adding-a-directory.md). For platform coverage and blockers, see [compatibility-matrix.md](compatibility-matrix.md) and [unsupported-platforms.md](unsupported-platforms.md).
