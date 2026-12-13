# Releasing

A release is a `vX.Y.Z` tag on `main`. CI publishes the Claude plugin and builds the ChatGPT package. A person finishes the ChatGPT side in OpenAI's dashboard.

First, the one-time setup. Nothing below needs repeating after it.

## One-time setup

### Owner facts for ChatGPT

`chatgpt/listing.json` is populated with verified public listing facts (`developerName` and `category` from the OpenAI dashboard), and both CI and releases run `chatgpt/build.py` strictly without placeholders. Never add credentials, reviewer instructions, or unverified claims to `listing.json`. [chatgpt/README.md](../chatgpt/README.md) lists the schema limits and the remaining OpenAI dashboard blockers (portal upload scan, domain verification, reviewer account).

### Claude directory: connector and plugin bundle

Anthropic asks for a remote server to be submitted as an **MCP connector**, and recommends a **plugin bundle** pointing at the same URL as well. Both go through https://claude.ai/directory/manage, which needs a paid plan, an Owner on Team or Enterprise.

1. **Connector:** Submit new → *MCP connector* → `https://agents.rapadura.net/mcp/pages`. Work through the **seven-step** flow (`Source`, `Content`, `Listing`, `Test & launch`, `Data handling`, `Compliance`, `Review and submit`) with [claude/submission.md](../claude/submission.md), and run the reviewer cases in [claude/review-cases.md](../claude/review-cases.md).
   - **Form-managed, not git-tracked:** `/directory/manage/rapadura/edit` is edited directly in the portal and does **not** sync from git. Updating listing copy, icon, or docs/legal URLs is manual in the portal; an MCP URL or OAuth scope change requires a **gateway deploy + portal edit**; and updating the directory's stored snapshot of tools or descriptions requires a manual re-sync in the portal.
   - **Favicon white-corner pitfall:** Domain favicon auto-fetchers (such as Google `s2/favicons`) can rasterize rounded SVGs with opaque white corners on dark UIs. In Step 3 (**Listing**), choose **Add custom icon URL**, set `https://rapadura.net/_landing/favicon.svg`, and verify it with **Check icon**.
2. **Plugin bundle:** Submit new → *Plugin bundle*:
   - Repository: `rtio/rapadura-directory`
   - Plugin path: `claude/plugin`
   - Branch: `release`
   - Turn on the GitHub push webhook if the portal offers it. Otherwise Claude checks `release` automatically (~every 6h), and **Check for new commits** forces an immediate check. Set **Auto-publish: Yes** so later `vX.Y.Z` tags that pass checks can publish or enter Anthropic review automatically.

   The `release` branch first exists after the first release (below). Make that release before submitting, or point the first submission at `main` and switch it to `release` afterwards.
   - **First version publish step:** After the first security scan passes, v1 stops in **Needs you** until you click **Request publishing** in the portal to enter Anthropic's review queue. Thereafter, automatic pickup on `release` handles new tags.
   - **Locked listing icon:** Claude locks the plugin's listing icon after the first submit. Changing `icon.png` later does not change the directory listing's icon.
   - **Plugin metadata and Data handling:** `claude/plugin/.claude-plugin/plugin.json` includes `documentationUrl`, `privacyPolicyUrl`, `supportUrl`, and `icon`, passing `claude plugin validate --profile directory --strict` (benign `"No action needed"` info notices for those keys in the portal are expected). Plugin bundle **Data handling** asks four plugin-specific questions (personal data handling, whether skills send data elsewhere, retention period, and under-18 targeting), which must match `https://rapadura.net/privacy`.

Reviewer credentials go into the portal only, never into this repository.

### OpenAI Plugins directory

