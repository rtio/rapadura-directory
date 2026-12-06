Last updated: 2026-11-05 18:25

# Execution usage

Actual model/effort assignments supplied by the coordinator, not price quotes. Sol means `gpt-6.1-sol`; Luna means `gpt-6-luna`. No review swarm. Packets 5 and 6 ran concurrently after packet 4; other implementation packets followed their dependencies.

| Packet / phase | Model | Effort | Attempts / execution evidence | Tokens / cost | Elapsed | Escalation / reason |
| --- | --- | --- | --- | --- | --- | --- |
| 1 restricted access | Sol | high | Completed; total attempts not aggregated | Unavailable | Unavailable | Planned high for OAuth/grant/resource boundaries; no model escalation reported |
| 1b membership | Sol | high | Completed; total attempts not aggregated | Unavailable | Unavailable | Planned high for freshness/removal/refresh races; no model escalation reported |
| 2 reads/contracts | Sol | medium | Completed; total attempts not aggregated | Unavailable | Unavailable | Fixed projections and bounded read contract; no model escalation reported |
| 3 safe publishing | Sol | high | Completed; total attempts not aggregated | Unavailable | Unavailable | Planned high for expected-version/replay/concurrency safety; no model escalation reported |
| 4 MCP integration | Sol | medium | Completed; total attempts not aggregated | Unavailable | Unavailable | Adapter/schema/transport work against fixed contract; no model escalation reported |
| 5 ChatGPT package | Luna | medium | Completed concurrently with 6; total attempts not aggregated | Unavailable | Unavailable | Bounded package/build/copy task; provider schema conflict disclosed, not hidden by model substitution |
| 6 Claude materials | Luna | medium | Completed concurrently with 5; total attempts not aggregated | Unavailable | Unavailable | Bounded portal/help/case task; external policy decisions left to owner |
| 7 final independent review | Sol | high | One whole-branch review; found F1/F2 | Unavailable | Unavailable | Planned independent boundary review, not a swarm |
| Coordinator F1/F2 repairs | gpt-6-astra (inline coordinator) | medium | Narrow fixes with regression evidence; no additional implementation delegate | Unavailable | Unavailable | Small fixes performed inline per orchestration instruction |
| 7 narrow independent follow-up | Sol | high | One focused F1/F2 follow-up; 65 top-level tests pass, no new actionable defect in delta | Unavailable | Unavailable | Input-validation/authorization boundary changes justified a narrow re-check, not repeat whole-branch review |
| 7 client-evidence/release records | Sol | medium | This bounded local records pass; no children, no actual-client runs | Unavailable | Unavailable | Fixed evidence/owner tables; no model escalation or new provider research |

Test failures, fixture corrections and continuation history remain in the individual [packet audits](gates.md#evidence-index). They are not counted as separate model attempts without trustworthy run totals. Per-command test durations are not total worker elapsed time. No token/cost totals, verified prices, cost comparison or estimated savings are available.

Packets 1–6 and reviewed F1/F2 repairs are committed and pushed through `17611f83ea7095cb319ae33732a261aaf4bafcd2`. Full actual-race gate passed with the detector required. Local code completion is not release completion: actual clients/surfaces/limits, deployed comparison, real GitHub App, publisher/policy/reviewer inputs, provider eligibility, submissions, scans/reviews/approval and public listing evidence remain open. See [gates](gates.md); both switches stay OFF.
