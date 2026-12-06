Last updated: 2026-11-05 18:25

# Directory implementation — independent final review

## Verdict — original review

**Request changes:** two P2 implementation defects reproduced independently. No P0/P1 finding retained. External release gates remain open regardless of those fixes. Keep both switches OFF.

- Reviewer: Sol/high; the one independent packet-7 review; no children or additional reviewers.
- Branch: `feat/directory-releases`.
- Baseline: `62e9f839d8589f642b1c98d1e0e2cc1dc696a2b6`.
- Candidate: `7215413741d5d5fa8e39ae2be645c01a971b7b44`.
- Scope: complete baseline-to-candidate implementation, tests, packages, help and packet audits; all eight packet-7 failure scenarios.
- GitHub fetch failed for lack of an HTTPS username credential. Local HEAD and remote-tracking branch match the candidate; current remote state was not independently verified.
- Detailed investigation: `.Codex/docs/analysis/2026-11-05-directory-final-review.md`.

## Actionable findings

### F1 — P2: reject malformed wire text before JSON repairs it

**Locations:** `internal/gateway/http_pages.go:35`, `internal/mcpserver/pages.go:99`, `internal/mcpserver/pages.go:103`.

The HTTP wrapper forwards raw bytes; both argument decoders use Go's permissive `encoding/json`. An invalid UTF-8 byte in a JSON string or an unpaired surrogate escape becomes U+FFFD before Core validates the decoded file content. The file then passes validation and is published with altered content instead of refusing unsupported input (PRD P-02/P-04).

**Independent evidence:** temporary overlay tests send `publish_page` through the actual `/mcp/pages` handler with `files[0].content` containing raw `0xff` or the unmatched escape `\ud800`. Each returns HTTP 200 and a successful operation with live version 1. Synthetic release read-back serves `bad-�`; the rejection assertions fail. No real site or credential is involved.

**Requested fix:** reject invalid UTF-8 and unpaired surrogate escapes before any lossy JSON decoding can erase the distinction. Add raw HTTP regressions asserting refusal without a publication operation/version. Preserve legitimate U+FFFD, valid surrogate pairs and Base64-looking literal UTF-8; all three independently passed positive controls. Do not reject replacement characters indiscriminately or add heuristic Base64 filtering.

### F2 — P2: close the direct-Core access-log capability

**Locations:** `internal/gateway/core.go:1412`, authorization at `internal/gateway/core.go:1417`; profile action gate at `internal/gateway/core_authz.go:110`.

`Core.Logs` authorizes with `site.read`, which the Pages profile permits. A valid Pages principal can therefore read the owned static site's access logs through Core despite the PRD's explicit access-log exclusion and packet-7's requirement to probe this boundary.

**Independent evidence:** a temporary overlay fixture reserves/publishes an owned synthetic static page, writes a synthetic access-log line and calls `Core.Logs` as the Pages principal. The call succeeds and returns that line; the refusal assertion fails.

**Requested fix:** explicitly refuse Pages principals at the log boundary, or use an appropriately denied distinct action without changing legacy behavior. Add a direct-Core regression.

**Impact boundary:** Logs is absent from the seven Pages tools, and the legacy REST/MCP transports reject Pages tokens. This is a direct-Core scope/defense-in-depth defect, not a demonstrated network log exploit or cross-owner leak.

## Verification and scenario coverage

Independently observed, in `rapadura-frontend-check:local` with Docker `--init --network none`, non-root and read-only source/module-cache mounts:

- `go test ./internal/gateway ./internal/store ./internal/mcpserver ./internal/github -run 'Pages|AppMembership' -count=1`: all four packages pass.
- Actual `-race`, five repetitions of checked-publish concurrency, post-upload rereads, membership refresh races, authorization/rejoin and membership application: gateway/store pass, exit 0. This is not the full race gate.
- Overlay-only malformed-wire and direct-Core-log probes: exit 1 with the two reproduced defects above. An earlier fixture quoting error was corrected before this valid run; it is not a product failure.
- Overlay-only valid U+FFFD, paired surrogate and literal Base64-looking text controls: all pass, with published-content read-backs.
- Packages/help/projections inspected; a narrow credential-pattern scan of both integration directories found no matching literals. Not a comprehensive guarantee about all secrets or future provider inputs.

| Packet-7 scenario | Result |
| --- | --- |
| OAuth profile/resource escape | Source inspection and focused authorization/refresh tests; no additional finding. |
| Legacy transports/direct Core bypass | Transport/unchecked-publish refusals hold in focused tests; F2 remains. |
| Operator/cross-owner history/hostname reuse | Core/store ownership and identity filtering inspected; focused tests pass. |
| Checked concurrency/idempotent replay | Version comparison and replay ordering inspected; focused tests and selected repeated actual race checks pass. |
| Revocation/upload/activation failure cleanup | Safe points, cleanup and recovery projections inspected; focused exit/revocation/recovery tests pass. |
| Strict MCP/file limits/schema smuggling | Existing limits/refusal tests pass; F1 remains on raw malformed text. |
| Membership races/staleness/outages/rejoin | Transaction/freshness/revocation code inspected; focused tests and selected actual race checks pass; live provider evidence pending. |
| Secrets/false success claims | No additional finding retained. Historical success or held records do not establish the current live version; use `get_page`. External/live claims remain unverified. |

Coordinator-supplied, not independently rerun: combined-tree full Linux `scripts/check.sh -count=1` exit 0 with Node required; Python builder tests 11/11; prior backend full gates and targeted actual race checks. Both package commits signed G and pushed according to the coordinator. No full-suite rerun was needed for these focused concerns.

