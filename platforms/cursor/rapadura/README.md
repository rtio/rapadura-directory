# Rapadura for Cursor

Connects Cursor to `https://agents.rapadura.net/mcp` over Streamable HTTP with OAuth 2.1 + Dynamic Client Registration and bundles `rapadura-sites`, static-site deploy/redirects/rollback workflow skills, and safety rules.

## Local testing

```bash
mkdir -p ~/.cursor/plugins/local
cp -R platforms/cursor/rapadura ~/.cursor/plugins/local/rapadura
```

Alternatively, install the MCP server directly via [one-click links](../deeplinks.md).
