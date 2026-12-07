# Cursor Marketplace Submission

Status: **Prepared / ready for publication** (awaiting owner approval — not submitted yet).

## What is ready in this repository

- Root marketplace index: [`.cursor-plugin/marketplace.json`](../../.cursor-plugin/marketplace.json)
- Plugin manifest & bundle: [`platforms/cursor/rapadura/`](rapadura/README.md)
  - `.cursor-plugin/plugin.json` (validates against Cursor `schemas/plugin.schema.json` with `additionalProperties: false`)
  - `mcp.json` pointing to `https://agents.rapadura.net/mcp` (Streamable HTTP, OAuth 2.1 + PKCE `S256` + DCR)
  - `rules/rapadura.mdc` (static-only & mutation confirmation guardrails)
  - `skills/rapadura-sites/` and `skills/rapadura-pages/`
  - `assets/icon.png` (`512×512` PNG)
- One-click MCP install links (`cursor://` & `https://cursor.com/install-mcp`): [deeplinks.md](deeplinks.md)
- Release archive built by `tools/build_packages.py`: `rapadura-cursor-vX.Y.Z.zip`

## Test locally in Cursor before submitting

```bash
mkdir -p ~/.cursor/plugins/local
cp -R platforms/cursor/rapadura ~/.cursor/plugins/local/rapadura
```

Verify Cursor loads the `rapadura` MCP server, prompts OAuth consent against `https://agents.rapadura.net/mcp`, discovers the 20 member tools, and surfaces both skills and `rules/rapadura.mdc`.

## Submitting to the Cursor Marketplace (manual with owner approval)

1. Confirm `rtio/rapadura-directory` is public on GitHub and `main` contains all passing CI checks.
2. Sign in to the Rapadura-owned Cursor account and open `https://www.cursor.com/marketplace/publish`.
3. Provide the repository URL `https://github.com/rtio/rapadura-directory` (plugin path `platforms/cursor/rapadura`, manifest `platforms/cursor/rapadura/.cursor-plugin/plugin.json`).
4. Complete the data-handling and security review questionnaire matching `https://rapadura.net/privacy`, `https://rapadura.net/terms`, and support contact `r@rapadura.net`.
5. Record dated submission/review evidence here once submitted.

## References

- Cursor Marketplace portal: https://www.cursor.com/marketplace/publish
- Official plugin schemas (`cursor/plugins`): https://github.com/cursor/plugins
