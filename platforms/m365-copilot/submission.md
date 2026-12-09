# Microsoft 365 Copilot Submission & Prerequisites

Status: **Prepared template / blocked on Partner Center & Teams OAuth vault registration** (do not submit without owner approval).

## What is ready in this directory

- [`manifest.json`](manifest.json) — Microsoft Teams / M365 app manifest (`v1.19`) referencing `declarativeAgent.json` and `validDomains: ["agents.rapadura.net", "rapadura.net"]`
- [`declarativeAgent.json`](declarativeAgent.json) — Declarative agent schema (`v1.9`) instructing M365 Copilot on Rapadura Pages safety & operation checks
- [`ai-plugin.json`](ai-plugin.json) — API/MCP plugin schema (`v2.4`) declaring `"type": "RemoteMCPServer"` against `https://agents.rapadura.net/mcp/pages` with `"type": "OAuthPluginVault"`
- [`color.png`](color.png) — Exact `192×192` RGB PNG icon
- [`outline.png`](outline.png) — Exact `32×32` white silhouette RGBA PNG icon
- Release archive (`tools/build_packages.py`): `rapadura-m365-copilot-vX.Y.Z.zip`

## Blockers before sideloading or Partner Center publishing

1. **OAuth client registration in Teams Developer Portal:** Register an `OAuthPluginVault` configuration wrapping Rapadura's OAuth 2.1 endpoints (`/.well-known/oauth-authorization-server`) and substitute `${{OAUTH_CLIENT_REGISTRATION_ID}}` during Agents Toolkit provisioning.
2. **Teams App ID:** Generate/bind `${{TEAMS_APP_ID}}` via Microsoft 365 Agents Toolkit in VS Code or Teams Developer Portal.
3. **Tenant test & Partner Center review:** Validate in a sandbox Microsoft 365 tenant before submitting through [Microsoft Partner Center](https://partner.microsoft.com) for the Copilot Store (requires a company/commercial Microsoft Partner Center account, commercial developer verification, and dedicated reviewer credentials entered only in Partner Center).
