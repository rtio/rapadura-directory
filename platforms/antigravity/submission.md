# Google Antigravity Plugin Submission & Usage

Status: **Prepared / validated with `agy plugin validate --strict`** (ready for distribution upon owner approval).

## What is ready in this repository

- Native plugin directory: [`platforms/antigravity/rapadura/`](rapadura/README.md)
  - `plugin.json` (`displayName`, `suggestedPrompts`, `logo`, `skills: ["./skills"]`)
  - `mcp_config.json` (`url: "https://agents.rapadura.net/mcp"`, Streamable HTTP)
  - `rules/AGENTS.md` (consolidated safety & idempotency rules)
  - `skills/rapadura-sites/`, `skills/rapadura-deploy-site/`, `skills/rapadura-redirects-and-domains/`, and `skills/rapadura-debug-and-rollback/`
  - `assets/icon.svg`
- Deterministic release archive (`tools/build_packages.py`): `rapadura-antigravity-vX.Y.Z.zip`

## Validate and install locally

```bash
agy plugin validate --strict platforms/antigravity/rapadura
agy plugin install ./platforms/antigravity/rapadura
```

Alternatively, install both shared skills directly into a workspace `.agents/` directory via:

```bash
npx skills add rtio/rapadura-directory
```

Or copy `platforms/antigravity/rapadura/mcp_config.json` into `~/.gemini/config/mcp_config.json` for global availability.
