# OpenAI Codex Submission & Distribution

Status:
- **Local / Git marketplace (`rapadura@rapadura`):** Live on `main` (`codex plugin marketplace add rtio/rapadura-directory`).
- **Universal OpenAI Plugins directory (`/mcp/pages`):** Shared with ChatGPT; `v0.1.5` submitted on `2026-12-08` (`plugin_asdk_app_6b185cc46e0c8191840d8c939c2089cd`, **`0.1.5 · In review`**; see [`../../chatgpt/README.md`](../../chatgpt/README.md)).

## What is ready in this repository

- Codex marketplace catalog: [`.agents/plugins/marketplace.json`](../../.agents/plugins/marketplace.json)
- Native Codex plugin package: [`platforms/codex/rapadura/`](rapadura/README.md)
  - `.codex-plugin/plugin.json` (`schema_version: v1`, `extensions.com.openai`)
  - `.mcp.json` pointing to `https://agents.rapadura.net/mcp` (33 site and app tools, `mcp` scope)
  - `skills/rapadura-sites/`, `skills/rapadura-deploy-site/`, `skills/rapadura-redirects-and-domains/`, and `skills/rapadura-debug-and-rollback/`
  - `assets/icon.png` (`512×512` PNG)
- Consumer/universal ChatGPT & Codex ZIP builder (`/mcp/pages` + interactive UI cards): [`../../chatgpt/`](../../chatgpt/README.md)

## Verify with Codex CLI

```bash
TMP_CODEX_HOME="$(mktemp -d)"
CODEX_HOME="$TMP_CODEX_HOME" codex plugin marketplace add .
CODEX_HOME="$TMP_CODEX_HOME" codex plugin list
rm -rf "$TMP_CODEX_HOME"
```

End-user installation:

```bash
codex plugin marketplace add rtio/rapadura-directory
codex plugin add rapadura@rapadura
```

For workspace/team admins, import `https://github.com/rtio/rapadura-directory` under **Plugins > Import marketplace** in the ChatGPT/Codex Admin Console.
