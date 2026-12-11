# Rapadura for Grok

Connects Grok Build / Grok Bot to `https://agents.rapadura.net/mcp` over Streamable HTTP (with interactive OAuth 2.1 DCR token caching or `RAPADURA_TOKEN` bearer headers in CI) and bundles `rapadura-sites` plus the static-site deploy, redirects/domains, and rollback workflow skills.

Consumer Grok Connectors (`grok.com/connectors`) can add `https://agents.rapadura.net/mcp/pages` as a custom MCP connector.