1. Verify a developer identity under Organization settings on the Rapadura-owned organization (never a third-party or employer organization).
2. Configure the live publisher-domain challenge token in the gateway deployment configuration (via `RAPADURA_OPENAI_APPS_CHALLENGE` in `rtio/rapadura`, which serves `text/plain` at `https://agents.rapadura.net/.well-known/openai-apps-challenge` when set and `404` when unset — never commit the token to this repo). Verify it returns HTTP `200` with the exact token before clicking **Verify Domain**.
3. Upload `rapadura-chatgpt-vX.Y.Z.zip` from the GitHub Release using **Upload new or existing plugin** on the first submission, and **Upload plugin to make changes** / **Upload new version** on later versions. OpenAI's live importer requires explicit `authorizationUrl` and `tokenUrl` (paired here with `registrationUrl`, `resource`, `baseScopes: ["pages"]`, and `defaultScopes: []`) inside `mcpServers.rapadura.extensions["com.openai"].auth`, which `chatgpt/build.py` derives from `gatewayURL`.
4. Under **MCPs → `rapadura`**, click **Verify Domain** and **Connect** so OpenAI discovers all 7 tools and MCP App views.
5. Enter dedicated non-MFA reviewer credentials (a demo/test account containing synthetic sample data only) and a demo walkthrough video URL in the portal's **Review details** drawer before clicking **Submit for review**.

## Every release

0. **Check the server ships what the listing says.** The listings describe the in-chat views, and the live contract check does not read view metadata or resources. Until the gateway serving `/mcp/pages` runs rapadura#759, #761 and #762 (the publish card, the page card, the pages view), do not release a listing that mentions them. Once it does, U-01 to U-06 of the review cases must pass against it before you tag. A failing case stops the release until it passes.

   U-02 is the one case production cannot set up: a held or a failed operation needs fault injection or a database edit there ([release-evidence/chatgpt.md](../release-evidence/chatgpt.md)), and neither is allowed for a release. Its gate is rapadura's automated coverage of the same deployed revision: `TestPagesMCPOperationStates` (the real `/mcp/pages` server's held and failed results) and `frontend/src/mcp-apps/PublishProgress.test.tsx` (the publish card on each). Both must be green on that revision. Run U-02 live as well only when the test account already has a held or a failed operation.
1. **Bump the version** across the canonical catalog and manual package templates in one pull request:
   - `catalog/brand.json` → `"version"`
   - `chatgpt/plugin.template.json` → `"version"`
   - `claude/plugin/.claude-plugin/plugin.json` → `"version"`
   - Run `python3 tools/generate.py` so every generated platform manifest, MCP Registry `server.*.json`, skill metadata, and [compatibility-matrix.md](compatibility-matrix.md) updates together, then verify `python3 tools/validate.py`.

   `tests/consistency_test.py` and `tools/generate.py --check` fail if any version differs. Claude Code and native plugin clients upgrade only when this version changes.
2. **Merge** the pull request once all GitHub Actions CI checks pass and code review (including CodeRabbit) approves.
3. **Tag the merged commit** on `main`:
   ```bash
   git switch main && git pull --ff-only
   git tag v0.1.1 && git push origin v0.1.1
   ```
4. **Watch `release.yml`.** It runs five jobs. After the tag and version checks, `verify` runs catalog validation, tests, Claude validation and live discovery in parallel. All four checks must pass before publication.

   | Job | What it does | Refuses when |
   |---|---|---|
   | `verify` | Catalog/icon drift checks, schema validator, all unit tests, Claude plugin validation, multi-service live contract | The tag is not on `main`, or versions differ across `catalog/brand.json`, `chatgpt`, and `claude` |
   | `claude` | Fast-forwards `release` to the tag. The Claude directory picks it up. | `release` has commits the tag lacks: it never moves backwards or over a hand-made change |
   | `github-release` | Creates the GitHub Release, with the icon and the Claude field map attached | |
   | `chatgpt` | Builds `rapadura-chatgpt-vX.Y.Z.zip` strictly and attaches it | A placeholder is left in `listing.json` |
   | `platform-packages` | Builds deterministic Gemini, Antigravity, Cursor, Copilot, and M365 Copilot archives + MCP Registry `server.*.json` and attaches them to the release | Drift or packaging errors |

   If one upload fails, rerun only the failed job so the release and the other upload stay intact. For a partial upload, check which assets already exist before retrying.

