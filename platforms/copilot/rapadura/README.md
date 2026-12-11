# Rapadura for GitHub Copilot CLI & VS Code

Portable Agent Plugins 1.0 bundle connecting Copilot CLI to `https://agents.rapadura.net/mcp` (`mcp` OAuth scope) paired with three local-workspace workflow skills and zero-dependency Python 3 preflight/verification scripts:

- `rapadura-deploy-site` (`scripts/preflight_static_site.py`) — generator detection, broken-link & case-mismatch checks, streamed secret blocking across text files, and upload transport guidance.
- `rapadura-redirects-and-domains` (`scripts/check_redirects_and_dns.py`) — `_redirects`/SPA validation, live `301`/`302` probing, and custom-domain DNS/TLS checks.
- `rapadura-debug-and-rollback` (`scripts/verify_live_site.py`) — live route/asset checks and immutable `--v<n>` comparison before rolling back.

```bash
copilot plugin marketplace add rtio/rapadura-directory
copilot plugin install rapadura@rapadura
```
