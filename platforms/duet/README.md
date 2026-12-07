# Rapadura on Claude Duet

**Claude Duet** operates proactively in a cloud virtual machine and **does not have its own separate connector marketplace**. It automatically inherits the MCP connectors, plugins, memory, and skills enabled on your `claude.ai` account ([claude/submission.md](../../claude/submission.md)).

## Status & dependencies

- **Public directory inheritance:** Both the Rapadura **MCP connector** (`/directory/manage/rapadura`) and **Plugin bundle** (`claude/plugin/`) are currently with Anthropic for review (`With Anthropic · 2`). Once approved, Duet users can enable Rapadura directly from the Claude Directory.
- **Self-serve today:** On paid/supported Claude plans, members can add `https://agents.rapadura.net/mcp/pages` (or `https://agents.rapadura.net/mcp` for full site management) under **Settings → Connectors → Add custom connector**.

## Autonomy safety guidelines for Duet users

Because Duet runs proactive background workflows even when your device is offline:

- Keep write confirmations enabled on `reserve_page`, `publish_page`, `create_site`, `publish_site`, `rollback_site`, and `delete_site` so Duet asks before changing live public pages.
- Read operation receipts (`get_publish_status` / `get_operation`) accurately and remember published static pages remain publicly reachable after disconnecting.
