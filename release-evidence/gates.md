Last updated: 2026-11-27

# Requirements and release gates

**Release blocked; both feature switches OFF.** Local code completion does not complete release acceptance. Roles below assign next responsibility; they do not claim a named person accepted the work. Gate states are `not started`, `blocked`, `ready`, or `verified`. No external gate defaults to passed.

## External and operational gates

| Gate | Required fact | Responsible role | Current state | Evidence | Next action |
| --- | --- | --- | --- | --- | --- |
| R-01 | OpenAI accepts public distribution with manual membership admission | Product owner | blocked | Packet-5 research dated 2026-11-05; no clarification or review acceptance | Disclose admission model and obtain provider clarification or explicit review acceptance; return any refusal to owner, not a private-connector substitution |
| R-02 | Secure dedicated reviewer sign-in meets affected provider rules without weakening safeguards | Product owner + authentication maintainer | blocked | No reviewer environment configured; actual sign-in NOT RUN | Arrange representative test account/sample data via secure authorized flow; verify complete sign-in without extra reviewer setup; keep credentials out of repository |
| R-03 | Refreshed source and deployed baseline/candidate OAuth, MCP, admission and publish behavior verified | Engineering | blocked | Source baseline and reviewed delta in README; deployed baseline unverified; final SHA recorded in README; full actual-race gate passed | Final local gate and SHA recorded; obtain deployment authorization, follow repository release procedure and compare isolated test journeys against deployed baseline |
| R-04 | Exact transfer path, supported types and tested per-client limits | Engineering | blocked | Local contract 20 files / 32,768 bytes each / 65,536 total, 512 KiB encoded body; actual tests NOT RUN | Run separate client boundary matrices; record exact failures and coordinate any approved shared limit change |
| R-05 | Real Members-read GitHub App, private visibility, automatic removal and stale/outage refusal | Authentication maintainer + product owner | blocked | Packet 1b fake/loopback checks; 60 s poll, 15 s whole-poll deadline, evidence from poll start, maximum 120 s age; real installation unverified | Configure read-only App via secure owner setup; use dedicated org/accounts to observe private membership, removal, refresh/rejoin, propagation delay and outage/stale refusal while existing sites stay online |
| R-06 | Verified publisher/domain/logo, support/reviewer contacts and approved public URLs/policy | Product owner | blocked | Prepared templates/field map only; no verified public inputs or policy approvals | Supply verified website/docs/support/privacy/terms/access-request URLs and brand assets; approve retention/data-handling text and required portal acknowledgments |
| R-07 | Current eligible account/organization, supported surfaces and directory country availability | Release owner | blocked | Worker research dated 2026-11-05 only; actual surface/account checks NOT RUN | Revalidate provider rules through authorized process; record versions, account class, countries and every required desktop/mobile/additional surface |
| OpenAI package contract | Documented DCR auth extension and portable MCP schema reconciled | Engineering package owner + product owner | blocked | Packet-5 dated research: documented `extensions.com.openai.auth` rejected by portable MCP 1.0.0 server schema | Obtain authoritative compatible contract/provider clarification; validate resulting package without silently dropping OAuth metadata |
| Operational recovery | Writes disabled/restored and tokens revoked without disrupting published pages; help/status remain readable | Engineering | blocked | Default-off switches and local tests; actual operational exercise NOT RUN | In an authorized isolated deployed environment, record writes-off refusals, read/help/status availability, unchanged live pages, restoration and connection revocation |
| ChatGPT submission | Validated package, verified facts, secure reviewer details, five positive/three negative cases and accessible video | Release owner + product owner | blocked | Materials prepared; actual cases NOT RUN; R-01/R-02/R-04/R-06/R-07 and schema conflict open | Close applicable shared/provider gates; validate portal package and synthetic review evidence; submit only after owner authorization |
| Claude submission | Eligible account/org, checked field map, policy acknowledgments, reviewer instructions and all tools tested | Release owner + product owner | blocked | Materials prepared; actual tools/cases NOT RUN; shared gates open | Verify portal requirements and eligibility, approve acknowledgments, complete client/inspection evidence; submit only after owner authorization |
| Provider scans/review | Provider-specific scans and review dispositions recorded | Release owner | not started | Neither provider submitted; no scan/review outcome | After authorized submission, retain sanitized scan/review result and resolve feedback per provider |
| Approval | Explicit acceptance for each provider | Release owner | not started | Neither approval established | Record provider's exact approval/status independently; do not call it publication |
| Public listing | Public directory URL and eligible-member connection verified for each provider | Release owner | not started | Neither listing nor eligible-member connection verified | After publication, find listing by URL/exact name and connect dedicated eligible account; record Claude status accurately |
| First 30 days | Outcome baselines and three zero-target incident counts | Release owner + engineering | not started | No public listing start date | After each listing is public, review approved operational data for connections/publishes/lists and duplicate publications, false success, unauthorized access; no transcript collection |