5. **Finish ChatGPT by hand (owner action).** Download `rapadura-chatgpt-vX.Y.Z.zip` from the GitHub Release. At https://platform.openai.com/plugins choose the Rapadura plugin, then **Upload plugin to make changes** / **Upload new version**. Fix any findings the upload checks report, then **Submit for review**, and **Publish** once it is approved. Only one review can be open per plugin. (Changing the MCP URL of an existing OpenAI listing also requires OpenAI support.)
6. **Check both Claude listings:**
   - **Plugin bundle:** Confirm Claude picked up the fast-forwarded `origin/release` commit (~every 6h, or click **Check for new commits**). With `Auto-publish: Yes`, later versions that pass checks publish or enter Anthropic review automatically (remember the listing icon stays locked from the first submit).
   - **MCP connector:** `/directory/manage/rapadura/edit` is form-managed, not git-tracked. If listing copy, icon, legal URLs, MCP URL, or OAuth scope changed, apply the edit in the portal manually (and see [After gateway-only tool changes](#after-gateway-only-tool-changes) below when tool schemas or descriptions change).
7. **Other marketplaces (explicit owner approval required — never auto-submitted):**
   - **Claude Code / Codex / Copilot CLI Git marketplaces:** Update automatically on merge/tag on `main`.
   - **Official MCP Registry (`registry.modelcontextprotocol.io`):** Run `mcp-publisher publish platforms/mcp-registry/server.mcp.json` and `server.pages.json` when approved ([mcp-registry/submission.md](../platforms/mcp-registry/submission.md)).
   - **Grok (`xai-org/plugin-marketplace`):** Update SHA in [`platforms/grok/xai-marketplace-entry.json`](../platforms/grok/xai-marketplace-entry.json) to the tagged `main` 40-char commit SHA and open PR when approved ([grok/submission.md](../platforms/grok/submission.md)).
   - **Cursor / Meta Muse / M365 Copilot / Gemini / GitHub Copilot / ClawHub:** Follow each platform's `submission.md` only when approved by the owner.

## After gateway-only tool changes

When a gateway deploy in `rtio/rapadura` changes only tool schemas, annotations, or descriptions (without changing listing metadata, screenshots, MCP URL, or OAuth scope), **no `vX.Y.Z` release is needed here**:

- **Claude MCP connector:** Re-sync tools manually in `/directory/manage/rapadura/edit` so the directory's stored snapshot of tools and descriptions stays current (live Claude sessions already read updated tools on connect).
- **Claude Plugin bundle & OpenAI Plugins:** Live clients discover tools on connect, and OpenAI's continuous/daily scan picks up tool and view updates automatically (new tools wait for OpenAI approval).

## When something fails

| Symptom | Meaning | Do |
|---|---|---|
| `contract broken: …` in CI or `verify` | The gateway no longer serves what the listings assume | Find the gateway change in rtio/rapadura. Either revert it there, or change the listings here and release. |
| `contract check failed: …` (exit 2) | The gateway or a discovery document could not be read | Check whether production is up. Rerun. |
| `tag vX does not match …` | A version was not bumped, or the tag is wrong | Delete the tag (`git push origin :refs/tags/vX`), fix the versions in a pull request, tag again |
| `release has commits that vX lacks` | Someone moved `release` by hand | Find out why. Never force it from CI. |
| `placeholder value is not allowed for …` | An owner fact is missing from `listing.json` | Fill it in a pull request and release the next version. Rerunning the job would rebuild the tagged commit, placeholder and all. |
| `claude plugin validate` fails | The plugin breaks a directory rule (icon, license, privacy URL, README, …) | Run it locally and follow its "Fix:" lines |

---

Onboarding a new assistant directory (Grokbot, Muse, Antigravity, or others)? See [adding-a-directory.md](adding-a-directory.md).
