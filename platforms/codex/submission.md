# OpenAI Codex Submission & Distribution

Status:
- **Local / Git marketplace (`rapadura@rapadura`):** Ready immediately once merged to `main`.
- **Universal OpenAI Plugins directory (`/mcp/pages`):** Shared with ChatGPT; `0.1.3` draft uploaded (`plugin_asdk_app_6b16d1975cec8191b5dd81bcf07fb7b3`), awaiting domain verification and review details (see [`../../chatgpt/README.md`](../../chatgpt/README.md)).

## What is ready in this repository

- Codex marketplace catalog: [`.agents/plugins/marketplace.json`](../../.agents/plugins/marketplace.json)
- Native Codex plugin package: [`platforms/codex/rapadura/`](rapadura/README.md)
  - `.codex-plugin/plugin.json` (`schema_version: v1`, `extensions.com.openai`)
  - `.mcp.json` pointing to `https://agents.rapadura.net/mcp` (20 member tools, `mcp` scope)
  - `skills/rapadura-sites/` and `skills/rapadura-pages/`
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
