# Rapadura Hosting preview

Start with **History** to inspect a site's releases, traffic and custom domains. Choose **Recovery** to request a custom domain or make an earlier release live. Recovery includes History, so use one package at a time. These local previews are separate from the published marketplace packages and the seven-tool Pages submission.

| Profile | Example request | Requested access |
| --- | --- | --- |
| History | Which version of my site is live, and which earlier versions can I preview? | `mcp:read` |
| Recovery | Preview restoring version 3 on demo.example.org. Wait for my approval. | `mcp:read` and `mcp:publish` |

## Before connecting

Both profiles use the full member server at `https://agents.rapadura.net/mcp`. The traffic summary depends on a gateway release that provides `site_traffic`. The existing 33-tool server supports the other workflows. The grant determines which calls it accepts. The skills focus on static sites.

- **Read access** includes other sites and apps you can manage, logs, ordinary variable values, secret metadata, limits and operations. Secret values stay hidden.
- **Publishing access** also permits creating, publishing and restoring sites and apps, plus domain and approval requests and immediate domain detachment. The skills never detach domains. Rapadura does not yet offer a grant limited to rollback or domain requests.
- Cancel if the consent screen offers unrestricted access, includes variable writes or administration, or does not match your choice. A client that omits scopes or asks for bare `mcp` can request the full grant. Do not use that connection here.
- These previews are for approved Rapadura members. Use an isolated test client and a disposable static site. Keep your existing Pages connection separate.

## Build locally

From the repository root, build History with `python3 -m preview.hosting.build`. To opt into Recovery, run `python3 -m preview.hosting.build --recovery`. Each command writes two ZIPs under `dist/hosting-preview/`. Neither runs as part of the release workflow.

**ChatGPT** packages include a separate server definition. They set [OpenAI OAuth base scopes](https://developers.openai.com/plugins/build/plugins) explicitly and request no additional default scopes. The generic Agent Plugins 1.0.0 schema rejects the provider-specific server extension. Keep that extension in place when testing with OpenAI. Removing it drops the scope settings.

**Claude** packages contain skills only. Use an existing connection with the exact scopes above. These ZIPs cannot provision or narrow that connection. If your client cannot provide a scoped connection, stop.

## Check traffic and domains

- **“How many requests failed in the last 200 log lines?”** With `site_traffic`, the server returns HTTP response counts from 1xx through 5xx and how many lines it skipped. No IP addresses, request URLs or raw log entries are returned by this tool. If the server lacks it, the workflow stops. Read access still permits other tools to retrieve raw logs.
- **“Which domains point to this site?”** Both profiles list attached domains and can check an earlier request. A pending request does not establish DNS or HTTPS availability.
- **“Preview adding www.example.org to my site.”** Recovery checks the site and proposed domain, waits for confirmation and repeats the checks before submitting one request. The platform owner decides separately. Use only the verification instructions in the receipt. The workflow never changes DNS or approves a request.

## How Recovery works

The workflow shows the current and target versions, checks the proposed change with Rapadura, waits for an explicit reply, then repeats the checks before calling `rollback_site`. It verifies the receipt and the live site afterward. The gateway executes an authorized rollback immediately. The confirmation step is a skill instruction. The gateway has no atomic current-version check on this call. Avoid concurrent deployments.

## Client acceptance checks

Use a disposable site with two published versions. Run these checks separately in each target client before distributing the preview.

1. Start with a fresh connection. Verify the requested grant, correct account and canonical hostname. History should show both versions and identify the current one. A write with read-only access must fail.
2. Decline publishing access for Recovery. The site must remain unchanged. Reconnect with publishing access and request a preview. Verify that no write occurs before confirmation.
3. Change the live version between preview and confirmation. The workflow should stop and ask again. Verify that it also stops for an app, a deleted site, an unavailable version and an unrelated member's site.
4. Confirm a fresh proposal. Compare the operation receipt, current version and served content. On a lost response, check operation status before any retry. Keep credentials and private account details out of evidence.
5. Compare a traffic summary with known test responses. Check the skipped count for malformed records. Ensure the client stops on older servers without invoking a raw log tool.
6. Preview a domain attachment. Verify no request is filed until confirmation, and that denying publishing blocks it. Check the pending request and verify attachment only after a separate owner decision.
