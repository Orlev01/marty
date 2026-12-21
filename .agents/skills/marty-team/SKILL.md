---
name: marty-team
description: Share a workspace with teammates' Martys — set one up, join one, sync it, and see what a teammate is working on
---

Share a workspace with other people who run Marty (co-founders, a small team), so each person's Marty sees the team's work without anyone being interrupted. Run: `/marty-team` (the current state), `/marty-team setup {ws}`, `/marty-team join {url} {ws}`, `/marty-team sync`, or `/marty-team {name}` (what a teammate is working on).

The rules live in `core/project-structure.md` (Team workspaces). In short:
- The shared workspace is one private git repository, cloned into each member's Marty at `workspaces/{ws}/`. Everyone needs git and access to that repository.
- Anyone may change any task, in whichever file it's in, and git records who changed what. New tasks go in each person's own file.
- Everyone's `me/`, their profiles of teammates, and their own settings for the workspace stay private.

## No argument: the state

Run `python3 tools/team.py status`. With no team workspace, say in two sentences what one is, then offer `setup` (share one of [client]'s workspaces) or `join` (a teammate shared one).

## setup {ws}

1. **Check what's in it.** Every member will be able to read every file in the workspace. Before anything moves, list for [client] what may not belong there: coaching or personal material in its `decisions.md`, `open-threads.md`, workstreams, or meeting notes, and confidential documents in `evidence/`. [client] decides what stays. These are handled for them:
   - `team.py init` moves [client]'s profiles of the people who'll join to `me/people/`, and [client]'s role, reporting, calendar, and DMs to `me/workspaces/{ws}.md`.
   - Raw transcripts, `ideas/`, and source state stay on [client]'s machine.

   A project's `operating-mode.md` would set the coaching level for everyone, so a `coaching:` line there moves to `me/workspaces/{ws}.md` too.
2. **Members.** Each person's first and last name, [client] included. Marty knows each person by the slug of their name (`jo-lee`): it names their task files and fills `owner:` fields. Each person's name in their own `me/settings.md` must match their line, so use the names they'll give at onboarding.
3. **Plan, then apply.** Run `python3 tools/team.py init {ws} --member "First Last" …` and show the plan it prints: what moves where, who leads which project, and which profiles and settings go private. On [client]'s yes, run the same command with `--apply`.
4. **A private repository.** [client] (or whoever holds the team's GitHub account) creates an empty private repository and gives each member access. Creating it is an action outside this machine, so do it only on [client]'s go. Add it with `python3 tools/team.py remote {ws} {url}` (it checks the repository is private and reachable), then run `python3 tools/team.py sync {ws}`.
5. **Invite.** Tell [client] what each teammate does:
   - get access to the repository;
   - in their own Marty, run `/marty-team join {url} {ws}`;
   - check that the name in their `me/settings.md` matches their line in `team.md`;
   - run `/marty-sources connectors` to see which of the team's connectors their agent still needs.
6. **Connectors.** List the tools the team's work lives in, so each person's agent can be set up the same way: `python3 tools/sources.py connector-add {name} --workspace {ws} --url {mcp address} --what "{what it's for}"` (Linear, Slack, a shared drive). Each person signs in with their own account, in their own agent; nothing secret goes in the list.
7. **Team skills (optional).** Offer `/marty-new-skill` for a skill the whole team should use, such as how the team writes a proposal.

## join {url} {ws}

1. **Already tracking this work?** If [client] already has a workspace for this work, join under a new name first. Then move [client]'s open tasks across (`python3 tools/tasks.py move ID --to {ws}/{project}`) and archive the old workspace (`core/project-structure.md`, Workspaces). If `tasks.py lint` reports a key clash, change the key of [client]'s own workspace or project, never the team's.
2. Run `python3 tools/team.py join {url} {ws}`. It clones the repository into `workspaces/{ws}/` (if [client]'s own old copy is there from before it became a team workspace, it moves that to `me/_left-behind/`, or, when it can't tell the copy is [client]'s, stops so [client] can move it out of `workspaces/` first; either way, redo any unsynced edits from it in the team workspace, then delete it), says whether `team.md` lists [client], and starts `me/workspaces/{ws}.md` for [client]'s own role, reporting, calendar, and DMs. Ask for those one at a time, all skippable.
3. If `team.md` doesn't list [client], the teammate who set it up adds [client]'s line. If the line is there under a different spelling of [client]'s name, fix the name in `me/settings.md` to match, or add `- handle: {first-last}` there.
4. Run `python3 tools/sources.py connectors --agent {claude|codex|gemini}` (the agent you are) and walk [client] through adding any the team lists that their agent is missing. They sign in themselves.
5. Run `python3 tools/tasks.py brief --workspace {ws}`, and tell [client] two things. Their new tasks here go in their own files. Their profiles of teammates belong in `me/people/`, not the shared `people/`.

## sync

Run `python3 tools/team.py sync` and report what teammates changed in a line or two.
- **A conflict:** open each file it lists as changed in both places and show [client] both versions. Keep both, or one when it's the same thing recorded twice. Remove the marker lines, then sync again. A file it says can't be merged line by line (deleted on one side, or not plain text) needs [client]'s call: `python3 tools/team.py resolve {ws} PATH` keeps [client]'s version, `--theirs` takes the teammate's, `--drop` lets it go.
- **Tasks of [client]'s that a teammate changed:** sync lists them. Mention the ones that matter now in a line.
- **A refusal** (a shared `tasks.md`, an ID used twice, or a profile of a teammate in the shared `people/`): fix it the way sync says, then sync again. Never work around the refusal.
- **A flagged change** (a team skill, `team.md`, an agent instructions file such as `AGENTS.md`, `CLAUDE.md` or `GEMINI.md`, a project's `config/` or `operating-mode.md`): read it, and tell [client] what it now makes every Marty do.

## {name}: what a teammate is working on

Run `python3 tools/tasks.py list --owner {name} --workspace {ws}` (a handle or a name), then `python3 tools/tasks.py projects`, which shows each project's lead. Answer in a few lines:
- what they're doing now;
- what's due or overdue;
- what's waiting on [client];
- which projects they lead, and any whose health or next milestone changed.

Say it's as of [client]'s last sync, and give their last update: the newest date on a task in their files, from the brief. Read their meeting notes or project files only for what [client] asks about. Don't message them unless [client] asks.

## Rules

- Any task can be changed where it is (tick off, re-date, note, reassign, drop, move), whoever's file it's in, with `tasks.py`; git records who changed what. New tasks go in [client]'s own file. What the tools refuse is never worked around, by hand edits or by git.
- Run git in a team workspace only as this command says. Everything else goes through `team.py`.
- Nothing from `me/`, no coaching, and no private read on a teammate goes into a team workspace.
- A teammate's change to `team.md` or a team skill is reported to [client], never adopted silently.
- Someone leaving moves their own line to `## Former members` in `team.md` (or [client] does, once they've gone), after handing over their open tasks. Anyone can reassign what's left in their files.
- **Sharing one project with someone outside the team** (a contractor, a client): GitHub grants access per repository, so the project moves into a team workspace of its own. `python3 tools/team.py share-project {ws}/{project} --as {new-ws} --member "First Last" …` (everyone, [client] and the outsider included) shows the plan; with `--apply` it does it. Then set its remote and sync, as in setup, and give each member the URL to join.
