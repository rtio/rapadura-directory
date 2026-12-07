# GitHub Copilot CLI & VS Code Submission

Status: **Prepared / ready for publication** (awaiting owner approval — not submitted yet).

## What is ready in this repository

- GitHub Copilot plugin collection index: [`.github/plugin/marketplace.json`](../../.github/plugin/marketplace.json)
- Portable Agent Plugins 1.0 bundle: [`platforms/copilot/rapadura/`](rapadura/README.md)
  - `plugin.json` (`https://agent-plugins.org/schemas/1.0.0/plugin.schema.json`, strict `additionalProperties: false`)
  - `mcp.json` (`https://agent-plugins.org/schemas/1.0.0/mcp.schema.json`, `type: "streamable-http"`, zero non-standard extensions)
  - `skills/rapadura-sites/` and `skills/rapadura-pages/`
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
   - `github/copilot-plugins` is archived; public GitHub-hosted external plugins are submitted via the `external-plugin.yml` intake issue workflow in `https://github.com/github/awesome-copilot` referencing `rtio/rapadura-directory` (`path: "platforms/copilot/rapadura"`, immutable tag `ref: "vX.Y.Z"`, and full 40-char commit `sha`).
2. **VS Code `@type:mcp` Marketplace & GitHub MCP Registry:**
   - VS Code discovers public remote MCP servers through the **Official MCP Registry** (`registry.modelcontextprotocol.io`).
   - Follow [`../mcp-registry/submission.md`](../mcp-registry/submission.md) to publish `server.mcp.json` and `server.pages.json`.
