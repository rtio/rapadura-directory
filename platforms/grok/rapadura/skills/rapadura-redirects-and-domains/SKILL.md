---
name: rapadura-redirects-and-domains
description: >-
  Configure and verify Rapadura static-site `_redirects` rules (exact 301/302 rules or SPA fallback)
  and custom domain DNS/TLS setup. Use when authoring `public/_redirects`, enabling history-mode
  SPA routing, checking live redirect status and Location headers, or verifying `_rapadura-verify`
  TXT and A records for a custom domain.
license: MIT
compatibility: Requires Python 3 (stdlib only; uses dig/nslookup when present for TXT lookup) and Rapadura /mcp.
metadata:
  author: Rapadura Network
  version: "0.1.6"
  homepage: https://rapadura.net
---

# Configure Redirects, SPA Routing, and Custom Domains on Rapadura

Use this workflow when configuring `_redirects`, client-side SPA routing (`React`, `Vue`, `Svelte`, `Vite`), custom `404.html`, or custom domain DNS and TLS on Rapadura (`https://agents.rapadura.net/mcp`).

## Part A: Author and verify `_redirects` & SPA routing

1. **Follow Rapadura's exact `_redirects` grammar:**
   Place `_redirects` at the site root (for Vite/Astro, put it in `public/_redirects` so builds emit `dist/_redirects`):
   - Exact redirects, one per line: `<source> <target> [301|302]` (no wildcards in exact rules).
   - Opt-in SPA fallback (only allowed wildcard and only allowed `200` rule, at most once):
     `/* /index.html 200`
   - Exact rules and existing files take precedence over `/* /index.html 200`; missing static asset extensions (`.js`, `.css`, `.png`, etc.) still return `404` so broken bundles never return HTML; `/_redirects` itself always returns `404`.
   - For custom error pages, place `404.html` at the site root.

2. **Validate `_redirects` locally before publishing:**
   Resolve `<skill-dir>` to this installed skill's directory while keeping `./dist` relative to the site project root:

   ```sh
   python3 '<skill-dir>/scripts/check_redirects_and_dns.py' \
     --redirects ./dist/_redirects \
     --site-dir ./dist \
     --json
   ```

   Reference: [scripts/check_redirects_and_dns.py](scripts/check_redirects_and_dns.py). Fix duplicate sources, self-redirects, cycles, unsupported wildcards, or missing SPA `index.html` before deploying.

3. **Probe live redirects after publishing:**
   Confirm `plan_change` + user confirmation before publishing updated `_redirects` via `publish_site` / `rapadura publish`. Once `get_operation` succeeds, run the no-redirect probe against production (replacing `'https://my-site.rapadura.space'` with the live site URL):

   ```sh
   python3 '<skill-dir>/scripts/check_redirects_and_dns.py' \
     --redirects ./dist/_redirects \
     --live-url 'https://my-site.rapadura.space' \
     --json
   ```

## Part B: Request and verify a custom domain

1. **Inspect existing domains and approvals first:**
   Call `list_domains` and `list_approvals` on `/mcp` so you do not submit a duplicate request.

2. **Ask for explicit user confirmation before requesting or removing a domain:**
   - Adding a domain (`request_domain`) requires confirming the target `<slug>.rapadura.space` site, exact `<domain>`, and reason. Never file an unsolicited request or pretend the domain is live before owner approval.
   - Detaching a domain (`remove_domain`) takes effect immediately with no approval gate — always require explicit confirmation first.

3. **Verify DNS records before and after approval:**
   From the `request_domain` receipt, give the user the exact `_rapadura-verify.<domain>` TXT value and target `A` IP, instructing them to keep the `A` record **DNS-only (not CDN-proxied)** at least until the TLS certificate is issued. Verify DNS propagation and HTTPS redirect health locally (pass `--verify-token` using the bare token value *without* the `rapadura-verify=` prefix; the script adds the prefix automatically):

   ```sh
   python3 '<skill-dir>/scripts/check_redirects_and_dns.py' \
     --domain 'www.example.com' \
     --expected-ip '192.0.2.10' \
     --verify-token 'your-verify-token' \
     --json
   ```
