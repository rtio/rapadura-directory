# Rapadura on OpenAI Dots

**OpenAI Dots** runs as a persistent, always-on background agent on top of OpenAI's ChatGPT & Codex ecosystem. It **has no separate developer marketplace**—once Rapadura's `/mcp/pages` plugin is published in the universal [OpenAI Plugins directory](../../chatgpt/README.md), signed-in accounts automatically expose Rapadura tools to Dots, optionally paired with `.agents/skills/rapadura-pages/SKILL.md`.

## Status & dependencies

- **Upstream dependency:** Shares the universal OpenAI Plugins submission (`chatgpt/`, draft `plugin_asdk_app_6b16d1975cec8191b5dd81bcf07fb7b3`), currently waiting on live `/.well-known/openai-apps-challenge` domain verification, **Connect** scan, reviewer credentials, and demo video.
- **No separate submission required** for Dots once ChatGPT/OpenAI Plugins is approved.

## Autonomy safety guidelines for Dots users

Because Dots executes background loops asynchronously across sessions:

- Configure **explicit human confirmation** (keep **Always allow** turned off) on write tools (`reserve_page`, `publish_page`) in ChatGPT/Dots permissions so background runs cannot overwrite live public pages unreviewed.
- Rely on Rapadura's mandatory server-side protections (`expected_version` concurrency checks, `request_key` idempotency, 20-version rollback retention, and PHPcomRapadura GitHub membership enforcement).
- Use dedicated agent tokens (`rapadura agent create --actions site.read,site.publish ...`) with narrow app grants when driving `/mcp` via sandboxed CLI/Codex cloud tasks instead of broad personal tokens.
