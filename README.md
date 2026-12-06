# rapadura-directory

This repository holds the Rapadura listings in the ChatGPT Plugins directory and the Claude Connectors Directory. It builds and releases them separately from the gateway in [rtio/rapadura](https://github.com/rtio/rapadura).

Neither listing contains tools or code. Each one names a URL (`https://agents.rapadura.net/mcp/pages`), an OAuth scope (`pages`) and a flow (dynamic client registration with PKCE). ChatGPT and Claude fetch the tools from the gateway every time they connect. A change to a tool ships with a gateway deploy and needs nothing here. A change to the listing (name, descriptions, prompts, logo, URLs, scope) ships from this repository.

## Layout

| Path | What it is |
|---|---|
| `chatgpt/` | The ChatGPT package: `build.py` (stdlib only) writes `plugin.json`, `mcp.json` and the logo into a ZIP from `listing.json` and the templates. [chatgpt/README.md](chatgpt/README.md) covers the fields, limits and owner-only blockers. |
| `claude/` | The Claude connector: no package, just the portal field map (`submission.md`) and the reviewer cases. |
| `assets/rapadura-icon-1024.png` | The icon both listings use. |
| `contract/` | The live contract check against the gateway. |
| `release-evidence/` | Release gates and evidence records, moved from rapadura's `testing/directory-release/`. |

## What CI checks

`ci.yml` runs on every push to `main`, on every pull request, daily at 09:17 UTC, and on demand.

- **test**: the builder's tests and the contract check's tests.
- **contract**: `python3 contract/check_contract.py` against production. It reads the gateway from `chatgpt/listing.json` and the scope from `chatgpt/mcp.template.json`, then checks:
  - the protected-resource metadata of `/mcp/pages`;
  - the authorization-server metadata: issuer, endpoints on the gateway, dynamic registration, S256, `iss`, the scope;
  - that an anonymous call gets a 401 pointing at that metadata.

  It uses public discovery only: no token, so no reviewer credential lives in CI. It does not see tool names. rapadura's `TestPagesToolContract` pins those on the gateway side.

The daily run is there because the gateway changes in another repository. When it fails, either the gateway broke the contract or the listing has to change with it.

## Releasing

1. Fill every `REPLACE …` placeholder in `chatgpt/listing.json` with a verified public fact. The builder refuses placeholders, so a release fails until then.
2. Bump `version` in `chatgpt/plugin.template.json`.
3. Tag the commit with that version: `git tag v0.1.0 && git push origin v0.1.0`.

`release.yml` then checks the tag against the version, runs the tests and the contract check, builds `rapadura-chatgpt-vX.Y.Z.zip`, and attaches it with the icon and `claude/submission.md` to a GitHub Release.

The last step is manual. Upload the ZIP in the OpenAI Plugins portal and enter the Claude field map in Anthropic's portal. Both directories review every submission, and neither offers a publishing API this repository could call. Reviewer credentials go into the portals only, never into this repository.

## History

This repository starts from an import of rtio/rapadura's `integrations/` and `testing/directory-release/` as they were at commit `c19e437`. The earlier history stays in rapadura, which is private, and so does one evidence record that held internal addresses and a member's identity. Links into rapadura (the PRD, the plans, the analysis) and `rtio/rapadura#N` issue references resolve only for people with access to it.
