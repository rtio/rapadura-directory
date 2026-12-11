# Rapadura for OpenAI Codex

Connects Codex to `https://agents.rapadura.net/mcp` via OAuth 2.1 (`mcp` scope) alongside `rapadura-sites` and the static-site deploy, redirects/domains, and rollback workflow skills.

## Install via Codex marketplace

```bash
codex plugin marketplace add rtio/rapadura-directory
codex plugin add rapadura@rapadura
```

Consumer ChatGPT & Codex universal directory submissions (`/mcp/pages`) are packaged in [`../../../chatgpt/`](../../../chatgpt/README.md).
