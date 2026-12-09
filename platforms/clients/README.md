# Universal MCP Clients & Community Registries

Every remote config under [`configs/`](configs/) is generated deterministically from [`../../catalog/services.json`](../../catalog/services.json). Both Rapadura endpoints speak **Streamable HTTP** with **OAuth 2.1 + PKCE (`S256`) + Dynamic Client Registration** (`/.well-known/oauth-authorization-server`) and also accept dedicated `rapadura agent create` Bearer tokens (`RAPADURA_TOKEN`).

## Self-serve client configs

| Client | Ready config file | Install / setup |
|---|---|---|
| **Windsurf** | [`configs/windsurf-mcp_config.json`](configs/windsurf-mcp_config.json) | Merge into `~/.codeium/windsurf/mcp_config.json` (or run `rapadura mcp` via stdio) |
| **OpenCode** | [`configs/opencode.json`](configs/opencode.json) | Merge into `opencode.json`, then run `opencode mcp auth rapadura` (requires `"type": "remote"`) |
| **Cline & Roo Code** | [`configs/cline-mcp-settings.json`](configs/cline-mcp-settings.json) | Import in Cline/Roo MCP Settings (`streamableHttp`); submitted via [`cline/mcp-marketplace#4605`](https://github.com/cline/mcp-marketplace/issues/4605) |
| **Zed** | [`configs/zed-settings.json`](configs/zed-settings.json) | Merge `context_servers` into Zed `settings.json`, or use UI **Settings → AI → MCP Servers → Add Remote Server** |
| **JetBrains AI & Junie** | [`configs/jetbrains-mcp.json`](configs/jetbrains-mcp.json) | Copy to `.junie/mcp/mcp.json` or `~/.jetbrains/mcp/mcp.json` (uses `url` key without `"type": "remote"`) |
| **Amazon Kiro** | [`configs/kiro-mcp.json`](configs/kiro-mcp.json) | Copy into `.kiro/settings/mcp.json` |
| **Goose (Block)** | [`configs/goose-extension.yaml`](configs/goose-extension.yaml) | Run `goose configure` → Remote Extension (`Streamable HTTP`) pointing at `https://agents.rapadura.net/mcp` |
| **Raycast AI** | — | Raycast **Manage MCP Servers** → **Install MCP Server** → Transport `HTTP` → URL `https://agents.rapadura.net/mcp` → OAuth **Dynamic** |
| **Perplexity** | — | Sidebar **Plugins → Add custom → Connector → Add MCP connector** → URL `https://agents.rapadura.net/mcp/pages` → OAuth |
| **OpenClaw** | [`configs/openclaw-mcp.json`](configs/openclaw-mcp.json) | Add `mcp.servers` (`transport: streamable-http`) to OpenClaw config |
| **xAI Developer API** | [`configs/xai-api-remote-mcp.json`](configs/xai-api-remote-mcp.json) | Pass as `tools` payload in xAI SDK / Responses API calls |

## Ecosystem directories & submission status

- **Cline MCP Marketplace (submitted):** Issue [`cline/mcp-marketplace#4605`](https://github.com/cline/mcp-marketplace/issues/4605) filed against [cline/mcp-marketplace](https://github.com/cline/mcp-marketplace).
- **Glama.ai (live):** Auto-indexed remote connector pages at `https://glama.ai/mcp/connectors/net.rapadura/mcp` and `https://glama.ai/mcp/connectors/net.rapadura/pages`.
- **Smithery (`smithery.ai/future`):** Self-serve MCP Proxy, accounts, API keys, and CLI (`smithery mcp publish`) shut down on `2026-10-31`; `smithery.ai` now operates as a curated non-proxied directory powered by Arcade.dev.
- **ClawHub (OpenClaw skills — live, `v0.1.5`):** Published under `@rtio` at [`clawhub.ai/rtio/skills/rapadura-sites`](https://clawhub.ai/rtio/skills/rapadura-sites) and [`clawhub.ai/rtio/skills/rapadura-pages`](https://clawhub.ai/rtio/skills/rapadura-pages):
  ```bash
  clawhub install rapadura-sites
  clawhub install rapadura-pages
  ```
- **Agent Skills CLI (`agentskills.io` — live):** Already installable directly from this repo:
  ```bash
  npx skills add rtio/rapadura-directory
  ```