## Unresolved external gates

These are separate from F1/F2 and are not fabricated implementation failures:

- **OpenAI schema incompatibility:** documented DCR requires `mcpServers.rapadura.extensions.com.openai.auth`; portable MCP schema disallows that extension (`additionalProperties:false`, only `type`/`url`/`headers`). Already disclosed in packet 5. Obtain compatible provider guidance/acceptance; do not remove OAuth. No live portal validation here.
- **Release verification:** full actual race gate; authorized R-03 deployment and baseline/candidate comparison; operational write-disable/restoration/token revocation while existing sites remain online.
- **Actual clients:** separate ChatGPT/Claude T-01–T-15, cross-client behavior, supported desktop/mobile surfaces and measured file-transfer limits. Local fake tests do not prove client behavior.
- **GitHub App:** real configured read-only installation, private-member visibility, removal propagation and outage/freshness behavior using dedicated authorized test accounts.
- **Publisher and policy:** domain/publisher identity, verified logo, public website/docs/support/privacy/terms/access-request URLs, approved policy and secure reviewer identity/access.
- **Provider acceptance:** manual admission/eligibility/account/region/surface requirements, scans, submission, review, approval, public listing and eligible-member connection all require their own evidence.

## Handoff boundary

Only the two review artifacts are written. Product and index remain untouched. No staging, commit, push, deploy, provider submission, PR or switch enablement. Existing untracked packet-1 audit and ChatGPT `__pycache__` are preserved. Coordinator owns remediation, commit and delivery. No production or live-client outcome is claimed. Usage/cost and total elapsed time are unavailable, not estimated.

## Focused F1/F2 boundary-change follow-up — 2026-11-05

**Current verdict: F1 resolved; F2 resolved in the uncommitted working tree over `7215413741d5d5fa8e39ae2be645c01a971b7b44`. No actionable new defects found in this delta.** The original findings above remain the pre-fix history, not the current verdict. Sol/high; no children; no repeat whole-branch review.

### F1 resolution evidence

- `internal/mcpserver/pages_json.go:11` checks UTF-8 and JSON syntax before indexed escape scanning. Syntax validation guarantees complete escapes; the high-surrogate branch checks bounds before reading the adjacent low surrogate. The scanner consumes escaped backslashes/quotes and paired escapes exactly once, rejects standalone high/low surrogates, and does not rewrite accepted bytes.
- `internal/gateway/http_pages.go:35` validates the bounded raw body before SDK decoding; `internal/mcpserver/pages.go:99` separately validates direct raw tool arguments before unmarshalling. The 512 KiB cap and prior empty-body behavior remain intact.
- `internal/gateway/pages_review_regression_test.go:9` independently passes four malformed-wire cases: HTTP 400, zero versions and only the pre-existing reservation operation. Its positive controls at line 39 read back the exact published valid U+FFFD, surrogate pair, escaped-backslash and Base64-looking literal text.
- Temporary overlay probes pass all 2,048 lone-surrogate refusals, 5,120 valid pair combinations in keys/values, sampled Unicode scalars, backslash parity 1–24, escaped quotes, uppercase hex and truncation/bounds checks. 50,000 deterministic short random inputs cause no panic; not an exhaustive fuzz campaign. Separate in-memory MCP raw-argument probes reject malformed text with zero service calls and accept the valid controls without the HTTP wrapper.

### F2 resolution evidence

- `internal/gateway/core.go:1413` refuses a Pages principal before site lookup. The nil-safe `IsPages` leaves the legacy path unchanged.
- `internal/gateway/core_pages_logs_test.go:12` independently passes: a Pages principal cannot read the synthetic access line, but a valid legacy read token can read that exact line. Existing static `TestCoreLogs` and apps `TestAppsLogsAreTheOwnersOnly` also pass.
- A temporary closed-store probe returns `forbidden`/403 and nil logs for empty, missing, foreign and malformed host strings, proving the Pages refusal precedes store lookup.

### Follow-up verification and limits

Independent command (Darwin/arm64, Go 1.27.2; local fakes/loopback only):

```sh
go test -overlay "$TMPDIR/rapadura-directory-boundary-followup/overlay.json" \
  ./internal/gateway ./internal/mcpserver \
  -run 'Pages|^TestCoreLogs$|^TestAppsLogsAreTheOwnersOnly$' -count=1 -v
```

Exit 0: gateway 16.900s; mcpserver 0.412s; 65 top-level tests pass. Log: `$TMPDIR/rapadura-directory-boundary-followup/focused.log`. `git diff --check` passes. All seven reviewed product/test files retain their pre-review SHA-256 values. Coordinator's RED-before-fix report was read, not independently repeated by reverting shared files.

This is not a full-suite or actual-race result. The coordinator owns Linux full actual-race session 93473; this review neither duplicates nor polls it. Known OpenAI schema incompatibility and every external release/client/GitHub App/policy/provider gate remain unchanged. **Keep both switches OFF.** No live, deployment or provider-acceptance claim; no product edits, staging, commit, push, deployment or external provider contact. Only these two review artifacts updated, with other untracked artifacts preserved.

## Coordinator integration

The reviewed delta is committed as `3fe5d21ffcfa03a3814dadc476d1062956c2f210` (F1) and `17611f83ea7095cb319ae33732a261aaf4bafcd2` (F2), both signed and pushed. Unchanged staged-tree full checks passed for both. Coordinator full actual Linux race gate completed with exit 0 on the same product/test bytes; detector required, no skipped detector. This integration evidence supplements the independent review above; it does not claim provider or production verification.
