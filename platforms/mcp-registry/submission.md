# Official MCP Registry (`registry.modelcontextprotocol.io`) Submission

Status: **Prepared / ready for `mcp-publisher`** (awaiting owner approval & `net.rapadura` namespace verification).

## Manifests generated from `catalog/services.json`

- [`server.pages.json`](server.pages.json) — `net.rapadura/pages` (`https://agents.rapadura.net/mcp/pages`, 7 consumer-friendly tools + MCP Apps cards)
- [`server.mcp.json`](server.mcp.json) — `net.rapadura/mcp` (`https://agents.rapadura.net/mcp`, 20 developer static-hosting & domain tools)

Both files conform to `https://static.modelcontextprotocol.io/schemas/2025-12-11/server.schema.json` using `"type": "streamable-http"` remotes, repository provenance (`rtio/rapadura-directory`, GitHub ID `1485988391`), and matching `catalog/brand.json` version.

## One-time namespace verification & publish (owner action)

Domain namespaces (`net.rapadura/*`) require proving ownership of `rapadura.net` via DNS TXT or HTTP verification in the `mcp-publisher` CLI:

```bash
# Install mcp-publisher (see https://registry.modelcontextprotocol.io)
mcp-publisher login dns --domain rapadura.net
mcp-publisher publish platforms/mcp-registry/server.mcp.json
mcp-publisher publish platforms/mcp-registry/server.pages.json
```

Downstream clients including VS Code (`@type:mcp`) and GitHub's MCP Registry index entries automatically from `registry.modelcontextprotocol.io`.

## References

- Official MCP Registry: https://registry.modelcontextprotocol.io
- Schema reference: https://static.modelcontextprotocol.io/schemas/2025-12-11/server.schema.json
