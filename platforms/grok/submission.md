# Grok (Grok Build, Grok Bot & Grok Connectors) Submission

Status: **Submitted / PR open (`xai-org/plugin-marketplace#2516`)** — pinned to `v0.1.5` (`6c78bbafcd79425f7c933f8cfba0ef5dc07dd8b5`), awaiting xAI maintainer merge.

## Channels covered

1. **Grok Build & Grok Bot (`xai-org/plugin-marketplace`):**
   - Marketplace index: [`.grok-plugin/marketplace.json`](../../.grok-plugin/marketplace.json)
   - Native plugin: [`platforms/grok/rapadura/`](rapadura/README.md) (`.grok-plugin/plugin.json`, `.mcp.json`, `assets/logo.svg`, `skills/rapadura-sites/`, and the 3 static-site workflow skills)
   - Pre-built PR catalog snippet: [`platforms/grok/xai-marketplace-entry.json`](xai-marketplace-entry.json)
2. **Grok Consumer Connectors (`grok.com/connectors`, BYOMCP):**
   - Custom MCP URL: `https://agents.rapadura.net/mcp/pages` (OAuth 2.1 + DCR, `pages` scope)
3. **xAI Developer API (SDK / Responses API `mcp` tool):**
   - Ready payload template: [`platforms/clients/configs/xai-api-remote-mcp.json`](../clients/configs/xai-api-remote-mcp.json)

## Test locally before opening upstream PR

```bash
grok plugin marketplace list
grok plugin install ./platforms/grok/rapadura --trust
```

For CI or non-interactive Grok Build runs, pass an agent token from `rapadura agent create` (never a personal login token):

```bash
grok mcp add --transport http rapadura https://agents.rapadura.net/mcp \
  --header "Authorization: Bearer $RAPADURA_TOKEN"
```

## Submitting to `xai-org/plugin-marketplace` (with owner approval)

`xai-org/plugin-marketplace` enforces commit-SHA pinning via `scripts/validate-catalog.py`: every URL-sourced plugin must carry an exact **40-character lowercase commit SHA** matching the checked-out commit.

1. Merge the desired state to `rtio/rapadura-directory` `main` and record the exact 40-char commit SHA (`git rev-parse origin/main`).
2. Copy [`platforms/grok/xai-marketplace-entry.json`](xai-marketplace-entry.json) into `.grok-plugin/marketplace.json` in a fork of `xai-org/plugin-marketplace`, replacing `REPLACE_WITH_40_CHAR_MAIN_COMMIT_SHA` with that exact 40-char commit SHA.
3. Run xAI's `python3 scripts/validate-catalog.py` on the fork.
4. Open a PR to `https://github.com/xai-org/plugin-marketplace` once approved by the owner.

## References

- Open PR: https://github.com/xai-org/plugin-marketplace/pull/2516 (updated to `v0.1.5` commit `6c78bbafcd79425f7c933f8cfba0ef5dc07dd8b5`).
- xAI Plugin Marketplace: https://github.com/xai-org/plugin-marketplace
- Grok Connectors: https://grok.com/connectors
