# Releasing

A release is a `vX.Y.Z` tag on `main`. CI publishes the Claude plugin and builds the ChatGPT package. A person finishes the ChatGPT side in OpenAI's dashboard.

First, the one-time setup. Nothing below needs repeating after it.

## One-time setup

### Owner facts for ChatGPT

`chatgpt/listing.json` holds two `REPLACE …` placeholders: `developerName` and `category` (which must match the signed-in OpenAI dashboard). The builder refuses placeholders, so the release's `chatgpt` job fails until they are filled. The Claude release is not affected. Fill them in a pull request with verified, public facts only. [chatgpt/README.md](../chatgpt/README.md) lists the limits and the remaining owner-only blockers (developer identity, domain verification, reviewer account).

### Claude directory: connector and plugin bundle

Anthropic asks for a remote server to be submitted as an **MCP connector**, and recommends a **plugin bundle** pointing at the same URL as well. Both go through https://claude.ai/directory/manage, which needs a paid plan, an Owner on Team or Enterprise.

1. **Connector:** Submit new → *MCP connector* → `https://agents.rapadura.net/mcp/pages`. Work through the ten steps with [claude/submission.md](../claude/submission.md), and run the reviewer cases in [claude/review-cases.md](../claude/review-cases.md).
2. **Plugin bundle:** Submit new → *Plugin bundle*:
   - Repository: `rtio/rapadura-directory`
   - Plugin path: `claude/plugin`
   - Branch: `release`
   - Turn on the GitHub push webhook if the portal offers it. Otherwise the directory checks on a schedule, and "Check for new commits" forces a check.

   The `release` branch first exists after the first release (below). Make that release before submitting, or point the first submission at `main` and switch it to `release` afterwards.
3. The plugin's icon becomes the listing icon only the first time the plugin is saved or submitted. Changing `icon.png` later does not change the listing.

Reviewer credentials go into the portal only, never into this repository.

### OpenAI Plugins directory

1. Verify a developer identity under Organization settings, and verify the publisher domain (`/.well-known/openai-apps-challenge` on the website).
2. The first package goes in with Upload new or existing plugin. Every later version goes in with Upload plugin to make changes, on the same plugin.
3. Enter reviewer access in the portal's Review details drawer.

## Every release

0. **Check the server ships what the listing says.** The listings describe the in-chat views, and the live contract check does not read view metadata or resources. Until the gateway serving `/mcp/pages` runs rapadura#759, #761 and #762 (the publish card, the page card, the pages view), do not release a listing that mentions them. Once it does, U-01 to U-06 of the review cases must pass against it before you tag. A failing case stops the release until it passes.

   U-02 is the one case production cannot set up: a held or a failed operation needs fault injection or a database edit there ([release-evidence/chatgpt.md](../release-evidence/chatgpt.md)), and neither is allowed for a release. Its gate is rapadura's automated coverage of the same deployed revision: `TestPagesMCPOperationStates` (the real `/mcp/pages` server's held and failed results) and `frontend/src/mcp-apps/PublishProgress.test.tsx` (the publish card on each). Both must be green on that revision. Run U-02 live as well only when the test account already has a held or a failed operation.
1. **Bump the version** in both packages, in one pull request:
   - `chatgpt/plugin.template.json` → `"version"`
   - `claude/plugin/.claude-plugin/plugin.json` → `"version"`

   `tests/consistency_test.py` fails if they differ. Claude Code users upgrade only when this version changes.
2. **Merge** the pull request once CI is green.
3. **Tag the merged commit** on `main`:
   ```bash
   git switch main && git pull --ff-only
   git tag v0.1.1 && git push origin v0.1.1
   ```
4. **Watch `release.yml`.** It runs four jobs:

   | Job | What it does | Refuses when |
   |---|---|---|
   | `verify` | Tests, plugin validation, live contract | The tag is not on `main`, or it does not match both versions |
   | `claude` | Fast-forwards `release` to the tag. The Claude directory picks it up. | `release` has commits the tag lacks: it never moves backwards or over a hand-made change |
   | `github-release` | Creates the GitHub Release, with the icon and the Claude field map attached | |
   | `chatgpt` | Builds `rapadura-chatgpt-vX.Y.Z.zip` strictly and attaches it | A placeholder is left in `listing.json` |

5. **Finish ChatGPT by hand.** Download the ZIP from the GitHub Release. At https://platform.openai.com/plugins choose the Rapadura plugin, then Upload plugin to make changes. Fix any findings the upload checks report, then Submit for review, and Publish once it is approved. Only one review can be open per plugin.
6. **Check the Claude directory** picked up the commit. Its review applies to plugin changes.

## When something fails

| Symptom | Meaning | Do |
|---|---|---|
| `contract broken: …` in CI or `verify` | The gateway no longer serves what the listings assume | Find the gateway change in rtio/rapadura. Either revert it there, or change the listings here and release. |
| `contract check failed: …` (exit 2) | The gateway or a discovery document could not be read | Check whether production is up. Rerun. |
| `tag vX does not match …` | A version was not bumped, or the tag is wrong | Delete the tag (`git push origin :refs/tags/vX`), fix the versions in a pull request, tag again |
| `release has commits that vX lacks` | Someone moved `release` by hand | Find out why. Never force it from CI. |
| `placeholder value is not allowed for …` | An owner fact is missing from `listing.json` | Fill it in a pull request and release the next version. Rerunning the job would rebuild the tagged commit, placeholder and all. |
| `claude plugin validate` fails | The plugin breaks a directory rule (icon, license, privacy URL, README, …) | Run it locally and follow its "Fix:" lines |
