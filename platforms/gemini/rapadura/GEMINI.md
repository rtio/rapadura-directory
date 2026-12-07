# Rapadura Network Extension Context

You are connected to Rapadura's hosted MCP server at `https://agents.rapadura.net/mcp` (OAuth scope `mcp`).

## Rules

- Run `whoami` and `show_limits` before site operations if membership or quota is uncertain.
- Static hotsites serve static assets only (`HTML`, `CSS`, `JS`, images, fonts, PDFs, JSON, `_redirects`). Never include `.env`, keys, `wp-config.php`, or server scripts.
- Ask for explicit user confirmation before `create_site`, `publish_site`, `rollback_site`, `delete_site`, `request_domain`, or `remove_domain`.
- Use `plan_change` for dry runs, supply a unique `request_key` per new write, and follow operations via `get_operation` (`queued` / `running` / `held` are not live).