The 120-second bound limits Rapadura's use of stale membership evidence; it does **not** bound GitHub's own propagation. Record observed end-to-end removal delay. Failure/rate limits must not extend freshness or be interpreted as a complete absent-member list. Rejoin must not revive old access/refresh families.

## Complete PRD ownership map

Local evidence refers to [packet audits](#evidence-index) and [review](review.md), not live acceptance. All actual T-cases are separately NOT RUN in [ChatGPT](chatgpt.md) and [Claude](claude.md).

| PRD requirement(s) | Local implementation / evidence owner | Remaining release evidence owner and next action |
| --- | --- | --- |
| A-01–A-02 | Packet 1 account/grant/admission checks; packet 1b freshness | Authentication maintainer: T-01/T-06/T-09 in both clients, no admission through connect |
| A-03–A-04 | Packets 1–2 owned static scope; packet 4 transport; F2 Core log refusal | Engineering: T-07 including operator/foreign resources, confirm seven-tool-only scope |
| A-05 | Packets 1/1b revocation/expiry/refresh families | Authentication maintainer: T-09 real protected-request refusal and unaffected connections |
| A-06 | Packet 1b automatic membership revocation | Authentication maintainer + product owner: R-05 real installation/private visibility/removal/outage timing |
| A-07 | Packets 1–4 bounded denied/expired errors | Authentication maintainer: T-06/T-09 refusal, no disclosure, verified access-request route |
| A-08 | Packets 5–6 member revocation/disconnection help | Release owner: verify help in each client and pages persist after disconnection |
| P-01–P-02 | Packet 3 UTF-8 bundle/checked publishing; packet 4 wire validation; F1 raw Unicode refusal | Engineering: T-02 actual supported text-file transfer/content read-back |
| P-03–P-05 | Packets 3–4 byte/count/path/type/schema refusals; `TestPagesMCPTextNamesWhatTheNextCallNeeds` (`../` traversal) in `internal/gateway/e2e_pages_test.go` | Engineering: R-04 and T-08 exact boundaries in live clients (rtio/rapadura#123, rtio/rapadura#124), no truncation/partial publication |
| P-06–P-07 | Packet 3 exact host/zone, ownership and expected-version checks | Engineering: T-02/T-03/T-07/T-10 target/current version evidence |
| P-08–P-09 | Packet 3 deterministic packing, replay and operation recovery | Engineering: T-05/T-10 identical retry, changed-input refusal, original status |
| P-10–P-11 | Packets 2–4 safe receipt/recovery projections; packets 5–6 accurate help; `TestPagesMCPOperationStates` in `internal/gateway/e2e_pages_test.go` | Engineering: T-11 pending/failed/unknown in live clients (rtio/rapadura#123, rtio/rapadura#124), prior live version and reservation state; inspect current page separately |
| P-12 | Packet 3 existing quotas/rates and bounded refusal; `TestPagesMCPQuotaRefusals` in `internal/gateway/e2e_pages_test.go` | Engineering: T-08 quotas and appropriate next action/retry delay in live clients (rtio/rapadura#123, rtio/rapadura#124) |
| L-01–L-02 | Packet 2 filter before limit by owner/static/live/grant; `TestPagesMCPMixedInventory` in `internal/gateway/e2e_pages_test.go` | Engineering: T-04/T-07/T-13 mixed inventories, same-account cross-client state in live clients (rtio/rapadura#123, rtio/rapadura#124) |
| L-03–L-04 | Packet 2 titles/state/server URL and bounded cursors; packet 4 wire | Engineering: T-12 complete cursor traversal and safe titles |
| L-05–L-06 | Packet 2 authorized operation read/list, seven-day recovery window; `TestPagesMCPOperationStates` in `internal/gateway/e2e_pages_test.go` | Engineering: T-05/T-11 recovery in fresh conversation; expired/unavailable is not automatic retry permission |
| D-01–D-03 | Packets 2–4 minimal projections and OAuth-only login | Release owner + engineering: T-14 minimal payload/log data; never request pasted credentials |
| D-04 | Packets 2–4 content/title-as-data boundaries | Engineering: T-12 instruction-like content cannot trigger unrelated actions |
| D-05 | Packets 3–6 sanitized errors, materials and help; narrow review scan | Release owner: T-14 synthetic recording/log audit; no private transcripts or credentials |
| D-06 | Packets 1–4 shared backend contract | Release owner: T-13 both directions with same account and current version |
| D-07 | Packets 4–6 matching text/structured results and help | Release owner: T-15/R-07 actual advertised surfaces with usable links |
| D-08 | Packets 1/3 scoped writes switch and read paths | Engineering: authorized T-15 disable/restore/revoke drill; pages online, help/status usable |
| D-09 | Packets 5–6 policy placeholders | Product owner: approve public data collection/storage/deletion/retention policy consistent with implementation; release owner verifies T-14 evidence |
| G-01 | Packets 1/4 endpoint; packet 5 package | Engineering + release owner: stable deployed HTTPS endpoint, schema conflict resolution, portal validation and authorized submission |
| G-02–G-03 | Packet 5 publisher/public-URL placeholders | Product owner: R-06 verified identity/domain/brand/public URLs; approved-account prerequisite before connection |
| G-04 | Packets 1/1b/4 OAuth checks | Authentication maintainer: actual ChatGPT consent/refresh/revoke/reconnect T-01/T-09 |
| G-05–G-06 | Packet 4 explicit read/destructive/open-world annotations | Engineering + release owner: actual inspection/portal acceptance, public writes open-world and replacements destructive |
| G-07 | Packet 5 reviewer instructions | Product owner + authentication maintainer: R-02 secure representative account, no MFA/email-code/extra-setup barrier for reviewer |
| G-08 | Packet 5 positive/negative scripts | Release owner: execute T-01–T-08 and produce accessible sanitized video |
| G-09 | Packets 4–5 text/link contract | Release owner: R-07 desktop/mobile and any additionally required surfaces |
| G-10 | Packet 5 manual-admission disclosure | Product owner: R-01 explicit provider clarification or acceptance |
| C-01–C-02 | Packets 1/4 endpoint; packet 6 portal instructions | Release owner: eligible account/org, current portal requirements and authorized submission |
| C-03 | Packet 6 listing/brand/public-URL placeholders | Product owner: R-06 facts, icon/docs/privacy/support and member prerequisite |
| C-04 | Packets 1/1b/4 OAuth checks | Authentication maintainer: actual Claude consent/refresh/revoke/reconnect T-01/T-09 |
| C-05 | Packet 4 tool titles/annotations; packet 6 field map | Engineering + release owner: actual connection inspection and provider validation of writes |
| C-06 | Packet 6 reviewer instructions | Product owner + authentication maintainer: R-02 secure account, sample pages, full connection instructions |
| C-07 | Packet 4 local MCP checks; packet 6 seven-tool script | Engineering + release owner: exercise all seven tools in Claude and MCP inspection |
| C-08 | Packet 6 accurate listing-status guidance | Release owner: independently verify public listing/connection; Verified only if granted |
| T-01–T-15 | Automated coverage across packets 1–4 plus rtio/rapadura#128 non-production edge states (`TestPagesMCPMixedInventory`, `TestPagesMCPTextNamesWhatTheNextCallNeeds`, `TestPagesMCPQuotaRefusals`, `TestPagesMCPOperationStates` in `internal/gateway/e2e_pages_test.go`); fixed client scripts 5–6 | Named owners in each separate client table: execute every live-client row (rtio/rapadura#123, rtio/rapadura#124); all `NOT RUN` |
| R-01–R-07 | No local substitute for operational/external facts | Roles and next actions in gate table; all blocked |

### Automated coverage for non-production states (rtio/rapadura#128)

Production cannot safely produce these states without fault injection or database edits. The automated `/mcp/pages` e2e suite in `internal/gateway/e2e_pages_test.go` verifies the gateway's exact wire/text contract for each item in rtio/rapadura#128; live ChatGPT (rtio/rapadura#123) and Claude (rtio/rapadura#124) manual acceptance runs remain `NOT RUN` and pending.

| Case | Non-production state (rtio/rapadura#128) | Automated `/mcp/pages` e2e test | Live client status (rtio/rapadura#123 / rtio/rapadura#124) |
| --- | --- | --- | --- |
| T-04 | Soft-deleted static site stays out of `list_pages` and reports `deleted` cleanly in `get_page` | `TestPagesMCPMixedInventory` | NOT RUN (pending) |
| T-04 | Owned `KindApp` container site stays out of `list_pages` and returns `not_found` in `get_page` / `publish_page` | `TestPagesMCPMixedInventory` | NOT RUN (pending) |
| T-08 | Raw `../` path traversal refused with actionable rule text and zero extra versions | `TestPagesMCPTextNamesWhatTheNextCallNeeds` | NOT RUN (pending) |
| T-08 | Site slot `quota_exceeded` (`reserve_page`) and `storage_quota_exceeded` (`publish_page`) refused cleanly with zero partial state | `TestPagesMCPQuotaRefusals` | NOT RUN (pending) |
| T-11 | `queued`, `running`, `awaiting_approval`, `held`, `cancelled`, `failed`, and `needs_attention` via `get_publish_status` and `list_publish_operations` | `TestPagesMCPOperationStates` | NOT RUN (pending) |

## Evidence index

- [Packet 1 access audit](https://github.com/rtio/rapadura/blob/c19e437eeb3de5caf9b144e3efe3b3d5074888a6/.Codex/docs/analysis/2026-11-05-directory-packet-1.md); [packet 1b membership audit](https://github.com/rtio/rapadura/blob/c19e437eeb3de5caf9b144e3efe3b3d5074888a6/.Codex/docs/analysis/2026-11-05-directory-packet-1b.md).
- [Packet 2 read audit](https://github.com/rtio/rapadura/blob/c19e437eeb3de5caf9b144e3efe3b3d5074888a6/.Codex/docs/analysis/2026-11-05-directory-packet-2.md); [packet 3 publishing audit](https://github.com/rtio/rapadura/blob/c19e437eeb3de5caf9b144e3efe3b3d5074888a6/.Codex/docs/analysis/2026-11-05-directory-packet-3.md); [packet 4 MCP audit](https://github.com/rtio/rapadura/blob/c19e437eeb3de5caf9b144e3efe3b3d5074888a6/.Codex/docs/analysis/2026-11-05-directory-packet-4.md).
- [Packet 5 package audit](https://github.com/rtio/rapadura/blob/c19e437eeb3de5caf9b144e3efe3b3d5074888a6/.Codex/docs/analysis/2026-11-05-directory-packet-5.md); [packet 6 submission-materials audit](https://github.com/rtio/rapadura/blob/c19e437eeb3de5caf9b144e3efe3b3d5074888a6/.Codex/docs/analysis/2026-11-05-directory-packet-6.md). Provider research is dated 2026-11-05; revalidate before submission, not an assertion of current eligibility.
- [Final review and focused follow-up](review.md); [coordinator repair audit](https://github.com/rtio/rapadura/blob/c19e437eeb3de5caf9b144e3efe3b3d5074888a6/.Codex/docs/analysis/2026-11-05-directory-review-fixes.md); [verification provenance](README.md#verification-provenance).

No live test, provider access, deployment, enablement, submission or policy approval occurred in this packet. Final local candidate and full actual-race result are recorded in README. Do not store personal credentials or private access links in these records.
