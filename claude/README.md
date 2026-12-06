# Claude

Rapadura reaches Claude in two ways, both pointing at `https://agents.rapadura.net/mcp/pages`:

- **The plugin**, in [`plugin/`](plugin/): a Claude plugin with one remote `http` MCP server. It is listed in this repository's Claude Code marketplace (installable today) and, once submitted, in the Claude directory as a plugin bundle that tracks the `release` branch. [plugin/README.md](plugin/README.md) is the member-facing page.
- **The connector**: a portal submission of the server URL itself. It ships no files from here. [submission.md](submission.md) maps every portal field, and [review-cases.md](review-cases.md) holds the reviewer prompts for PRD cases T-01 to T-15. Those prompts are not test results.

Member help: the [Claude guide](https://github.com/rtio/rapadura-docs/blob/main/docs/en/claude.md) and the [shared page guide](https://github.com/rtio/rapadura-docs/blob/main/docs/en/assistant-pages.md).

Publishing, the one-time portal setup and the review steps are in [docs/releasing.md](../docs/releasing.md).

Nothing here records an actual submission, review, publication, Community listing, or Verified status. Never store reviewer credentials or private account details in these files.
