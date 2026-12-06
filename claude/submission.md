# Claude Connectors Directory submission — draft

Status: draft only. No submission, acceptance, Community listing, or Verified status is claimed. This is the remote MCP connector route, not an MCP App or plugin.

Official references checked 2026-11-05: [Submit a connector](https://claude.com/docs/connectors/building/submission), [Authentication for connectors](https://claude.com/docs/connectors/building/authentication), [Connector pre-submission checklist](https://claude.com/docs/connectors/building/review-criteria), and [Software Directory Policy](https://support.claude.com/en/articles/13145358-anthropic-software-directory-policy).

## Portal map

| Portal step / field | Draft value or action | Evidence / owner / blocker |
|---|---|---|
| Submit new → type | MCP connector (remote server) | Official portal docs. No MCP App UI or local MCP bundle. |
| 1. Connection → URL | `https://<production-host>/mcp/pages` | Packet 4 fixes `/mcp/pages`; production hostname and reachability are **Required before submission** (engineering/release owner). Submit exactly the endpoint users enter. |
| Connection mode | One shared server URL; do not select “Users connect to different URLs.” | Directory rules say multiple-URL/URL-pattern listings can publish only after Verified. One shared URL avoids making that unsupported status a prerequisite. Verify the live endpoint before submitting. |
| 2. Tools | Confirm the connected server exposes only `list_pages`, `get_page`, `publishing_options`, `reserve_page`, `publish_page`, `get_publish_status`, `list_publish_operations`. Confirm readable titles and applicable read-only/destructive hints. | Packet 4 / MCP inspection; live Claude inspection **Required before submission** (engineering). DCR/portal sync may show tool grouping. |
| 3. Listing → name | `Rapadura` | Fixed by PRD, subject to portal validation. Limit: 100 characters. |
| One-liner | `Publish and manage your Rapadura static pages from Claude.` | Draft; 200-character maximum. Product owner approves wording. |
| Description | `Connect your approved Rapadura account to publish and manage your static pages. Create a page reservation, publish a complete set of text files, and find or check pages you own. Reserving a page hostname consumes a site quota slot even before any version is published, so used site slots can exceed the count of published pages shown by list_pages. Publishing is public: anyone with the page URL may be able to view it. Rapadura periodically checks GitHub organization membership and revokes access after removal is confirmed; upstream membership propagation can take additional time. A failed or pending operation does not mean the new version is live.` | Draft, 2,000-character maximum. Verify this wording against deployed behavior and approved public policy before submission. |
| Categories | Choose one to five applicable categories in portal. | **Required before submission** (product owner); category choices are selected in portal, not assumed here. |
| Listing page slug | Choose an available permanent slug in portal. | **Required before submission** (product owner); portal notes slug is permanent after publication. |
| Documentation URL | **Required before submission**: approved public URL for `docs/en/claude.md` (or the approved public docs page) | Documentation owner; confirm publicly reachable HTTPS URL and content before submission. |
| Privacy policy URL | `https://rapadura.net/privacy` (`landing/site/privacy.html`; pt-BR at `https://rapadura.net/privacidade`) | Repo policy published; live HTTPS reachability check and privacy/legal owner sign-off for portal data-handling/compliance answers **Required before submission**. |
| Support contact | `r@rapadura.net` (`landing/site/privacy.html`, `landing/site/terms.html`, `docs/en/claude.md`) | Support owner confirms monitored mailbox routing before submission. |
| Icon | `assets/rapadura-icon-1024.png`: the rapadura block mark from `landing/site/_landing/favicon.svg`, 1024×1024 opaque RGB PNG | Approved by the owner on 2026-11-06 (design-system mark). Submission docs don't specify plain-connector dimensions; follow the portal's live upload validation. Re-render it when the favicon changes. |
| 4. Use cases | Publish and find a member's own static pages from Claude; users need a Rapadura account admitted to the GitHub organization. Both read and write tools are present. Publishing makes the resulting page publicly reachable. | Product owner validates copy; engineering confirms live behavior. Do not imply private page hosting. |
| 5. Company | Repo service name: `Rapadura Network` (terms at `https://rapadura.net/terms`, public contact `r@rapadura.net`). Verified legal/company publisher name, company website, and primary review contact for Anthropic's portal: **Required before submission**. | Product/company owner; supply verified legal/public facts and a primary review contact. |
| 6. Authentication requirement | Sign-in required for connector use. | The service acts on an individual Rapadura account; do not choose no-auth or static shared credentials. |
| Authentication method | OAuth 2.0 with DCR (`oauth_dcr`) if the portal offers it for the connected server. Scope/resource are the restricted `pages` profile at `/mcp/pages`. | Claude docs list `oauth_dcr` as supported by default. Packet 4 defines resource metadata at `/.well-known/oauth-protected-resource/mcp/pages`, scope `pages`, and exact resource binding. Verify end-to-end in Claude. Do not enter a client ID/secret for Anthropic-held OAuth unless the verified portal configuration requires that distinct mode and the owner approves it. |
| 7. Data handling | Select accurate answers for API ownership, health data, and sponsored content only after the accountable owner verifies actual data flows. | **Required before submission** (privacy/legal and engineering owners). See [public-policy checklist](#public-policy-checklist); no answer is preselected here. |
| 8. Test & launch | Dedicated reviewer account with synthetic pages; provide setup steps, account access, and exact test hostnames only in Claude's secure reviewer portal. Confirm every tool was tested in Claude and MCP inspection. | **Required before submission** (review-access owner and engineering). Never commit credentials, recovery codes, private account data, or access-bearing URLs to repository files or recordings. Do not weaken normal membership/authentication to create reviewer access. |
| 9. Compliance | Review all seven portal acknowledgments: directory guidelines, first-party API use, financial transactions, AI media generation, prompt injection, conversation data collection, and public documentation. | **Required before submission** (product/legal owner). Acknowledgments are substantive assertions; do not check them on the owner's behalf or without evidence. |
| 10. Review and submit | Review portal warnings and the complete submission; submit only after all blockers are resolved. | Owner performs submission. Save dated evidence of actual portal state; do not record credentials. |

## Tool design checks

Names are below Claude's 64-character tool-name ceiling. Keep reads and writes separate. Verify each tool has an accurate `title`; reads declare `readOnlyHint: true`; mutations declare `destructiveHint: true`. `publish_page` is also open-world because it creates public content. Do not put behavioral instructions or prompt-injection text in tool descriptions. Read-only/writing classification and current tool inventory must match MCP inspection, not this draft alone.

## Public-policy checklist

Complete this with verified facts and publish the approved privacy policy at the URL above:

- Data categories: identify precisely what Rapadura receives, stores, logs, or returns during authorization, page listing, publishing, operation recovery, and support. Distinguish page content from account/profile data and credentials.
- Purposes: describe authorization, membership enforcement, creating/updating the member's static pages, recovering operation status, security, and support only where confirmed.
- Recipients: identify Rapadura service operators and any infrastructure, identity, or hosting providers that actually receive data. Confirm whether Claude/Anthropic, GitHub, and other providers receive any data beyond their documented protocol roles; do not infer or promise.
- Retention: verify content/version retention, operation records (the contract says final operation records are retained for seven days), security logs, backups, and deletion behavior with system owners. Do not generalize seven-day operation history to all data.
- Controls: document how the user disconnects/revokes access; how membership removal affects directory access; what remains publicly reachable after disconnect; and how to request account/content deletion, if supported. Verify each claim.
- Review data: use synthetic pages and a dedicated account. Put credentials only into the secure Claude reviewer portal, with a named owner and expiry/cleanup plan; never place them here.
- Approval: privacy/legal owner approves the complete policy, public URL, data-handling selections, and all compliance acknowledgments before submission.

## Release evidence (not yet supplied)

Repo-committed shared listing facts (`https://rapadura.net/privacy`, `https://rapadura.net/terms`, `r@rapadura.net`, `Rapadura Network`, and `assets/rapadura-icon-1024.png`) are recorded above; production endpoint reachability, verified company/docs/website facts, live Claude OAuth and refresh/revoke/reconnect evidence (rtio/rapadura#124), reviewer account and synthetic hostnames, MCP Inspector output for all seven tools, completed policy review and portal acknowledgments, portal submission receipt, and actual directory status remain **Required before submission** or release. This file is a preparation artifact, not evidence of any of those events.
