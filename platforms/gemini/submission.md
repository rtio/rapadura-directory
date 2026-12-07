# Google Gemini (Gemini CLI, Gemini Web & Enterprise) Submission

Status:
- **Gemini CLI extension:** Prepared / ready for publication (`platforms/gemini/rapadura/`, deterministic release archive `rapadura-gemini-vX.Y.Z.tar.gz`).
- **Gemini Web (personal accounts):** Supported self-serve via custom remote MCP app.
- **Gemini Enterprise / Consumer Catalog:** Requires Cloud Console registration or Google partner vetting.

## 1. Gemini CLI extension

### What is ready

- Extension manifest: [`platforms/gemini/rapadura/gemini-extension.json`](rapadura/gemini-extension.json) (`httpUrl: "https://agents.rapadura.net/mcp"`, `authProviderType: "oauth"`, `oauth.scopes: ["mcp"]`)
- Extension context file: [`platforms/gemini/rapadura/GEMINI.md`](rapadura/GEMINI.md)
- Bundled skill: `skills/rapadura-sites/`
- Deterministic archive (built by `tools/build_packages.py` and attached on releases): `rapadura-gemini-vX.Y.Z.tar.gz`

### Install locally or from release

```bash
gemini extensions install ./platforms/gemini/rapadura
# Or from a tagged GitHub Release tarball:
gemini extensions install https://github.com/rtio/rapadura-directory/releases/download/vX.Y.Z/rapadura-gemini-vX.Y.Z.tar.gz
```

Inside Gemini CLI, run `/mcp auth rapadura` to sign in via OAuth 2.1 + PKCE (`S256`).

### Optional Gemini CLI Gallery publishing (with owner approval)

`geminicli.com/extensions` auto-indexes public GitHub repositories tagged with topic `gemini-cli-extension` that contain `gemini-extension.json` at repository root (or release archive). Because `rtio/rapadura-directory` is a multi-platform monorepo with `.claude-plugin/` at root, **do not add the `gemini-cli-extension` topic** until the owner decides whether to expose a root `gemini-extension.json` or publish a dedicated thin mirror repo `rtio/rapadura-gemini-extension`.

## 2. Gemini Web & Workspace / Enterprise

- **Personal accounts (18+, supported regions):** Go to **Settings → Connected Apps → Add a custom app**, enter `https://agents.rapadura.net/mcp/pages`, and complete OAuth sign-in.
- **Gemini Enterprise / Workspace:** Register `https://agents.rapadura.net/mcp/pages` and OAuth settings in Google Cloud Console under Connected Apps / Gemini Enterprise.
- **Public Gemini consumer directory:** Closed to unvetted self-serve submissions; requires Google partner review.
