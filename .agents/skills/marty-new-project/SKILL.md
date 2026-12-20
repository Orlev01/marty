---
name: marty-new-project
description: Create a project in a workspace, usable immediately with defaults, then capture its first tasks
---

Create a project and get it moving. A project is active the moment it exists, with defaults for everything; nothing has to be filled in first. Run: `/marty-new-project {name}` (or `/marty-new-project {workspace}/{name}`).

## Arguments

The text after the command is the project name, optionally prefixed with a workspace slug and `/`. If there's none, ask for a name.

## Protocol

### 1. Resolve the workspace

Run `python3 tools/tasks.py projects`.
- No workspace yet: create one first by following `/marty-new-workspace` steps 1–3 (one question: where does this work happen?), then continue here.
- One workspace: use it.
- Several: use the one the conversation is about. If that's unclear, ask which.

If a project with this slug already exists in that workspace, stop and say so. Never overwrite.

### 2. Create it

```
python3 tools/scaffold.py project {ws} {slug} --name "{Name}" [--goal "{goal}"] [--target {date}]
```

The slug is the name lower-cased with hyphens. Pass `--goal` / `--target` only if [client] already said them. The script picks a unique task-ID key (e.g. `WEB`) and prints the files it made. The project starts `status: active`, `health: on track`, `owner: me`, `started: today`, `target: none`. In a team workspace (one with a `team.md`) it starts with `lead: {[client]'s handle}` instead of `owner: me`, and [client]'s tasks go in its `tasks/{handle}.md`; run `python3 tools/team.py sync {ws}` once it's set up, so teammates see it.

### 3. Fill what's known, one question at a time, all skippable

(In a team workspace, [client] is the new project's lead, so these are theirs to set.)

1. **Goal**: "In one sentence, what does this project deliver?" Write it to `## Goal` in `project.md`. Skipped: leave the prompt; `/marty-review` asks again (at most once a month).
2. **First tasks**: "What's the next thing that has to happen, and anything else already on the list?" Capture everything with defaults in one batch into this project (`add-batch --to {ws}/{slug} --file workspaces/.batch.json`; see `core/tasks.md`), then show the lines.
3. **Dates**: only if a deadline or milestones came up. Write `target:` and rows in the `## Milestones` table (`M1`, `M2`… with target and `planned`). Don't invent milestones. Then offer to tag the tasks that deliver each one (`tasks.py set ID ms=M1`).
4. **Material elsewhere (optional, ask once)**: "Is there material for this somewhere else, like a code repo, a data folder, docs, or a link (a claude.ai document, a Figma file)?" Register each folder or link the way `/marty-sources` adds one (a folder: path, what it holds, use-when topics, watch or not; a link: address, name, what, use-when). Documents handed over (a brief, a plan, a handoff from another agent) are filed in `evidence/` (`core/project-structure.md`, Sources and evidence). Each source only takes a line. Before asking about anything a registered folder might answer, look there first (`python3 tools/sources.py peek <name>`).
5. **Coaching check (offer once)**: "Want to pressure-test it now: what would make you stop, and what's in it for you?" On yes, run `skills/inner/commitment-framing.md`: success criteria go to `## Success Criteria`, kill criteria and payoff under `## Coaching Check`. On no, leave them blank. It's optional.

### 4. Hand back

```
Project created: {Name}  ({ws}/{slug}, key {KEY}, active)
Goal: {goal or "not set yet"}
Tasks: {N added: IDs}
Next milestone: {or "none yet"}
Still open: {the unfilled sections worth filling, e.g. Success Criteria, Stakeholders, Sources}
```

Mention once that sources (a Slack channel, a Notion page, a repo) can go in `sources/registry.md` for `/marty-reconcile` to pull. Don't push.

## What this does NOT do

- Wait for a goal, success criteria, or kill criteria before the project is usable.
- Invent goals, milestones, stakeholders, or tasks [client] didn't state.
- Create people files. People are added when they matter, via `/marty-process-transcript` or `scaffold.py person`.
- Touch any other project's files. Closing a project is `/marty-close-project`.
