---
name: rapadura-debug-and-rollback
description: >-
  Diagnose broken Rapadura deploys, compare the live URL against retained immutable version URLs
  (--vN), inspect site logs and failed operations, and execute safe rollbacks via /mcp. Use when
  a deployed site serves stale or broken assets, returns 404/500, or needs a verified rollback.
license: MIT
compatibility: Requires Python 3 (stdlib only) locally and the Rapadura MCP server (/mcp) or rapadura CLI.
metadata:
  author: Rapadura Network
  version: "0.1.6"
  homepage: https://rapadura.net
---

# Debug Live Deploys and Execute Safe Rollbacks on Rapadura

Use this workflow when a live Rapadura hotsite (`https://<slug>.rapadura.space`) behaves unexpectedly, returns missing assets, or needs comparison and rollback to an earlier immutable version (`https://<slug>--v<n>.rapadura.space`).

## Workflow

1. **Verify the live site and linked assets:**
   Resolve `<skill-dir>` to this installed skill's directory, replace `'https://my-site.rapadura.space'` with the live site URL, and probe `/` plus critical routes locally to detect HTTP errors or assets mistakenly returning HTML (e.g., an SPA fallback serving `index.html` for a missing script):

   ```sh
   python3 '<skill-dir>/scripts/verify_live_site.py' \
     --url 'https://my-site.rapadura.space' \
     --routes / /about \
     --json
   ```

   Reference: [scripts/verify_live_site.py](scripts/verify_live_site.py). By default `verify_live_site.py` enforces same-origin verification; pass `--allow-origin 'https://example.com'` if the live URL intentionally redirects to a custom domain.

2. **Inspect server state, traffic logs, and version history via `/mcp`:**
   - Call `show_site` to read the active live version, state, and domain attachments.
   - Call `list_operations` and `get_operation` to check if a recent publish failed, was `held`, or needs owner attention (in which case the earlier version may still be live or an asset was omitted from a publish).
   - Call `site_logs` to inspect recent HTTP statuses and failing asset/route paths hitting production.
   - Call `list_versions` (up to `20` versions retained) to find candidate earlier versions (`--v<n>`).

3. **Compare live against a retained immutable version before rolling back:**
   Every retained version stays directly reachable at `https://<slug>--v<n>.rapadura.space`. Compare the live URL and the candidate version side-by-side (replacing URLs and `--v3` with the target version):

   ```sh
   python3 '<skill-dir>/scripts/verify_live_site.py' \
     --url 'https://my-site.rapadura.space' \
     --compare 'https://my-site--v3.rapadura.space' \
     --routes / /about \
     --json
   ```

   Check the verdict (`candidate_healthier`, `live_healthier`, `both_healthy`, `both_degraded`, `incomplete_coverage`, `unverified_comparison`), route status/hash diffs, and assets that pass on the candidate while failing on live. Reuse the same `--allow-origin 'https://example.com'` flag from step 1 if the live `--url` intentionally redirects to a custom domain (`--allow-origin` applies only to `--url`, never to `--compare`). Note that top-level unhashed `.css`/`.js`/images are cached for 1 week by clients whereas HTML answers `Cache-Control: no-cache`.

4. **Preview, confirm, roll back, and re-verify live:**
   - Call `plan_change` for the candidate target version so the exact rollback plan is explicit.
   - Ask for **explicit user confirmation** naming the target site, current live version, and rollback version before calling `rollback_site`. Also require explicit user confirmation naming the target site before taking any public site offline via `delete_site`; never roll back or soft-delete silently.
   - Call `rollback_site` with a fresh `request_key`, poll `get_operation` to completion (`succeeded` without `held`), and re-run `verify_live_site.py` against all critical routes (reusing the same `--allow-origin` flag if the live URL intentionally redirects to a custom domain) to verify live server responses:

   ```sh
   python3 '<skill-dir>/scripts/verify_live_site.py' \
     --url 'https://my-site.rapadura.space' \
     --routes / /about \
     --json
   ```

   Check `status`, `errors`, `assets_skipped`, and `truncated_routes` before calling the rollback verified:
   - Automated verification requires `status: "pass"` (`errors` empty, `assets_skipped: 0`, and `truncated_routes` empty).
   - If `assets_skipped` is nonzero, rerun with `--max-assets` set at least as high as `assets_total_discovered` (note that if any errors were found, `status` is `"fail"` rather than `"incomplete"` even when `assets_skipped` is nonzero).
   - Error precedence: `errors` take precedence over `truncated_routes`. When both `errors` and `truncated_routes` are present, `status` is `"fail"` (not `"incomplete"`); investigate and resolve both the failing errors and the truncated routes.
   - Healthy HTML exceeding the 5 MiB capture cap: `status` is `"incomplete"` solely due to HTML truncation when `errors` is empty, `assets_skipped: 0`, and `truncated_routes` is nonempty (increasing `--max-assets` does not clear HTML truncation). You can complete verification manually only when every truncated route keeps every redirect hop on the live origin or an explicitly allowed origin (`--allow-origin`) and returns a fresh, uncached successful 2xx response from the network with its full expected HTML body (not a bodyless response such as 204 and never a cached 200; inspect for example via `curl -sS -D -` or browser DevTools with **Disable cache** enabled) and every in-scope linked asset in that full HTML that the automated run did not verify — including stylesheets, scripts, images (`src`/`srcset`/`poster`), media, web manifests (`rel="manifest"`), icons (`rel="icon"`/`shortcut`/`apple-touch-icon`), and assets in tags crossing the 5 MiB capture cap — keeps every redirect hop on the live origin or an explicitly allowed origin and returns a fresh, uncached HTTP 200 network response with its expected non-HTML MIME type. Record the outcome separately as **manually verified (HTML capture truncated)** alongside the automated `status: "incomplete"` and `truncated_routes` fields — never report the automated `verify_live_site.py` run itself as `status: "pass"`.
   - Browser cache note: a passing verification confirms current server responses (unhashed assets cached before the rollback can still linger in returning visitors' browser caches for up to 1 week, so confirm in an affected browser session or version asset filenames for stale-asset incidents).
