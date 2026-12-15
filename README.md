# rapadura-directory

Rapadura's multi-platform monorepo for AI agent directories, plugins, MCP connectors, and Agent Skills.

Rapadura members publish and manage their static hotsites on [Rapadura Network](https://rapadura.net) across every major AI agent environment—including **ChatGPT, Claude, Cursor, Codex, Grok, Gemini, Antigravity, GitHub Copilot, VS Code, Microsoft 365 Copilot, Claude Duet, OpenAI Dots, Meta Muse, Official MCP Registry**, and universal MCP/Agent Skills clients.

Every platform points at Rapadura's hosted gateway ([rtio/rapadura](https://github.com/rtio/rapadura), private) with zero duplicated server code:

- `https://agents.rapadura.net/mcp/pages` — chat-scoped `pages` service (`7` tools + `ui://rapadura/*` MCP App cards) for consumer directories
- `https://agents.rapadura.net/mcp` — full member `mcp` service (`33` site and app tools) for IDEs, CLIs, and coding agents

**Hosting preview** — [Inspect versions, traffic and domains](preview/hosting/README.md) with a separately authorized Hosting connection. Choose Recovery to request a domain or roll back a static site. The existing Pages connector keeps its seven tools.

**Compatibility & readiness:** See the full generated [Compatibility Matrix](docs/compatibility-matrix.md) and [Unsupported Platforms](docs/unsupported-platforms.md). Official MCP Registry (`v0.1.5`, feeding VS Code & GitHub MCP Registry), ClawHub (`v0.1.5`), Glama.ai, and Gemini CLI Extensions Gallery are **live**; ChatGPT/OpenAI Plugins, Claude Directory, Meta Muse, Cursor, Grok (`xai-org/plugin-marketplace#2516`), and Cline MCP Marketplace (`cline/mcp-marketplace#4605`) are **submitted / in review**; GitHub Copilot CLI (`v0.1.6`, fixing `/mcp/pages` bundling and adding three local-workspace workflow skills after `github/awesome-copilot#6887` closed on `2026-12-10`) is **prepared for resubmission**; Microsoft 365 Copilot supports sideloading in eligible tenants (with Entra/Teams `OAuthPluginVault` and Teams App ID), while Copilot Store publishing remains gated on a company/commercial Microsoft Partner Center account; additional expansion targets across public registries, coding agents, workflow ecosystems, and enterprise/consumer platforms are tracked as `Planned` in [docs/compatibility-matrix.md](docs/compatibility-matrix.md).

## Use it now

Install directly from this public repository without waiting for external store reviews:

- **Claude Code marketplace:**
  ```bash
  claude plugin marketplace add rtio/rapadura-directory
  claude plugin install rapadura@rapadura        # /mcp/pages
  claude plugin install rapadura-sites@rapadura  # /mcp (full hotsite + domain tools)
  ```
- **OpenAI Codex marketplace:**
  ```bash
  codex plugin marketplace add rtio/rapadura-directory
  codex plugin add rapadura@rapadura
  ```
- **GitHub Copilot CLI marketplace:**
  ```bash
  copilot plugin marketplace add rtio/rapadura-directory
  copilot plugin install rapadura@rapadura
  ```
- **Google Antigravity:**
  ```bash
  agy plugin install ./platforms/antigravity/rapadura
  ```
- **ClawHub (`@rtio`):**
  ```bash
  clawhub install rapadura-sites
  clawhub install rapadura-pages
  ```
- **Gemini CLI:**
  ```bash
  gemini extensions install https://github.com/rtio/rapadura-directory --ref v0.1.5
  ```
- **Agent Skills (`agentskills.io`):**
  ```bash
  npx skills add rtio/rapadura-directory
  ```
- **Official MCP Registry (`registry.modelcontextprotocol.io`):** `net.rapadura/mcp` & `net.rapadura/pages` (`v0.1.5`, also indexed in VS Code `@type:mcp` and GitHub MCP Registry).
- **One-click IDE installs & universal client configs:** See [Cursor deeplinks](platforms/cursor/deeplinks.md), [VS Code deeplinks](platforms/copilot/deeplinks.md), [Gemini CLI](platforms/gemini/submission.md), [Grok](platforms/grok/submission.md), [Muse](platforms/muse/submission.md), and [Universal MCP clients](platforms/clients/README.md).

You need an approved Rapadura account with active `PHPcomRapadura` GitHub membership (request access via [r@rapadura.net](mailto:r@rapadura.net)). See [claude/plugin/README.md](claude/plugin/README.md).

## Where it is published

| Channel | What is listed | How an update gets there | CI does | A person does |
|---|---|---|---|---|
| **Claude Code marketplace** (this repo) | `claude/plugin/` | Merge to `main`. Installed copies upgrade when `version` changes. | Validates the plugin and the marketplace on every change | Nothing |
| **Claude directory, plugin bundle** | `claude/plugin/` from this public repo | Tagging `vX.Y.Z` fast-forwards `origin/release`. Claude checks `release` automatically (~every 6h); with `Auto-publish: Yes`, later versions that pass checks publish or enter review automatically. *(Icon locks on first submit.)* | Fast-forwards `origin/release` on every `vX.Y.Z` tag | First submit + **Request publishing** on v1; Anthropic's review |
| **Claude directory, MCP connector** | the server URL | **Manual in portal.** `/directory/manage/rapadura/edit` is form-managed, not git-tracked. MCP URL or OAuth scope changes need gateway deploy + portal edit. | Checks the server's contract daily | First submission ([claude/submission.md](claude/submission.md)) + manual portal edits |
| **OpenAI Plugins directory** (ChatGPT and Codex) | the ZIP from `chatgpt/` | **Manual upload.** Download the ZIP from the GitHub Release, then **Upload new version → Submit for review → Publish** in the dashboard. | Builds the ZIP and attaches it to the GitHub Release | Upload, domain/MCP verify, submit, publish |
| **Official MCP Registry** (`registry.modelcontextprotocol.io`) | `net.rapadura/mcp`, `net.rapadura/pages` | **Live (`v0.1.5`).** Published via `mcp-publisher` DNS Ed25519 key (`rapadura.net`); feeds VS Code `@type:mcp` & GitHub MCP Registry. | Validates `server.*.json` parity & live contract daily | Run `mcp-publisher publish` on releases |
| **ClawHub** (`clawhub.ai`) | `@rtio/rapadura-sites`, `@rtio/rapadura-pages` | **Live (`v0.1.5`).** Published via `clawhub skill publish`. | Validates `skills/` & frontmatter on every PR | Publish new skill versions (`clawhub login`) |
| **Gemini CLI Extensions Gallery** (`geminicli.com`) | Root `gemini-extension.json` & `platforms/gemini/rapadura/` | **Live & indexed.** Auto-indexed via `gemini-cli-extension` repo topic (`gemini extensions install https://github.com/rtio/rapadura-directory --ref v0.1.5`; standalone tarball `rapadura-gemini-v0.1.5.tar.gz` attached on releases). | Validates extension manifest & builds tarball on tags | Tag `vX.Y.Z` release |
| **Glama.ai** (`glama.ai`) | `net.rapadura/mcp`, `net.rapadura/pages` | **Live.** Auto-indexed from Official MCP Registry / remote endpoints. | Checks `/mcp` & `/mcp/pages` discovery contract daily | Nothing (updates automatically) |
| **Meta Muse** (`platform.muse.ai`) | Hosted `/mcp/pages` connector (`bdf8ca7e-4728-4e79-bba3-6305176dfc30`) | **Submitted / In review.** Host verified (`/.well-known/muse-challenge/{token}`) with OAuth DCR (`pages` scope). | Validates `/mcp/pages` contract daily | Portal configuration & test users ([platforms/muse/submission.md](platforms/muse/submission.md)) |
| **Cursor Marketplace** (`cursor.com/marketplace/publish`) | `platforms/cursor/rapadura/` & publisher handle `rapadura` | **Submitted / In review.** Publisher application submitted `2026-12-09`; awaiting Cursor security/privacy review. | Validates Cursor plugin manifest & deeplinks | Submit/update via [platforms/cursor/submission.md](platforms/cursor/submission.md) |
| **Community PR/Issue Marketplaces** (`xai-org/plugin-marketplace`, `github/awesome-copilot`, `cline/mcp-marketplace`) | Native plugin / MCP marketplace entries | **Submitted / Prepared.** Tracked in `xai-org/plugin-marketplace#2516` and `cline/mcp-marketplace#4605`; `github/awesome-copilot#6887` (`v0.1.5`) closed and prepared for `v0.1.6` resubmission. | Validates plugin packages & generated JSON | Bump/reopen upstream submissions after tags |

Tool and view changes ship with the gateway: ChatGPT and Claude read tools and views live when they connect, and OpenAI rescans the server continuously/daily (new tools wait for OpenAI approval, while Claude's connector snapshot refreshes only on manual portal re-sync). A release here is for what the listings themselves say: name, copy, icon, URLs, scope, version.

[docs/compatibility-matrix.md](docs/compatibility-matrix.md) tracks every supported, prepared, gated, and unsupported platform; [docs/how-it-works.md](docs/how-it-works.md) explains the single-source catalog architecture and per-channel sync matrix; [docs/releasing.md](docs/releasing.md) covers portal setup and releases; and [docs/adding-a-directory.md](docs/adding-a-directory.md) documents adding new Rapadura services or onboarding new platforms.

## Layout

| Path | What it is |
|---|---|
| `catalog/` | Single source of truth: `brand.json`, `services.json` (`/mcp/pages`, `/mcp`), and `platforms.json` |
| `skills/`, `.agents/skills/` | Canonical `agentskills.io` workflows (`rapadura-pages`, `rapadura-sites`, plus static-site deploy, redirects/domains, and rollback workflow skills) synced across plugins |
| `tools/` | Stdlib generators (`build_icons.py`, `generate.py`), adapters (`tools/adapters/`), strict `validate.py`, and deterministic `build_packages.py` |
| `platforms/` | Generated native bundles, configs, deeplinks, and submission kits (`antigravity`, `claude-code`, `clients`, `codex`, `copilot`, `cursor`, `dots`, `duet`, `gemini`, `grok`, `m365-copilot`, `mcp-registry`, `muse`) |
| `claude/plugin/`, `.claude-plugin/` | Claude Directory plugin bundle + Claude Code multi-plugin marketplace |
| `claude/submission.md`, `claude/review-cases.md` | Claude connector portal field map and reviewer cases |
| `chatgpt/` | ChatGPT/OpenAI Plugins deterministic ZIP builder (`build.py`) & listing config |
| `.cursor-plugin/`, `.grok-plugin/`, `.agents/plugins/`, `.github/plugin/` | Native marketplace catalogs for Cursor, Grok, Codex, and GitHub Copilot CLI |
| `assets/` | Shared icons (`rapadura-icon-1024.png` plus derived 512/192/outline32/SVG) and screenshots |
| `contract/` | Live discovery contract check across all services in `catalog/services.json` |
| `tests/` | Cross-package consistency and screenshot validation tests |
| `docs/` | [compatibility-matrix.md](docs/compatibility-matrix.md), [unsupported-platforms.md](docs/unsupported-platforms.md), [how-it-works.md](docs/how-it-works.md), [releasing.md](docs/releasing.md), [adding-a-directory.md](docs/adding-a-directory.md) |
| `release-evidence/` | Release gates and evidence records from the first submission round |
| `.github/workflows/` | `ci.yml` (every change and daily) and `release.yml` (tags) |

## Working on it

Everything runs cleanly using Python 3's standard library (zero third-party pip packages). Platform CLIs (`claude`, `agy`, `codex`) add native verification.

```bash
python3 tools/build_icons.py --check
python3 tools/generate.py --check
python3 tools/validate.py
python3 -m unittest discover -s chatgpt -p '*_test.py'
python3 -m unittest discover -s contract -p '*_test.py'
python3 -m unittest discover -s tests -p '*_test.py'
python3 -m unittest discover -s tools/tests -p '*_test.py'
python3 contract/check_contract.py                       # live, read-only, no token
claude plugin validate --profile directory --strict claude/plugin
claude plugin validate --strict platforms/claude-code/rapadura-sites
claude plugin validate --strict .
agy plugin validate --strict platforms/antigravity/rapadura
python3 chatgpt/build.py --config chatgpt/listing.json --output dist/rapadura-chatgpt.zip
python3 tools/build_packages.py --output-dir dist
```

Changes go through pull requests to `main`; CI runs on each one. Never commit a credential, reviewer account or private evidence. Reviewer access goes into the portals only. This repository is public, and its history started clean (see below).

## History

This repository starts from an import of rtio/rapadura's `integrations/` and `testing/directory-release/` as they were at commit `c19e437`. The earlier history stays in rapadura, which is private, and so does one evidence record that held internal addresses and a member's identity. Links into rapadura (the PRD, the plans, the analysis) and `rtio/rapadura#N` issue references resolve only for people with access to it.

## License

[MIT](LICENSE).
