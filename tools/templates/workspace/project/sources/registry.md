# Sources — {Name}

Everything outside this project folder that Marty draws context from. One line per source: `key: value` pairs separated by commas (commas inside a value are fine).

- **Connected apps** (`slack` / `notion` / `gdoc` / `github` / `linear` / `jira`): an **id/link**, a **lookback** window (how far back each pull reads), and **look-for** guidance. `/marty-reconcile` pulls them; watermarks live in `state.md`, the latest snapshot per source in `pulled/`.
- **Local folders** (`folder`): any directory on this machine (a code repo, a data dump, a research folder). Give its **path**, **what** is in it, and **use-when** (the topics that should send Marty there). Marty looks there on demand when the conversation touches those topics. `watch: yes` also makes `/marty-reconcile` report new and changed files. Add one with `/marty-sources` or `python3 tools/sources.py add`.
- **Links** (`link`): a web address Marty can open but never pulls (a claude.ai document or artifact, a Figma file, a page). Give its **url**, a short **name**, **what** it is, and **use-when**. Marty opens it when the conversation touches those topics, with whatever tool can read it, and says so when none can. Add one with `/marty-sources` or `python3 tools/sources.py add --url`.

## Slack
- type: slack, id: {channel-id}, name: {#channel}, lookback: 7d, look-for: {what matters here}

## Notion
- type: notion, id: {page-or-db-id}, name: {title}, lookback: 14d, look-for: {what matters here}

## Google Docs
- type: gdoc, id: {doc-id}, name: {title}, lookback: 14d, look-for: {what matters here}

## Local folders
- type: folder, path: {~/path/to/folder}, name: {short name}, what: {what's in it}, use-when: {topics or trigger words}, watch: no

## Links
- type: link, url: {https://…}, name: {short name}, what: {what it is}, use-when: {topics or trigger words}
