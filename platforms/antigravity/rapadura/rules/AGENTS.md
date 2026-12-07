# Rapadura Antigravity Rules

- Remote MCP endpoint: `https://agents.rapadura.net/mcp` (Streamable HTTP, OAuth 2.1).
- Confirm with the user before `create_site`, `publish_site`, `rollback_site`, `delete_site`, `request_domain`, or `remove_domain`. Published hotsites are public.
- Exclude `.env`, private keys, and server-side code from uploads.
- Verify operation completion via `get_operation` rather than assuming writes are immediately live.
