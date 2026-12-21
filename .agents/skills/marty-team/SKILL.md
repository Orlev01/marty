---
name: marty-team
description: Share a workspace with teammates' Martys — set one up, join one, sync it, and see what a teammate is working on
---

Share a workspace with other people who run Marty (co-founders, a small team), so each person's Marty sees the team's work without anyone being interrupted. Run: `/marty-team` (the current state), `/marty-team setup {ws}`, `/marty-team join {url} {ws}`, `/marty-team sync`, or `/marty-team {name}` (what a teammate is working on).

The rules live in `core/project-structure.md` (Team workspaces). In short:
- The shared workspace is one private git repository, cloned into each member's Marty at `workspaces/{ws}/`. Everyone needs git and access to that repository.
- Anyone may change any task, in whichever file it's in, and git records who changed what. New tasks go in each person's own file.
- Everyone's `me/`, their profiles of teammates, and their own settings for the workspace stay private. Raw meeting transcripts stay on each person's computer, unless the team chooses to share them (`team.md`, `## Settings`).

## No argument: the state

Run `python3 tools/team.py status`. With no team workspace, say in two sentences what one is, then offer `setup` (share one of [client]'s workspaces) or `join` (a teammate shared one).

## setup {ws}

1. **Check what's in it.** Every member will be able to read every file in the workspace. Before anything moves, list for [client] what may not belong there: coaching or personal material in its `decisions.md`, `open-threads.md`, workstreams, or meeting notes, and confidential documents in `evidence/`. [client] decides what stays. These are handled for them:
   - `team.py init` moves [client]'s profiles of the people who'll join to `me/people/`, and [client]'s role, reporting, calendar, and DMs to `me/workspaces/{ws}.md`.
   - `ideas/` and source state stay on [client]'s computer, and so do raw transcripts, unless the team shares them (step 3).

   A project's `operating-mode.md` would set the coaching level for everyone, so a `coaching:` line there moves to `me/workspaces/{ws}.md` too.
2. **Members.** Each person's first and last name, [client] included. Marty knows each person by the slug of their name (`jo-lee`): it names their task files and fills `owner:` fields. Each person's name in their own `me/settings.md` must match their line, so use the names they'll give at onboarding.
3. **Transcripts.** Ask [client] whether raw meeting transcripts should be shared with the team.
   - **Local** (the default): each raw transcript stays on the computer that filed it, and teammates get the meeting note, not the raw words.
   - **Shared:** transcripts are committed for everyone, so each person files and processes their own meetings, and teammates can read the raw words. Every transcript already in this workspace goes to the team at the first sync, so check them in step 1. Add `--transcripts shared` to `init` in step 4.

   Either way it can change later: `python3 tools/team.py settings {ws} --transcripts shared` (or `local`).
4. **Plan, then apply.** Run `python3 tools/team.py init {ws} --member "First Last" …` (plus `--transcripts shared` if chosen) and show the plan it prints: what moves where, who leads which project, which profiles and settings go private, and the tasks whose `owner:` and `for:` names become handles. If it lists values it can't match, go through them with [client]: a client stays as it is; a teammate written another way (a nickname) gets fixed first (`python3 tools/tasks.py set {ID} owner={first-last}` or `for={first-last}`; a task in an `_archive/` file, by hand), then show the plan again. On [client]'s yes, run the same command with `--apply`.
5. **A private repository.** [client] (or whoever holds the team's GitHub account) creates an empty private repository and gives each member access. Creating it is an action outside this machine, so do it only on [client]'s go. Add it with `python3 tools/team.py remote {ws} {url}` (it checks the repository is private and reachable), then run `python3 tools/team.py sync {ws}`.
6. **Invite.** Tell [client] what each teammate does:
   - get access to the repository;
   - in their own Marty, run `/marty-team join {url} {ws}`, with the workspace's name as `team.md` records it (if their Marty already has a workspace of that name, the join steps set it aside first);
   - check that the name in their `me/settings.md` matches their line in `team.md`;
   - run `/marty-sources connectors` to see which of the team's connectors their agent still needs.
7. **Connectors.** List the tools the team's work lives in, so each person's agent can be set up the same way: `python3 tools/sources.py connector-add {name} --workspace {ws} --url {mcp address} --what "{what it's for}"` (Linear, Slack, a shared drive). Each person signs in with their own account, in their own agent; nothing secret goes in the list.
8. **Team skills (optional).** Offer `/marty-new-skill` for a skill the whole team should use, such as how the team writes a proposal.

## join {url} {ws}

`{ws}` is the workspace's name, the one its `team.md` records (`- workspace: acme`): ask whoever shared it. Never take it from the repository's name, which may differ (a repository called `marty` can hold the acme workspace). Without a name, `team.py join {url}` uses the recorded one, and refuses when there's none.

1. **Already tracking this work?** If `python3 tools/tasks.py projects` lists a workspace of [client]'s named `{ws}`, follow "Your own copy first" below instead; it includes the join. If [client] tracked the work under another name, join, then move [client]'s open tasks across and archive the old workspace, as in steps 3 to 7 there. If `tasks.py lint` reports a key clash, change the key of [client]'s own workspace or project, never the team's.
2. Run `python3 tools/team.py join {url} {ws}`. It clones the repository into `workspaces/{ws}/`, says whether `team.md` lists [client], and starts `me/workspaces/{ws}.md` for [client]'s own role, reporting, calendar, and DMs. Ask for those one at a time, all skippable. If a folder of that name is already there:
   - An old copy of this same workspace from before it was shared, which an older Marty marked as a team workspace: `join` moves it to `me/_left-behind/`. Redo any edits from it that the team's copy lacks, then delete it.
   - Any other folder: `join` refuses it and points to `set-aside`. Follow "Your own copy first" below. If the folder is an unmarked old copy of this same workspace (on another computer of [client]'s, say), the team already has its tasks: set it aside and join, then redo only the edits the team's copy lacks, and archive it.
3. If `team.md` doesn't list [client], the teammate who set it up adds [client]'s line. If the line is there under a different spelling of [client]'s name, fix the name in `me/settings.md` to match, or add `- handle: {first-last}` there.
4. Run `python3 tools/sources.py connectors --agent {claude|codex|gemini}` (the agent you are) and walk [client] through adding any the team lists that their agent is missing. They sign in themselves.
5. Run `python3 tools/tasks.py brief --workspace {ws}`, and tell [client] two things. Their new tasks here go in their own files. Their profiles of teammates belong in `me/people/`, not the shared `people/`.

### Your own copy first

When [client]'s Marty already has a workspace named `{ws}` (they tracked this work before joining), `join` refuses that folder. Set it aside, join, then bring the work across:

1. **Set it aside.** Run `python3 tools/team.py set-aside {ws}` and show the plan: the folder becomes `{ws}-old`, and its keys and every ID in it get a letter O on the end (`ACM-12` becomes `ACMO-12`), so nothing clashes with the team's. On [client]'s yes, run the same with `--apply`.
2. **Join:** `/marty-team join {url} {ws}`, steps 2 to 5 above.
3. **Move each open task across:** `python3 tools/tasks.py move {OLD-ID} --to {ws}/{project}` (or `--to {ws}/` for the workspace's own list). It gets a new ID in the team workspace and leaves a tombstone behind. Skip any task the team already has, and ask [client] about any that no longer matters.
4. **Client and partner profiles:** merge those in `workspaces/{ws}-old/people/` into the team's `people/`, keeping only what every teammate may read.
5. **Profiles of teammates** go to `me/people/`, never the shared `people/`.
6. **Anything else worth keeping** (decisions, notes, workstreams): move it by hand, with [client], checking each is fit for the team to read.
7. **Archive the old workspace:** move `workspaces/{ws}-old/` to `workspaces/_archive/{ws}-old/`. If it had a repository of its own, sync it first and delete the `- repo:` line in `me/workspaces/{ws}-old.md` (`core/project-structure.md`, Workspaces).
8. **Sync:** `python3 tools/team.py sync {ws}`.

## sync

Run `python3 tools/team.py sync` and report what teammates changed in a line or two.
- **A conflict:** open each file it lists as changed in both places and show [client] both versions. Keep both, or one when it's the same thing recorded twice. Remove the marker lines, then sync again. A file it says can't be merged line by line (deleted on one side, or not plain text) needs [client]'s call: `python3 tools/team.py resolve {ws} PATH` keeps [client]'s version, `--theirs` takes the teammate's, `--drop` lets it go.
- **Tasks of [client]'s that a teammate changed:** sync lists them. Mention the ones that matter now in a line.
- **A refusal** (a shared `tasks.md`, an ID used twice, or a profile of a teammate in the shared `people/`): fix it the way sync says, then sync again. Never work around the refusal.
- **A flagged change** (a team skill, `team.md`, an agent instructions file such as `AGENTS.md`, `CLAUDE.md` or `GEMINI.md`, a project's `config/` or `operating-mode.md`): read it, and tell [client] what it now makes every Marty do. If `team.md` now says `- transcripts: shared`, say so at once: from now on, sync commits every raw transcript [client] has in that workspace, so move out any that shouldn't go to the team before the next sync.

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
- **Sharing one project with someone outside the team** (a contractor, a client): GitHub grants access per repository, so the project moves into a team workspace of its own. `python3 tools/team.py share-project {ws}/{project} --as {new-ws} --member "First Last" …` (everyone, [client] and the outsider included) shows the plan; with `--apply` it does it. Then set its remote and sync, as in setup, and give each member the URL and the name to join with: `/marty-team join {url} {new-ws}`.
