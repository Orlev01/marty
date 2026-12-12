# Sources — {Name}

> **Setup:** The data sources Marty checks on demand for this workspace as a whole: your DMs, your
> calendar, anything that spans its projects. Replace the examples with your own, or delete them.
> Project-specific sources (a project channel, its tracker, its docs) go in that project's
> `sources/registry.md`, which `/marty-reconcile` pulls.

Not every source is checked every session; Marty prioritises by recency and relevance. If a source is unavailable or a connector's auth fails, Marty notes it and moves on.

## Slack (example)

- channel-id: {DM or channel id}, name: {person} DM, priority: high, look-for: {what matters in this relationship}

## Calendar (example)

- calendar: primary ({your email}), priority: high, look-for: meetings needing prep, key-stakeholder meetings, conflicts (checked inline at session start)

## Local folders (example)

Folders on this machine that matter across this workspace's projects (shared docs, brand assets, an exports folder). A folder for one project belongs in that project's `sources/registry.md` instead.

- type: folder, path: {~/path/to/folder}, name: {short name}, what: {what's in it}, use-when: {topics that should send Marty there}, watch: no

## How Marty Uses This

**Slack DMs and channels** listed here are read on demand: when you ask, when `/marty-prep` needs a relationship's latest context, or when a session turns to that person.

**Calendar** is checked inline at session start (see `core/session-start.md`) and by `/marty-prep`.

**Other sources** (Notion, Linear, Google Drive) are fetched when the session needs them, not automatically.

**Local folders** are read on demand: when the conversation touches a folder's `use-when` topics, Marty runs `python3 tools/sources.py peek <name>` for the layout, then reads only the files that bear on the question, and says which folder it used.

> No connectors set up? Delete the examples and keep the headers. Marty skips source checks and
> works from what you tell it.
