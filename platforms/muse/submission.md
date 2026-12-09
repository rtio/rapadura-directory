# Meta Muse & Muse Code Submission

Status:
- **Muse Code (Developer CLI/Agent):** Prepared / ready to use immediately (`muse-code-settings.json` + `.agents/skills/`).
- **Consumer Muse (Muse Connector Platform):** **Submitted / In review with Meta** (`Rapadura Pages`, submitted `2026-12-07` at `https://platform.muse.ai/submissions`).

## 1. Consumer Muse (`platform.muse.ai`) Portal Map

Consumer Muse connectors are configured and reviewed through Meta's cloud **Muse Connector Platform** (there is no local `.muse-plugin` archive upload on consumer Muse).

| Portal field | Ready value |
|---|---|
| Connector name | `Rapadura Pages` |
| Implementation type | Hosted Remote MCP Server (Streamable HTTP over HTTPS) |
| MCP endpoint URL | `https://agents.rapadura.net/mcp/pages` |
| OAuth / account linking | OAuth 2.1 + PKCE `S256` + Dynamic Client Registration (`/.well-known/oauth-authorization-server`, scope `pages`) |
| Icon (`512×512` PNG) | [`icon-512.png`](icon-512.png) (also `https://rapadura.net/_landing/favicon.svg`) |
| Privacy Policy URL | `https://rapadura.net/privacy` |
| Terms of Service URL | `https://rapadura.net/terms` |
| Support / Documentation | `https://agents.rapadura.net/docs/en/assistant-pages.html` · `r@rapadura.net` |
| Category | `Developer Tools` |

### Tool sensitivity classification (for Meta review)

| Tool | Classification | Rationale |
|---|---|---|
| `list_pages`, `get_page`, `publishing_options`, `get_publish_status`, `list_publish_operations` | **Read-only** | Reads caller's own published pages, slots, and operations (`readOnlyHint: true`) |
| `reserve_page` | **Write (non-sensitive)** | Consumes a site quota slot (`expected_version: 0`); reversible via account management |
| `publish_page` | **Write (public side effect)** | Replaces all files on a public static page (`openWorldHint: true`); explicit confirmation recommended |

*(Note: Provide a dedicated non-MFA reviewer test account inside `platform.muse.ai` only; never commit credentials here.)*

## 2. Meta Muse Code

Copy [`muse-code-settings.json`](muse-code-settings.json) into `~/.config/muse/settings.json` and authenticate:

```bash
muse mcp login rapadura
```

Install both shared skills from `.agents/skills/`:

```bash
npx skills add rtio/rapadura-directory
```
