# How it works

## One server, several listings

Every client—today ChatGPT, Codex, and Claude, and tomorrow future assistant directories such as Grokbot, Muse, Antigravity, and others—talks to the same server: the gateway's MCP endpoint for pages.

```
ChatGPT / Codex ──┐
Claude (web)      ├──>  https://agents.rapadura.net/mcp/pages   (rtio/rapadura, gateway)
Claude Code       │        OAuth 2.1: dynamic registration, PKCE S256, scope "pages"
Future players ───┘
```

Every listing in this repository is a pointer to that endpoint plus the words a marketplace shows around it.

- **ChatGPT package** (`chatgpt/`): `plugin.json` (name, copy, prompts, legal URLs), `mcp.json` (the URL, `oauth` with `dcr`, base scope `pages`) and the logo, zipped. The OpenAI Plugins directory serves ChatGPT and Codex.
- **Claude plugin** (`claude/plugin/`): `.claude-plugin/plugin.json`, an `.mcp.json` with one `http` server at the same URL (no headers, no credentials) and the icon. It is listed twice: in this repository's own Claude Code marketplace, and in the Claude directory as a plugin bundle.
- **Claude connector**: a portal entry with the same URL. Its field map is `claude/submission.md`.

None of them contains a tool. The clients read tools and in-chat views from the server when they connect, while directory portals differ in whether they follow git, require a manual upload, or are form-managed:

| What changed | Claude **Plugin bundle** | Claude **MCP connector** | OpenAI **Plugins (ChatGPT & Codex)** |
|---|---|---|---|
| **Gateway tools, behavior, annotations, or MCP App views (`ui://rapadura/*-vN.html`) in `rtio/rapadura`** | **Automatic on gateway deploy.** Clients discover tools and views live from `/mcp/pages`; no release here needed. | **Live tools update on gateway deploy.** The directory's stored snapshot of tools/descriptions refreshes only when re-synced in `/directory/manage/rapadura/edit`. | **Automatic scan, review-gated.** OpenAI's daily/continuous scan detects tool and view (`_meta.ui`) updates; new tools wait for OpenAI approval before going live. Cut a release here only to retake `assets/screenshots/` or review cases for a new view version. |
| **Listing copy, prompts, icon, legal URLs, or manifest (`plugin.json` / `mcp.json`) in `rtio/rapadura-directory`** | **Automatic after tagging `vX.Y.Z`.** `.github/workflows/release.yml` fast-forwards `origin/release`, and Claude checks `release` automatically (~every 6h, or on demand via **Check for new commits**). With `Auto-publish: Yes`, later versions that pass checks can publish or enter Anthropic review automatically *(v1 requires clicking **Request publishing** once the security scan passes)*. *(Exception: Claude locks the plugin's listing icon after the first submit; changing `icon.png` later does not change the listing.)* | **Manual in portal.** `/directory/manage/rapadura/edit` is form-managed, not git-tracked. Keep `claude/submission.md` updated in git as the field map, then apply edits in the portal. | **Manual upload.** OpenAI documents no upload API or CLI. Tagging `vX.Y.Z` builds and attaches `rapadura-chatgpt-vX.Y.Z.zip` to the GitHub Release; download it and run **Upload plugin to make changes** / **Upload new version** → **Submit for review** → **Publish** on `platform.openai.com/plugins`. |
| **MCP URL or OAuth scope** | **Gateway deploy + `vX.Y.Z` tag here.** | **Gateway deploy + portal edit** (`/directory/manage/rapadura/edit`). | **Gateway deploy + manual ZIP upload.** *(Changing the MCP URL of an existing OpenAI listing also requires OpenAI support.)* |

Separate from the public directories, the **Claude Code marketplace** (this repository itself) updates as soon as changes merge to `main`, and installed copies upgrade when `version` changes.

## The contract

The listings assume three things about the server. If the gateway changes any of them, the listings go stale and nothing in rapadura's own tests would say so:

1. `/.well-known/oauth-protected-resource/mcp/pages` names the resource `…/mcp/pages`, this gateway as its authorization server, and the scope `pages`.
2. `/.well-known/oauth-authorization-server` has this gateway as issuer, exact `/oauth/authorize`, `/oauth/token`, and `/oauth/register` endpoints derived from `gatewayURL` (dynamic registration), `S256`, `iss` in the response, and the scope `pages`.
3. An anonymous call to `/mcp/pages` gets `401` with `WWW-Authenticate: Bearer … resource_metadata="…/.well-known/oauth-protected-resource/mcp/pages"`. That challenge is how ChatGPT and Claude find the sign-in flow.

`contract/check_contract.py` checks exactly that against production. It reads the gateway from `chatgpt/listing.json` and the scope from `chatgpt/mcp.template.json`, the same files the package is built from. It runs on every change, on every release, and daily, because the gateway changes in another repository.

It uses discovery only, on purpose. Listing the tools would need a signed-in token, which means a reviewer credential stored in CI. In exchange, the check cannot see tool names. The gateway's side of that is rapadura's `TestPagesToolContract`, which pins the seven tools and their annotations.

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
| `test` | The builder, contract and consistency tests |
| `claude-plugin` | `claude plugin validate --profile directory --strict` on the plugin (the directory's own submission checks), and `--strict` on the marketplace. Claude Code is pinned in `CLAUDE_CODE_VERSION`. |
| `chatgpt-package` | Builds `dist/rapadura-chatgpt-ci.zip` strictly from `chatgpt/listing.json` (without `--allow-synthetic`) and uploads it as a 7-day CI preview artifact, catching placeholders, metadata regressions, or broken assets on every change. |
| `contract` | The live contract above |

`release.yml`: on a `vX.Y.Z` tag. See [releasing.md](releasing.md).

## Why the ChatGPT upload is manual

OpenAI documents no API or CLI for the Plugins directory. Each package version is a ZIP uploaded in the dashboard, checked, reviewed and then published. CI produces the exact ZIP and stops there. The Claude directory plugin bundle, by contrast, follows the `release` branch of this public repository so CI can publish commits to it, while the Claude MCP connector is form-managed in the portal (`/directory/manage/rapadura/edit`).

To add another assistant directory or marketplace (such as Grokbot, Muse, or Antigravity), follow [adding-a-directory.md](adding-a-directory.md).
