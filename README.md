# rapadura-directory

Rapadura's listings for the ChatGPT and Claude marketplaces, and the CI that builds and publishes them.

Rapadura members publish and find their static pages on [Rapadura Network](https://rapadura.net) from ChatGPT, Codex and Claude. Every one of those clients talks to the same server, `https://agents.rapadura.net/mcp/pages`, which runs in the gateway ([rtio/rapadura](https://github.com/rtio/rapadura), private). This repository holds no server code. It holds what each marketplace needs in order to list that server: manifests, an icon, listing copy and reviewer cases. It also holds the checks that keep those in step with the server.

## Use it now

In Claude Code, straight from this repository (no directory review needed):

```
/plugin install rapadura --marketplace rtio/rapadura-directory
```

You need an approved Rapadura account. See [claude/plugin/README.md](claude/plugin/README.md).

## Where it is published

| Channel | What is listed | How an update gets there | CI does | A person does |
|---|---|---|---|---|
| **Claude Code marketplace** (this repo) | `claude/plugin/` | Merge to `main`. Installed copies upgrade when `version` changes. | Validates the plugin and the marketplace on every change | Nothing |
| **Claude directory, plugin bundle** | `claude/plugin/` from this public repo | Tagging `vX.Y.Z` fast-forwards `origin/release`. Claude checks `release` automatically (~every 6h); with `Auto-publish: Yes`, later versions that pass checks publish or enter review automatically. *(Icon locks on first submit.)* | Fast-forwards `origin/release` on every `vX.Y.Z` tag | First submit + **Request publishing** on v1; Anthropic's review |
| **Claude directory, MCP connector** | the server URL | **Manual in portal.** `/directory/manage/rapadura/edit` is form-managed, not git-tracked. MCP URL or OAuth scope changes need gateway deploy + portal edit. | Checks the server's contract daily | First submission ([claude/submission.md](claude/submission.md)) + manual portal edits |
| **OpenAI Plugins directory** (ChatGPT and Codex) | the ZIP from `chatgpt/` | **Manual upload.** Download the ZIP from the GitHub Release, then **Upload new version → Submit for review → Publish** in the dashboard. | Builds the ZIP and attaches it to the GitHub Release | Upload, domain/MCP verify, submit, publish |

Tool and view changes ship with the gateway: ChatGPT and Claude read tools and views live when they connect, and OpenAI rescans the server continuously/daily (new tools wait for OpenAI approval, while Claude's connector snapshot refreshes only on manual portal re-sync). A release here is for what the listings themselves say: name, copy, icon, URLs, scope, version.

[docs/how-it-works.md](docs/how-it-works.md) explains the pieces and per-channel sync matrix, [docs/releasing.md](docs/releasing.md) covers portal setup and every release, and [docs/adding-a-directory.md](docs/adding-a-directory.md) documents the end-to-end onboarding process for future players (Grokbot, Muse, Antigravity, and others).

## Layout

| Path | What it is |
|---|---|
| `claude/plugin/` | The Claude plugin: manifest, `.mcp.json` (the remote server), icon, member README |
| `.claude-plugin/marketplace.json` | Makes this repository a Claude Code marketplace |
| `claude/submission.md`, `claude/review-cases.md` | The Claude connector's portal field map and reviewer cases |
| `chatgpt/` | The ChatGPT package: `build.py` (standard-library Python) writes `plugin.json`, `mcp.json` and the logo into a ZIP from `listing.json` and the templates. See [chatgpt/README.md](chatgpt/README.md). |
| `assets/rapadura-icon-1024.png` | The icon. Both packages ship it, and a test keeps the plugin's copy identical. |
| `contract/` | The live check of what the listings assume about the server |
| `tests/` | Checks that the packages agree with each other: gateway, version, privacy policy, scope, icon |
| `docs/` | Architecture & update matrix ([how-it-works.md](docs/how-it-works.md)), release runbook ([releasing.md](docs/releasing.md)), and onboarding guide for new directories ([adding-a-directory.md](docs/adding-a-directory.md)) |
| `release-evidence/` | Release gates and evidence records from the first submission round |
| `.github/workflows/` | `ci.yml` (every change and daily) and `release.yml` (tags) |

## Working on it

Everything runs with Python 3's standard library. Plugin validation needs Claude Code.

```bash
python3 -m unittest discover -s chatgpt -p '*_test.py'
python3 -m unittest discover -s contract -p '*_test.py'
python3 -m unittest discover -s tests -p '*_test.py'
python3 contract/check_contract.py                       # live, read-only, no token
claude plugin validate --profile directory --strict claude/plugin
claude plugin validate --strict .
python3 chatgpt/build.py --config chatgpt/listing.json --output dist/rapadura-chatgpt.zip
```

Changes go through pull requests to `main`; CI runs on each one. Never commit a credential, reviewer account or private evidence. Reviewer access goes into the portals only. This repository is public, and its history started clean (see below).

## History

This repository starts from an import of rtio/rapadura's `integrations/` and `testing/directory-release/` as they were at commit `c19e437`. The earlier history stays in rapadura, which is private, and so does one evidence record that held internal addresses and a member's identity. Links into rapadura (the PRD, the plans, the analysis) and `rtio/rapadura#N` issue references resolve only for people with access to it.

## License

[MIT](LICENSE).
