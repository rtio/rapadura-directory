# Google Gemini (Gemini CLI, Gemini Web & Enterprise) Submission

Status:
- **Gemini CLI extension:** **Live & indexed** at https://geminicli.com/extensions/?q=rapadura (`gemini-cli-extension` topic set on `rtio/rapadura-directory`; deterministic release archive `rapadura-gemini-v0.1.5.tar.gz`).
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
# From GitHub (root gemini-extension.json — /mcp and /mcp/pages):
gemini extensions install https://github.com/rtio/rapadura-directory --ref v0.1.5
# Or install the standalone /mcp bundle from a local checkout:
gemini extensions install ./platforms/gemini/rapadura
# Or from the extracted release archive (extracts to ./rapadura/):
tar -xzf rapadura-gemini-v0.1.5.tar.gz
gemini extensions install ./rapadura
```

Inside Gemini CLI, run `/mcp auth rapadura` to sign in via OAuth 2.1 + PKCE (`S256`).

### Gemini CLI Gallery publishing (`geminicli.com/extensions`)

`geminicli.com/extensions` auto-indexes public GitHub repositories that expose [`gemini-extension.json`](../../gemini-extension.json) at repository root **and** carry the GitHub topic `gemini-cli-extension`.

- Root [`gemini-extension.json`](../../gemini-extension.json) configures both `rapadura` (`/mcp`, scope `mcp`) and `rapadura-pages` (`/mcp/pages`, scope `pages`) to match both root skills under `skills/`.
- [`platforms/gemini/rapadura/`](rapadura/gemini-extension.json) (packaged in `rapadura-gemini-vX.Y.Z.tar.gz`) remains the standalone `/mcp` Sites bundle with `rapadura-sites` alone.

**Topic verified on GitHub:** `gemini-cli-extension` is set on `rtio/rapadura-directory` and indexed at `https://geminicli.com/extensions/?q=rapadura`:

```bash
gh repo edit rtio/rapadura-directory --add-topic gemini-cli-extension
gh repo view rtio/rapadura-directory --json repositoryTopics
```

## 2. Gemini Web & Workspace / Enterprise

- **Personal accounts (18+, supported regions):** Go to **Settings → Connected Apps → Add a custom app**, enter `https://agents.rapadura.net/mcp/pages`, and complete OAuth sign-in.
- **Gemini Enterprise / Workspace:** Register `https://agents.rapadura.net/mcp/pages` and OAuth settings in Google Cloud Console under Connected Apps / Gemini Enterprise.
- **Public Gemini consumer directory:** Closed to unvetted self-serve submissions; requires Google partner review.
