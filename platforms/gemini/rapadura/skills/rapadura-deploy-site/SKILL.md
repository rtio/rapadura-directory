---
name: rapadura-deploy-site
description: >-
  Audit a local static build output directory and deploy it safely to Rapadura Network via /mcp
  or the rapadura CLI. Use when deploying Vite, Astro, Hugo, Next.js static export, Eleventy,
  Jekyll, or plain HTML folders, validating build artifacts for broken links or case mismatches,
  or choosing between inline MCP uploads and local CLI publishing.
license: MIT
compatibility: Requires Python 3 (stdlib only) locally and the Rapadura MCP server (/mcp) or rapadura CLI.
metadata:
  author: Rapadura Network
  version: "0.1.6"
  homepage: https://rapadura.net
---

# Deploy a Local Static Site to Rapadura

Use this workflow when turning a local project or static build folder into a live public hotsite on Rapadura Network (`https://<slug>.rapadura.space`) via `https://agents.rapadura.net/mcp`.

## Workflow

1. **Detect or locate the built static directory:**
   Resolve `<skill-dir>` to this installed skill's directory, keep `.` relative to the project root, and run the bundled preflight script (pass `dist`, `out`, `public`, `_site`, or a plain HTML folder directly instead of `. --detect` when already known):

   ```sh
   python3 '<skill-dir>/scripts/preflight_static_site.py' . --detect --json
   ```

   If a generator (`Vite`, `Astro`, `Next.js`, `Hugo`, `Eleventy`, `Jekyll`) is detected and its output folder has not been built yet, build it before re-running preflight. Detailed audit code reference: [scripts/preflight_static_site.py](scripts/preflight_static_site.py).

2. **Resolve all preflight blocking errors before uploading:**
   The preflight audit fails (`exit 1`) on issues that would break a Linux-hosted Rapadura site or leak secrets:
   - Missing root `index.html`, symlinks, `.git/`, or `node_modules/`
   - Server-side code (`.php`, `.py`, `.rb`, `.sh`, `.asp`, `.jsp`, `.htaccess`) — Rapadura serves static assets only
   - Environment files (`.env`, `.env.*` except `.env.example`), key/certificate/SQLite files, or embedded API tokens / private keys (stream-scanned across text bundles of any size)
   - Broken local HTML links/assets, `localhost`/`127.0.0.1` URLs, `..` path traversal, `_redirects` syntax errors, or **macOS/Windows case-sensitivity mismatches** (`App.css` vs `app.css`)
   - Exceeded member limits (`20,000` files, `100 MB` max file, `100 MB` max upload)

   Also review warnings: inspect any `secret_scan_skipped` warning before uploading, add a root `404.html` if desired, and use content-hashed CSS/JS/image filenames when updating assets (Rapadura caches CSS/JS/images for 1 week while HTML uses `Cache-Control: no-cache`).

3. **Choose the right upload transport:**
   Follow `transport_recommendation` from the preflight JSON output:
   - `hosted_inline_ok` (small text-only sites): pass inline UTF-8 `files` directly to the `publish_site` MCP tool (include the full file set, plus `index.html` at root).
   - `cli_or_stdio` (large builds, `> 50` files, or binary assets like PNG/WOFF2/MP4): publish from disk using local `rapadura publish <dir> --site <slug> --json` (add `--create` for new sites) or local `rapadura mcp` (`stdio`) with `path`.

4. **Inspect quota, site state, and dry-run plan:**
   - Call `whoami` and `show_limits` on `/mcp` to confirm caller identity, remaining site slots, and storage quota.
   - Call `list_sites` and (for updates) `show_site` so you know whether creating or updating.
   - Run `plan_change` to preview the plan and digest before mutating production.

5. **Confirm with the user, deploy, and wait for completion:**
   - Ask for explicit confirmation showing the target hostname (`<slug>.rapadura.space`), whether it creates a new public site or replaces an existing version, and remind the user published hotsites are publicly reachable.
   - Pass a fresh ASCII `request_key` to `create_site` / `publish_site`. Reuse the same `request_key` only when retrying an identical uncertain network failure.
   - Poll `get_operation` (`list_operations` / `cancel_operation` if needed). Never report a deploy as live while `status` is `queued`, `running`, `awaiting_approval`, or `succeeded` with reason `held`. Verify final live URL (`https://<slug>.rapadura.space`) and immutable version preview (`https://<slug>--v<n>.rapadura.space`).
