Last updated: 2026-11-27

> These records moved here from `testing/directory-release/` in rtio/rapadura on 2026-12-06. Source paths they name without a link (`internal/...`, `landing/...`, `docs/en/...`) are files in the private [rtio/rapadura at c19e437e](https://github.com/rtio/rapadura/tree/c19e437eeb3de5caf9b144e3efe3b3d5074888a6), the last commit that held them.

# Directory release evidence

**Local implementation is complete through packets 1–6 plus reviewed F1/F2 fixes. Release is blocked.** This record does not authorize deployment, feature enablement, provider access or submission.

## Candidate and configuration

| Field | Recorded value |
| --- | --- |
| Evidence date | 2026-11-05; local records use America/Fortaleza time |
| Source baseline | `62e9f839d8589f642b1c98d1e0e2cc1dc696a2b6`; planning source, not a verified deployed baseline |
| Pushed implementation | `17611f83ea7095cb319ae33732a261aaf4bafcd2`; coordinator verified push to origin/feat/directory-releases |
| Reviewed candidate | Implementation including committed, reviewed F1 malformed-Unicode and F2 direct-Core-log fixes |
| Exact final candidate commit | `17611f83ea7095cb319ae33732a261aaf4bafcd2` |
| Production baseline/candidate | Not inspected or deployed by this packet; R-03 blocked |
| Feature configuration | `RAPADURA_PAGES_ENABLED=false`; `RAPADURA_PAGES_WRITES_ENABLED=false`; keep both OFF |
| Intended connection | `<GATEWAY_URL>/mcp/pages`, OAuth `pages`, resource bound to that exact endpoint; deployment URL pending |
| Membership | Local contract: Members-read GitHub App; 60 s poll, 15 s deadline, 120 s maximum evidence age; real configuration/behavior unverified |
| Actual clients | No configured authorized environment; every client case, surface and payload-limit check NOT RUN |

This packet's `git fetch` failed due to unavailable GitHub HTTPS authentication. Local branch is `feat/directory-releases`. Remote freshness is coordinator-supplied, not independently verified here.

## Read the records

- [ChatGPT evidence](chatgpt.md): separate T-01–T-15 and provider-specific pending checks.
- [Claude evidence](claude.md): separate T-01–T-15 and provider-specific pending checks.
- [Requirements and gates](gates.md): all PRD IDs, responsible roles and concrete next actions.
- [Independent review](review.md): original findings and focused resolution; unchanged by this packet.
- [Usage](usage.md): actual packet model/effort, with unknown totals left unknown.
- [PRD](https://github.com/rtio/rapadura/blob/c19e437eeb3de5caf9b144e3efe3b3d5074888a6/plans/2026-11-05-chatgpt-claude-directory-prd.md), [execution packet](https://github.com/rtio/rapadura/blob/c19e437eeb3de5caf9b144e3efe3b3d5074888a6/plans/2026-11-05-directory-execution/07-review-release.md), [contracts](https://github.com/rtio/rapadura/blob/c19e437eeb3de5caf9b144e3efe3b3d5074888a6/plans/2026-11-05-directory-execution/contracts.md), [packet-7 working audit](https://github.com/rtio/rapadura/blob/c19e437eeb3de5caf9b144e3efe3b3d5074888a6/.Codex/docs/analysis/2026-11-05-directory-release-evidence.md).

## Verification provenance

| Evidence | Result and limit |
| --- | --- |
| Shared Linux `scripts/check.sh -count=1` | PASS before fixes and in unchanged staged-tree hooks for each F1/F2 commit; supported Linux environment |
| ChatGPT Python builder suite | 11 PASS, coordinator-supplied; package generation, not provider validation |
| Post-fix Pages tests | PASS, coordinator-supplied; local fakes/loopback, not real client acceptance |
| Final Sol/high review | Found F1/F2; historical failures retained in review.md |
| Focused Sol/high follow-up | F1/F2 resolved; 65 independent top-level tests PASS, no new actionable defect in delta; local fakes/loopback and overlay probes |
| Selected actual `-race` checks | PASS in independent final review; targeted checks only, not a full race gate |
| Full actual Linux race gate | **PASS, exit 0**, on the product/test tree committed as `17611f83ea7095cb319ae33732a261aaf4bafcd2`: `RACE=1 RAPADURA_REQUIRE_RACE=1 CGO_ENABLED=1 RAPADURA_REQUIRE_NODE=1 scripts/check.sh -count=1`; coordinator session 93473; `$TMPDIR/rapadura-directory-review-fixes/full-race.log` |
| Packet-7 records | Local relative links and whitespace checked; see working audit; no product tests added or rerun |
| Non-production `/mcp/pages` e2e edge states (rtio/rapadura#128) | Automated `/mcp/pages` e2e tests in `internal/gateway/e2e_pages_test.go` (`TestPagesMCPMixedInventory`, `TestPagesMCPQuotaRefusals`, `TestPagesMCPOperationStates`); covers deleted static sites and `KindApp` exclusions (`T-04`), `../` traversal and `quota_exceeded`/`storage_quota_exceeded` refusals (`T-08`), and `queued`/`running`/`awaiting_approval`/`held`/`cancelled`/`failed`/`needs_attention` states via `get_publish_status` and `list_publish_operations` (`T-11`); live client acceptance runs (rtio/rapadura#123, rtio/rapadura#124) remain `NOT RUN` |

The race row records the coordinator handoff, not a fresh process observation. Do not poll or duplicate that run. Coordinator must record its exit/result, exact tested tree and final candidate SHA before release claims. Temporary logs may expire; retain a sanitized durable result, not credentials or access-bearing URLs.

## Release state

| Stage | ChatGPT | Claude |
| --- | --- | --- |
| Local package/help | Prepared; unresolved MCP schema/DCR extension conflict | Prepared field map and review instructions |
| Actual client acceptance | NOT RUN | NOT RUN |
| Deployment / enablement | Not performed here; both switches OFF | Not performed here; both switches OFF |
| Eligibility / submission | Not established / not submitted | Not established / not submitted |
| Provider scan / review / approval | Not run / not requested / not established | Not run / not requested / not established |
| Public listing / eligible-member connection | Not verified / NOT RUN | Not verified / NOT RUN |

Each provider can proceed independently after shared gates and its own requirements pass. A package, fake-server pass, submission, approval and public listing are distinct states. After each listing is actually public, the release owner schedules a 30-day review of connection, confirmed publish and page-list outcomes, separating expected refusals from errors. Record duplicate retry publications, incorrect success reports and unauthorized access incidents with a target of zero each. Use existing approved operational data; do not add transcript collection.
