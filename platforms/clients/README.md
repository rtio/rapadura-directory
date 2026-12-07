# Universal MCP Clients & Community Registries

Every remote config under [`configs/`](configs/) is generated deterministically from [`../../catalog/services.json`](../../catalog/services.json). Both Rapadura endpoints speak **Streamable HTTP** with **OAuth 2.1 + PKCE (`S256`) + Dynamic Client Registration** (`/.well-known/oauth-authorization-server`) and also accept dedicated `rapadura agent create` Bearer tokens (`RAPADURA_TOKEN`).

## Self-serve client configs

| Client | Ready config file | Install / setup |
|---|---|---|
| **Windsurf** | [`configs/windsurf-mcp_config.json`](configs/windsurf-mcp_config.json) | Merge into `~/.codeium/windsurf/mcp_config.json` (or run `rapadura mcp` via stdio) |
| **OpenCode** | [`configs/opencode.json`](configs/opencode.json) | Merge into `opencode.json`, then run `opencode mcp auth rapadura` (requires `"type": "remote"`) |
| **Cline & Roo Code** | [`configs/cline-mcp-settings.json`](configs/cline-mcp-settings.json) | Import in Cline/Roo MCP Settings (`streamableHttp`); optional PR to [cline/mcp-marketplace](https://github.com/cline/mcp-marketplace) |
| **Zed** | [`configs/zed-settings.json`](configs/zed-settings.json) | Merge `context_servers` into Zed `settings.json`, or use UI **Settings → AI → MCP Servers → Add Remote Server** |
| **JetBrains AI & Junie** | [`configs/jetbrains-mcp.json`](configs/jetbrains-mcp.json) | Copy to `.junie/mcp/mcp.json` or `~/.jetbrains/mcp/mcp.json` (uses `url` key without `"type": "remote"`) |
| **Amazon Kiro** | [`configs/kiro-mcp.json`](configs/kiro-mcp.json) | Copy into `.kiro/settings/mcp.json` |
| **Goose (Block)** | [`configs/goose-extension.yaml`](configs/goose-extension.yaml) | Run `goose configure` → Remote Extension (`Streamable HTTP`) pointing at `https://agents.rapadura.net/mcp` |
| **Raycast AI** | — | Raycast **Manage MCP Servers** → **Install MCP Server** → Transport `HTTP` → URL `https://agents.rapadura.net/mcp` → OAuth **Dynamic** |
| **Perplexity** | — | Sidebar **Plugins → Add custom → Connector → Add MCP connector** → URL `https://agents.rapadura.net/mcp/pages` → OAuth |
| **OpenClaw** | [`configs/openclaw-mcp.json`](configs/openclaw-mcp.json) | Add `mcp.servers` (`transport: streamable-http`) to OpenClaw config |
| **xAI Developer API** | [`configs/xai-api-remote-mcp.json`](configs/xai-api-remote-mcp.json) | Pass as `tools` payload in xAI SDK / Responses API calls |

## Optional community directories (awaiting owner approval — not submitted)

- **ClawHub (OpenClaw skills):** Publish `skills/rapadura-sites` and `skills/rapadura-pages` after `clawhub login`:
  ```bash
  clawhub skill publish skills/rapadura-sites
  clawhub skill publish skills/rapadura-pages
  ```
- **Smithery:** Register remote Streamable HTTP server endpoints:
  ```bash
  smithery mcp publish https://agents.rapadura.net/mcp -n net.rapadura/mcp
  smithery mcp publish https://agents.rapadura.net/mcp/pages -n net.rapadura/pages
  ```
- **Glama.ai:** Add public remote server references pointing to `https://agents.rapadura.net/mcp` and `https://agents.rapadura.net/mcp/pages` via the Glama dashboard.
- **Agent Skills CLI (`agentskills.io`):** Already installable directly from this repo:
  ```bash
  npx skills add rtio/rapadura-directory
  ```
