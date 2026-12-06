# How it works

## One server, several listings

There is exactly one thing a member's assistant talks to: the gateway's MCP endpoint for pages.

```
ChatGPT / Codex ──┐
Claude (web)      ├──>  https://agents.rapadura.net/mcp/pages   (rtio/rapadura, gateway)
Claude Code ──────┘        OAuth 2.1: dynamic registration, PKCE S256, scope "pages"
```

Every listing in this repository is a pointer to that endpoint plus the words a marketplace shows around it.

- **ChatGPT package** (`chatgpt/`): `plugin.json` (name, copy, prompts, legal URLs), `mcp.json` (the URL, `oauth` with `dcr`, base scope `pages`) and the logo, zipped. The OpenAI Plugins directory serves ChatGPT and Codex.
- **Claude plugin** (`claude/plugin/`): `.claude-plugin/plugin.json`, an `.mcp.json` with one `http` server at the same URL (no headers, no credentials) and the icon. It is listed twice: in this repository's own Claude Code marketplace, and in the Claude directory as a plugin bundle.
- **Claude connector**: a portal entry with the same URL. Its field map is `claude/submission.md`.

None of them contains a tool. The clients ask the server for its tools when they connect, so:

| A change to… | Ships with | Needs a release here? |
|---|---|---|
| a tool's behaviour, text or annotations; a new tool | a gateway deploy | No. OpenAI's daily scan picks it up, and new tools wait for OpenAI's approval. |
| an in-chat view (`ui://rapadura/*-vN.html`, MCP Apps) | a gateway deploy | Only to retake `assets/screenshots/` and the reviewer cases when a view gets a new version. The views and each tool's `_meta.ui` are part of what OpenAI's continuous review scans. |
| the listing's name, copy, prompts, icon, legal URLs | a release here | Yes |
| the MCP URL or the OAuth scope | a gateway deploy **and** a release here | Yes. Changing the URL of an existing OpenAI listing also needs OpenAI support. |

## The contract

The listings assume five things about the server. If the gateway changes any of them, the listings go stale and nothing in rapadura's own tests would say so:

1. `/.well-known/oauth-protected-resource/mcp/pages` names the resource `…/mcp/pages`, this gateway as its authorization server, and the scope `pages`.
2. `/.well-known/oauth-authorization-server` has this gateway as issuer, its endpoints on the gateway, a registration endpoint (dynamic registration), `S256`, `iss` in the response, and the scope `pages`.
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
| `chatgpt-package` | The ZIP builds from the committed listing. It uses `--allow-synthetic` while owner-only placeholders remain, and the result is a 7-day preview artifact, never a release. |
| `contract` | The live contract above |

`release.yml`: on a `vX.Y.Z` tag. See [releasing.md](releasing.md).

## Why the ChatGPT upload is manual

OpenAI documents no API or CLI for the Plugins directory. Each package version is a ZIP uploaded in the dashboard, checked, reviewed and then published. CI produces the exact ZIP and stops there. The Claude directory, by contrast, follows a branch of a public repository, so CI can publish to it.
