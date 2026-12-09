# Unsupported and Gated AI Agent Platforms

This document records platforms evaluated during our multi-platform audit that **cannot be natively integrated or publicly submitted today**, explains the concrete architectural or portal limitation verified for each, and defines what would unblock future support.

## Unsupported platforms

### Instinct (Spear Street Technology)

- **Status:** Unsupported natively as of December 2026.
- **Why native integration is blocked:**
  - Instinct operates as an invite-only, consumer-first personal assistant accessed over iMessage, WhatsApp, and phone calls rather than an open IDE or plugin host.
  - As of late 2026, Instinct exposes **no public developer API, no plugin/extension SDK, no public connector marketplace, and no documented self-serve Custom MCP / BYOMCP endpoint** configuration.
- **Current workaround for Rapadura members:**
  - Because Instinct automates tasks through its own cloud browser, a member can instruct Instinct in chat to open `https://rapadura.net` (or sign into `https://agents.rapadura.net/docs/en/assistant-pages.html`) using the member's own authenticated session, or run an open-source self-hosted messaging/MCP stack such as [OpenClaw](../platforms/clients/README.md) with Rapadura's remote MCP server.
- **Re-evaluation criteria:** Revisit and add a `platforms/instinct/` adapter when Spear Street Technology launches a public third-party developer portal, OpenAPI connector registration, or Streamable HTTP Custom MCP configuration.

## Platforms with partial / gated distribution

| Platform | What works today | What is gated or missing |
|---|---|---|
| **Perplexity** | **Works self-serve today** via **Plugins → Add custom → Connector → Add MCP connector** pointing at `https://agents.rapadura.net/mcp/pages` with OAuth. | No open self-serve public Perplexity directory submission portal; catalog inclusion is partner-curated. |
| **Google Gemini (Consumer Web & Enterprise)** | Personal consumer accounts (18+, supported regions) can add `https://agents.rapadura.net/mcp/pages` self-serve via **Settings → Connected Apps → Add a custom app**; Enterprise admins can register it in Google Cloud Console. | Public consumer Gemini catalog inclusion requires partner vetting rather than self-serve repository PRs (note: **Gemini CLI** extensions *are* **live & indexed** at https://geminicli.com/extensions/?q=rapadura; see [`platforms/gemini/submission.md`](../platforms/gemini/submission.md)). |
| **Microsoft 365 Copilot** | Complete Declarative Agent `v1.9` + `RemoteMCPServer` `ai-plugin.json` `v2.4` package and exact `192×192` / `32×32` icons built in [`platforms/m365-copilot/`](../platforms/m365-copilot/submission.md). | Publishing to the Microsoft Copilot Store is gated on a company/commercial Microsoft Partner Center account verification, Entra / Teams Developer Portal `OAuthPluginVault` client registration (`${{OAUTH_CLIENT_REGISTRATION_ID}}`), and sandbox tenant testing. |
| **Claude Duet & OpenAI Dots** | Both autonomous agents execute Rapadura tools cleanly once the parent ecosystem connector/plugin is enabled on the user's account. | Neither exposes a standalone third-party store; availability waits on the parent [Claude Directory](../claude/submission.md) and [OpenAI Plugins](../chatgpt/README.md) reviews. |
