# Rapadura for Claude

Publish and find your public static pages on [Rapadura Network](https://rapadura.net) from Claude.

The plugin connects Claude to Rapadura's pages server at `https://agents.rapadura.net/mcp/pages`. It has no code of its own: the tools come from the server, so they are always the current ones.

## Who can use it

You need an approved Rapadura account with active membership in the `PHPcomRapadura` GitHub organization. If you don't have access, write to [r@rapadura.net](mailto:r@rapadura.net).

## Install

In Claude Code:

```
/plugin install rapadura --marketplace rtio/rapadura-directory
```

Or from a terminal:

```bash
claude plugin marketplace add rtio/rapadura-directory
claude plugin install rapadura@rapadura
```

The first time a tool runs, Claude opens Rapadura's sign-in page. Approve the request with your GitHub account. You can also start sign-in yourself with `/mcp`. Claude only gets the `pages` permission: it can see and publish your own static pages and nothing else on your account.

## What you can ask

- "List my Rapadura pages."
- "Publish this HTML as a new Rapadura page called `my-talk`."
- "Replace the files of my page `my-talk` with these and tell me when the new version is live."

| Tool | What it does |
|---|---|
| `publishing_options` | Your zones, your limits and how many site slots you use |
| `reserve_page` | Reserves a hostname for a new page. A reservation takes a site slot right away, even before anything is published. |
| `publish_page` | Replaces every file of a page with a new version |
| `get_publish_status`, `list_publish_operations` | Follow a publish until it is live, failed or held |
| `list_pages`, `get_page` | Your published pages and their live versions |

In Claude on the web and desktop, the answers also show cards inside the chat: a publish followed until it is live, failed or held, a page with an **Open page** button, and your pages with your site slots and storage. The cards only show your own data and never open a page inside the chat. Claude Code shows the same answers as text.

Publishing replaces the whole page, and Claude asks before each write unless you allowed the tool for good. Rapadura keeps the earlier versions of each page.

## Privacy and terms

- [Privacy policy](https://rapadura.net/privacy)
- [Terms of service](https://rapadura.net/terms)
- Support: [r@rapadura.net](mailto:r@rapadura.net)
