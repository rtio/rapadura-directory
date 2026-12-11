# GitHub Copilot CLI & VS Code Submission

Status: **Prepared for resubmission (`v0.1.6`)** — prior issue `github/awesome-copilot#6887` (`v0.1.5`) passed automated intake and was rejected/closed on `2026-12-10` because `/mcp` lacked `pages`/`/mcp/pages` and added only thin docs. `v0.1.6` removes `rapadura-pages`/`rapadura-sites` from this `/mcp`-only bundle and ships three distinct Copilot workflow skills backed by zero-dependency Python 3 preflight/verification scripts. Official MCP Registry entries (`v0.1.5`) feeding VS Code `@type:mcp` remain **live (`active`)**.

## What is ready in this repository

- GitHub Copilot plugin collection index: [`.github/plugin/marketplace.json`](../../.github/plugin/marketplace.json)
- Portable Agent Plugins 1.0 bundle: [`platforms/copilot/rapadura/`](rapadura/README.md)
  - `plugin.json` (`https://agent-plugins.org/schemas/1.0.0/plugin.schema.json`, strict `additionalProperties: false`)
  - `mcp.json` (`https://agent-plugins.org/schemas/1.0.0/mcp.schema.json`, `type: "streamable-http"`, zero non-standard extensions)
  - `skills/rapadura-deploy-site/` (`scripts/preflight_static_site.py`) — generator detection, link/case/secret preflight audit, and inline vs CLI upload selection
  - `skills/rapadura-redirects-and-domains/` (`scripts/check_redirects_and_dns.py`) — `_redirects`/SPA syntax check, live `301`/`302` probing, and custom-domain DNS/TLS checks
  - `skills/rapadura-debug-and-rollback/` (`scripts/verify_live_site.py`) — live route/asset verification and immutable `--v<n>` diffing before safe rollbacks
- Workspace VS Code MCP config: [`vscode-mcp.json`](vscode-mcp.json) (copy to `.vscode/mcp.json`)
- Standalone Copilot CLI MCP config: [`copilot-cli-mcp-config.json`](copilot-cli-mcp-config.json) (copy to `~/.copilot/mcp-config.json`)
- One-click VS Code install links (`vscode:mcp/install` & `https://vscode.dev/redirect/mcp/install`): [`deeplinks.md`](deeplinks.md)
- Release archive (`tools/build_packages.py`): `rapadura-copilot-vX.Y.Z.zip`

## Install locally / direct GitHub marketplace

```bash
copilot plugin marketplace add rtio/rapadura-directory
copilot plugin install rapadura@rapadura
```

## Public marketplace submission (`github/awesome-copilot`)

1. **GitHub Awesome Copilot external plugin review (`github/awesome-copilot`):**
   - `github/copilot-plugins` is archived; public GitHub-hosted external plugins are submitted via the `external-plugin.yml` intake issue workflow in `https://github.com/github/awesome-copilot`.
   - Prior issue: https://github.com/github/awesome-copilot/issues/6887 (`v0.1.5`, rejected/closed `2026-12-10`). After tagging `v0.1.6` on `main`, open a fresh `external-plugin` issue pinning `path: "platforms/copilot/rapadura"`, tag `v0.1.6`, and the exact `v0.1.6` commit SHA.
2. **VS Code `@type:mcp` Marketplace & GitHub MCP Registry:**
   - VS Code discovers public remote MCP servers through the **Official MCP Registry** (`registry.modelcontextprotocol.io`).
   - Both `net.rapadura/mcp` and `net.rapadura/pages` `v0.1.5` are live at `https://registry.modelcontextprotocol.io/v0.1/servers?search=rapadura` (see [`../mcp-registry/submission.md`](../mcp-registry/submission.md)).
