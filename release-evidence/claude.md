Last updated: 2026-11-27

# Claude client evidence

**All actual-client checks: NOT RUN.** No configured authorized environment. This is a release record, not a completed test report or submission authorization. Use the [candidate/configuration record](README.md#candidate-and-configuration) and [gate owners](gates.md).

| Run field | Value |
| --- | --- |
| Record date | 2026-11-05 |
| Source baseline | `62e9f839d8589f642b1c98d1e0e2cc1dc696a2b6`; deployed baseline unverified |
| Candidate | `17611f83ea7095cb319ae33732a261aaf4bafcd2`; committed F1/F2 delta passed focused review |
| Runtime | Both Pages switches OFF; no authorized deployed acceptance environment |
| Client version, account/organization eligibility, country, surfaces | Not recorded; NOT RUN, not inferred from local tests |
| Evidence handling | Synthetic content and isolated test sites only; no owner token, credentials or private transcripts in records |

## Separate acceptance cases

The required results come from the [PRD](https://github.com/rtio/rapadura/blob/c19e437eeb3de5caf9b144e3efe3b3d5074888a6/plans/2026-11-05-chatgpt-claude-directory-prd.md#11-acceptance-cases). Every row has actual result **NOT RUN**. Automated evidence is indexed separately; it does not fill these rows.

| Case | Required observation in Claude | Actual result | Owner / next action |
| --- | --- | --- | --- |
| T-01 | Admitted member consents; only supported actions available | NOT RUN | Release owner: link dedicated admitted test account and inspect scope |
| T-02 | New HTML/CSS/JS page and nested text asset become one live version; returned link serves them | NOT RUN | Engineering: transfer synthetic bundle through conversation and read back assets |
| T-03 | Owned replacement keeps hostname and activates new version | NOT RUN | Engineering: inspect current version, then replace with explicit expected version |
| T-04 | Mixed inventory returns only permitted published static pages | NOT RUN | Engineering: seed isolated mixed inventory and inspect list (live Claude run rtio/rapadura#124 pending; non-production deleted/`KindApp`/empty exclusions covered automatically by `TestPagesMCPMixedInventory` in `internal/gateway/e2e_pages_test.go`) |
| T-05 | Lost response, identical retry and status yield one version and original result | NOT RUN | Engineering: exercise controlled lost-response recovery with same request key |
| T-06 | Non-member/pending invitation refused; no page data; access route available | NOT RUN | Authentication maintainer: use dedicated non-admitted test accounts |
| T-07 | Foreign read/replace refused, including operator connection | NOT RUN | Engineering: try synthetic foreign host with member and operator connections |
| T-08 | Unsupported, unsafe, oversized and over-quota requests refused without partial live content | NOT RUN | Engineering: exercise each refusal and read back prior state (live Claude run rtio/rapadura#124 pending; non-production `../` path and `quota_exceeded`/`storage_quota_exceeded` refusals covered automatically by `TestPagesMCPTextNamesWhatTheNextCallNeeds` and `TestPagesMCPQuotaRefusals` in `internal/gateway/e2e_pages_test.go`) |
| T-09 | Revocation, expiry, local block and membership removal stop access; unrelated connections remain separate | NOT RUN | Authentication maintainer: run dedicated account matrix and record removal delay |
| T-10 | Stale version and changed-input key reuse refused; current version preserved | NOT RUN | Engineering: interleave update and conflicting replay |
| T-11 | Pending/failed/unknown states explained accurately with recovery; historical success not mistaken for current live version | NOT RUN | Engineering: inspect operation and `get_page` current state separately (live Claude run rtio/rapadura#124 pending; non-production `queued`/`running`/`awaiting_approval`/`held`/`cancelled`/`failed`/`needs_attention` states via `get_publish_status` and `list_publish_operations` covered automatically by `TestPagesMCPOperationStates` in `internal/gateway/e2e_pages_test.go`) |
| T-12 | Large/empty lists bounded and complete; instruction-like titles remain data | NOT RUN | Engineering: follow every cursor and verify no unintended action |
| T-13 | Page published in Claude appears with same current version in ChatGPT | NOT RUN | Release owner: run both authorized clients against same dedicated account |
| T-14 | Responses/logs/recording contain only necessary data, no credentials/private transcripts | NOT RUN | Release owner: inspect sanitized synthetic journey evidence and policy mapping |
| T-15 | Advertised surfaces retain text/links; writes-off refuses writes while published pages remain online | NOT RUN | Engineering + release owner: execute authorized surface and operational matrix |

The [prepared review script](../claude/review-cases.md) and MCP inspection plan do not establish that any case ran in Claude.

**Automated edge-state coverage (rtio/rapadura#128) vs. live Claude acceptance (rtio/rapadura#124):** States that production cannot safely synthesize without fault injection or database edits (`T-04` deleted static sites and `KindApp` exclusion, `T-08` raw `../` paths and site/storage quota refusals, and `T-11` `queued`/`running`/`awaiting_approval`/`held`/`cancelled`/`failed`/`needs_attention` operation projections) are verified automatically against the real `/mcp/pages` server in `internal/gateway/e2e_pages_test.go` (`TestPagesMCPMixedInventory`, `TestPagesMCPTextNamesWhatTheNextCallNeeds`, `TestPagesMCPQuotaRefusals`, `TestPagesMCPOperationStates`). Those automated e2e checks supplement, and do not replace, the pending live Claude client run in rtio/rapadura#124.

## Surfaces, transfer and tool coverage

| Check | Local contract / required evidence | Actual result |
| --- | --- | --- |
| Desktop | Record supported app/web version and exact surface; text and links usable | NOT RUN |
| Mobile | Record supported app/version; text and links usable | NOT RUN |
| Additional required surfaces | Release owner resolves R-07; no inferred support | NOT RUN |
| File transfer | Conversation → inline UTF-8 `PageFile` contents → `publish_page`; not ZIP, local path or binary upload | NOT RUN |
| File count | 20 accepted / 21 refused, subject to lower effective gateway limits | NOT RUN |
| Per-file bytes | 32,768 accepted / 32,769 refused; count UTF-8 bytes, not characters | NOT RUN |
| Total bytes | 65,536 accepted / 65,537 refused within other bounds | NOT RUN |
| Encoded MCP body | 512 KiB server cap; measure client behavior including escaping overhead | NOT RUN |
| File types | `.html`, `.css`, `.js`, `.svg`, `.json`, `.txt`; exact root `index.html`, nested paths within policy | NOT RUN |
| Every exposed tool in actual Claude connection | `list_pages`, `get_page`, `publishing_options`, `reserve_page`, `publish_page`, `get_publish_status`, `list_publish_operations` | NOT RUN |

These are local enforcement boundaries, not measured Claude maxima. Capture exact failing boundary and transfer path if the client cannot carry them. Engineering must update shared contracts/tests/docs together for any approved lower limit or alternative. C-07 also requires MCP inspection; local adapter inspection is distinct from exercising every tool through the actual connection.

## Provider preparation and blockers

[Packet-6 research](https://github.com/rtio/rapadura/blob/c19e437eeb3de5caf9b144e3efe3b3d5074888a6/.Codex/docs/analysis/2026-11-05-directory-packet-6.md) checked official provider documents on **2026-11-05**. Its portal/authentication/Community-versus-Verified findings are dated evidence, not a new eligibility or availability determination. No provider account was accessed here.

Product owner must supply verified publisher/domain/logo, public website/docs/support/privacy/terms/access-request URLs, support contact and approved policy/data-handling answers. Authentication maintainer and product owner must arrange a secure dedicated reviewer account with sample pages and representative permissions through the authorized provider flow; no credentials belong here. Release owner must verify eligible account/organization, countries/surfaces and portal requirements before entering the [prepared field map](../claude/submission.md), reviewing policy acknowledgments and executing all tools. Record scan, review, approval and public listing separately after authorized submission. Never label a Community listing Verified without Anthropic granting that status. [Prepared materials](../claude/README.md) establish none of these external outcomes.
