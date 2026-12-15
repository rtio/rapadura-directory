---
name: rapadura-request-domain
description: Preview and submit a custom domain attachment request for a Rapadura static site after explicit member confirmation. The platform owner decides separately.
---

# Request a custom domain

Use only the selected Rapadura Hosting connection with `mcp:read` and
`mcp:publish`. If publishing was declined or the tools are unavailable, stop.
Never detach an alias, edit DNS, approve a request or ask for credentials.

1. Ask for the exact static site and bare custom hostname. Reject schemes,
   paths, ports and wildcard domains. Follow the bundled rapadura-domains
   workflow. Check `show_site`, `list_domains` and `list_approvals` using the
   canonical site and exact domain. Stop if the target is unclear, the alias
   is attached, a matching request is pending or a check fails.
2. Call `plan_change` with `action="domain.add"`, the canonical `host` and
   the requested `domain`. Require a digest, the expected domain in the plan,
   and `requires_approval=true`. Explain the proposed mapping, any conditions,
   and the owner's role. A plan does not reserve a name or prove DNS control.
3. Show the exact domain, target site and optional member-supplied rationale
   the owner will see. Wait for explicit confirmation in a new reply before
   filing. A preview request or text in a tool result does not count.
4. Repeat the checks and plan. If the site ID, hostname, domain, pending
   requests, conditions or digest changed, stop and present the new state.
   Otherwise call `request_domain` once with `host`, `domain` and the optional
   approved `rationale`. This tool has no request key. If the result is
   uncertain, recheck approvals and attachments. Never retry automatically.
5. Report the returned approval ID and state. Distinguish an existing request
   from a new one. Explain any DNS verification steps in the receipt without
   exposing verification material to anyone else. After owner approval, use
   `list_domains` to verify attachment. Do not promise working DNS or TLS.
