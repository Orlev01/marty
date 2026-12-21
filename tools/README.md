# tools/ — deterministic helpers

Mechanical steps belong in code, not in model instructions. A command that needs an ID assigned, a date resolved, a byte-exact copy, a timestamp comparison, or a count calls a script here and reads its output; the model spends tokens only on judgment. Scripts print verifiable results (the changed line, byte counts, first/last snippets, one-line logs) so Marty can sanity-check without redoing the work. Python 3.8+, no dependencies.

## Inventory

- `templates/` — the blank forms `scaffold.py` copies, each named for what it creates: `profile/` becomes your `me/`, `workspace/` each workspace, and the `project/` inside it each project; `person.md`, `week.md` and `workstream.md` are the single-file forms (`templates/README.md`). Not your data: that lives in `me/` and `workspaces/`. To change a form, copy it to the same path under `me/templates/`.
- `tasks.py` — the task engine. Adds, updates, and queries the `tasks.md` files under `workspaces/` (`add`, `add-batch`, `done`, `drop`, `reopen`, `set`, `note`, `move`), resolves dates like `fri` / `next-mon` / `eom`, assigns IDs, counts re-dates, and prints the views: `brief` (session start), `list`, `person`, `week`, `milestones`, `projects`. `lint --fix` repairs hand-edited lines; `archive` moves old done tasks to `_archive/`. Format and defaults: `core/tasks.md`.
  - **IDs never repeat.** A new ID is one past the highest number its key has ever had, in any list or archive, including archived projects and workspaces (`workspaces/_archive/<ws>/`). `move` writes the copy first, then removes the original and leaves `- moved OLD → NEW (date)` under the old list's `## Done`; `show OLD` (and `done OLD`, `set OLD …`) still find the task.
  - **Task lines without an ID** (a hand edit, or a task the background memory pass added) get one from `brief`, the only write `brief` does, and from any other write to that file. `brief` prints `New task IDs: …`; other commands print `assigned KEY-N to a task that had no ID: …`.
  - **Writes are locked** (`.tasks.lock` in the list's folder) and atomic, keep the file's mode, line endings, and any symlink, and notice a file that changed on disk mid-write (they retry). A byte that isn't UTF-8 is a warning naming the file and line, and a write keeps it exactly.
  - **Re-dating:** `set ID due=…` counts `moved` only when the date moves later, prints `due OLD → NEW (later; re-dated Nx)` or `(earlier; not a slip, …)`, and leaves a dated note under the task.
  - **`list --json`** gives each task's fields plus `due_day` (`Wed 12-16`) and `idle_days` (days since last touched), so commands never compute a weekday or an age themselves.
  - **Team workspaces** (a workspace with a `team.md`): each person has their own `tasks/<handle>.md` in the workspace and in each project. `add` writes to yours; IDs are plain (`DAT-16`), numbered past every older one (including pre-v4 lettered IDs), and `team.py sync` renumbers a new one of yours that a teammate took first. A task with no owner belongs to the file's person. Any task can be changed in any file (`done`, `drop`, `reopen`, `set`, `note`, `move`). In a teammate's file a change touches only that task's lines: a task ticked off or reopened there stays where it is, instead of moving between `## Open` and `## Done`, and a moved one leaves its tombstone there. `lint --fix`, `archive`, and `brief`'s numbering touch only your files. `brief` shows your work, then one line per teammate; a task `for:` your own handle isn't listed under "You owe". A `team.md` line that doesn't read stops every write until it's fixed.
  - Self-test: `python3 tools/tasks.py --self-test`.
- `sources.py` — what a workspace or project draws context from. Lists the connected apps, local folders, and links registered in `sources.md` / `sources/registry.md`. `add` / `set` / `remove` register a folder (path, what it holds, use-when topics, watch) or a link (`--url` with a `--name`; never watched or pulled) and change it (`set NAME --watch` / `--no-watch`, `--what`, `--use-when`, `--look-for`, `--name`). `peek` gives a folder at a glance: README, layout, file types, newest files. `changes` lists new and changed files in watched folders since the last pull, counting files that arrive with an old timestamp (copies, syncs, unzips), plus commits for a git repo; it covers projects and workspaces (`--mark` moves the watermark). `access` lists registered folders your agent may ask before reading, and how to grant access (in Claude Code, `additionalDirectories` or `/add-dir`; exit 1 only for a missing folder). `connectors [--agent claude|codex|gemini]` lists the connectors (MCP servers) each workspace's `sources.md` and your `me/connectors.md` name, checks this computer's agent settings for each (`~/.claude.json`, `~/.codex/config.toml`, `~/.gemini/settings.json`), and prints the exact step to add a missing one; account-level connectors (claude.ai's) can't be seen in files, so the agent checks its own tools too. `connector-add NAME --workspace WS | --mine [--url URL] [--how TEXT] [--what TEXT]` and `connector-remove NAME` keep the lists; NAME can be the tool's display name, which becomes its slug ("Microsoft 365" is listed as `microsoft-365`). Self-test: `python3 tools/sources.py --self-test`.
- `scaffold.py` — copies templates into place and fills placeholders: `me`, `workspace`, `project`, `week`, `workstream` (also adds the knowledge-map row), `person` (also adds the index line). Never overwrites. `week [--date D]` makes `me/weeks/<YYYY>-W<ww>.md`, one file per person with a section per workspace (an old `week <ws>` still works; the workspace is ignored). Templates come from `tools/templates/`; a file at the same path under `me/templates/` wins, and extra files there are copied too, so you customise without editing tracked files. Self-test: `python3 tools/scaffold.py --self-test`.
- `repo.py` — keeps the app and your data apart, syncs your data, and updates the app (`core/project-structure.md`, Where your data saves). The Marty folder is the app, a clone of the template that nobody saves to; `me/` and each workspace save to repositories of their own, listed by the `- repo:` lines in `me/workspaces/<ws>.md`.
  - **`status`** shows the app's version, any product file you edited, and each data folder: where it saves, what isn't saved yet, and a merge waiting on you.
  - **`setup [--me URL] [--workspace WS URL]… [--confirm-private] [--apply]`** shows the plan, and `--apply` does it: makes `me/` (or a workspace) its own git repository, with a `.gitignore` for locks, source state and the memory-pass log, points it at URL, an empty private repository of yours, and commits everything in it. A workspace's URL goes in its `- repo:` line. It refuses the template, a public GitHub repository, a repository that already holds other work, and one it can't reach; for a host it can't check, `--confirm-private` records your word. It also disables the app's push URL to the template, and refuses a team workspace (it has its own repository).
  - **`sync [--no-push] [--auto]`** is one sync for everything: `me/`, every private workspace repository, and every team workspace (through `team.py`'s checks). Each one commits what changed, brings in what your other computer or your teammates pushed, and pushes, never to the template, after checking once a day that a GitHub repository is still private and reachable. A conflict stops that folder: lines changed on both sides stay between markers until settled; a file that can't be merged line by line (deleted on one side, or not plain text) waits for `resolve`. `--auto` (session start, `/marty-update`) skips `me/` and private workspaces with `repo_sync: off` in `me/settings.md`.
  - **`resolve PATH… [--theirs | --drop]`** settles a file a sync couldn't merge line by line (PATH from the Marty folder, e.g. `me/settings.md`): keep yours as it is on disk, take the other side's, or let it go.
  - **`update [--check]`** moves the app to the template's latest version; `--check` only lists what's new. It never merges: a product file you edited is copied to `me/_product-edits/<date>/` first, then restored. It refuses an app with commits of its own (an older layout that saved your data with the product), pointing at `adopt`. The template is `https://github.com/Orlev01/marty.git`, or `MARTY_TEMPLATE_URL` if set, for a team that keeps its own fork of the template.
  - **`restore ME_URL`** on a second computer, in a fresh Marty folder: clones `me/` from ME_URL (refusing an empty or public one), then every workspace its `- repo:` lines list, team workspaces included.
  - **`adopt OLD_FOLDER [--apply]`** in a fresh Marty folder: copies `me/` and `workspaces/` (team workspaces with their own git history), the data folders of a Marty from before workspaces, and `.claude/settings.local.json` across from an older Marty folder, which stays as it was. It refuses a folder that already has data.
  - Git runs with prompts off and a timeout. Self-test: `python3 tools/repo.py --self-test` (local repositories only, no network).
- `team.py` — a workspace shared by several people's Martys through its own git repository (`core/project-structure.md`, Team workspaces). Anyone may change anything in it; each person's new tasks go in their own files.
  - **`init WS --member "First Last" … [--transcripts local|shared]`** turns a workspace into one:
    - moves your task lists into `tasks/<you>.md`, IDs unchanged, and makes you lead of each project;
    - turns the `owner:` and `for:` values in every task, open or closed, `_archive/tasks-done.md` and archived projects included, into members' handles: first names, full names, slugs of profiles in the workspace's `people/`, and `me`. You as owner in your own list is left blank. The plan lists the values it can't match (a client, say), which stay as they are;
    - moves your profiles of teammates to `me/people/` and unlinks them;
    - moves your role, reporting, calendar, DMs, and coaching level to `me/workspaces/WS.md`;
    - writes the repository's `.gitignore` (locks, source state, and `ideas/` stay local, and raw transcripts too unless `--transcripts shared`);
    - runs `git init`, sets up the merge driver, and writes `team.md` last, with `## Settings`: `- workspace: WS` (the folder name teammates join as) and `- transcripts: local` or `shared`.

    It shows the plan first; `--apply` runs it. It refuses a workspace that already has git history, because every past version would be shared.
  - **`remote WS URL [--confirm-private]`** points the workspace at the team's repository, after checking it's private and reachable, isn't the template, and holds nothing but this team's work (an empty new repository with only a README is fine). It writes the workspace's `- repo:` line in `me/workspaces/WS.md`.
  - **`join URL [WS]`** clones a teammate's workspace into `workspaces/WS`, checks that `team.md` lists you, sets up the merge driver, and starts your `me/workspaces/WS.md` with its `- repo:` line. Without WS it uses the name `team.md` records (`- workspace:`); with none recorded it refuses and asks for one, and never guesses from the repository's name. An old copy of yours that an older Marty had marked as a team workspace is moved to `me/_left-behind/` first; any other folder of that name stops it, pointing at `set-aside`.
  - **`set-aside WS [--apply]`** is for a teammate whose own Marty already has a workspace of the team's name. It renames the folder to `WS-old` (`WS-old-2` if that's taken), and `me/workspaces/WS.md` with it, and gives each of its keys, and every ID in it, a letter O on the end (`ACM-12` becomes `ACMO-12`, tombstones included; `ACMO2` if `ACMO` is taken), so nothing clashes with the team's. It shows the plan first. It refuses a team workspace. Then join, move the open tasks across with `tasks.py move`, and archive `WS-old` (`/marty-team`, join).
  - **`settings WS [--transcripts local|shared]`** records the workspace's name in `team.md` (`## Settings`) if it's missing, and sets whether raw meeting transcripts are shared. `shared` takes `**/meetings/transcripts/` out of the workspace's `.gitignore`, and nothing puts it back; `local` puts it back, and transcripts already committed stay in the repository. Without `--transcripts` it writes down what's true now: with no setting, a `.gitignore` whose transcripts line was taken out by hand counts as shared. Teammates get the change at their next sync.
  - **`status [WS]`** shows who you are, the people, and the repository's state.
  - **`sync [WS] [--no-push]`** commits your changes, pulls, and pushes (pulling again if a teammate pushed first). After each pull it renumbers any new task of yours whose ID a teammate took first (it was never shared, so only you had seen it), notes the old ID under it, and says so. Before committing, it refuses only three things: a shared `tasks.md`, a new ID already used in another file, and a profile of a teammate in the shared `people/`. After pulling, it says what teammates changed, names the tasks of yours (that you own, or in your files) that someone else changed, and flags anything that steers every member's Marty: `skills/`, `team.md`, `AGENTS.md`, `CLAUDE.md`, `.claude/`, or a project's `config/` or `operating-mode.md`. It stops on a conflict with both versions left in the file. Someone `team.md` doesn't list yet can still pull.
  - **`resolve WS PATH… [--theirs | --drop]`** settles a file a sync couldn't merge line by line, as in `repo.py`.
  - **`restore WS PATH…`** undoes uncommitted changes (a refused one, say): back to the last sync, or mid-merge to the teammate's version. It touches only files inside the workspace.
  - **`share-project WS/PROJECT --as NEWWS --member "First Last" … [--name NAME] [--apply]`** moves one project into a team workspace of its own, to share just that project with someone outside the team (GitHub grants access per repository). It shows the plan first, and notes in `WS`'s `workspace.md` where the project went.
  - **The merge driver** (`merge-driver`, which git runs, never you): `.gitattributes` names each task file and `decisions.md`, and git merges them task by task and decision by decision, so only two different edits to the same task or decision conflict.
  - Git runs with prompts off, a timeout, and UTF-8 output, so it never hangs and doesn't depend on the locale. Self-test: `python3 tools/team.py --self-test` (local repositories only, no network).
- `agents.py` — writes each agent's command wrappers from the commands in `.agents/skills/marty-<name>/SKILL.md`: `.claude/commands/marty-<name>.md` for Claude Code and `.gemini/commands/marty-<name>.toml` for Gemini CLI (Codex reads `.agents/skills/` itself). Run it after adding, renaming, or removing a command, or changing its description; it deletes only wrappers it wrote. `--check` changes nothing and exits 1 if a wrapper is out of date. Self-test: `python3 tools/agents.py --self-test`.
- `migrate.py` — moves a pre-workspaces Marty (`memory/`, `people/`, `missions/`, personal edits in `core/`) to the current layout (`me/`, `workspaces/<ws>/projects/`). Dry run by default; `--apply` to move, backing up first. It checks a fast-forward pull can work before touching anything (when the public history has been replaced, as it was on 2026-12-12, a checkout with no commits of its own is moved onto it with `git reset --hard` once its edits are backed up), never overwrites (an `_archive/` name already taken gets `-2`), is safe to run again (a finished migration's settings and sources are never re-applied), and resumes a run that stopped halfway. In a fresh copy after `repo.py adopt`, it works on the old data adopt brought across. See "Updating" in the README. Self-test: `python3 tools/migrate.py --self-test`.
- `save_transcript.py` — verbatim transcript save for `/marty-process-transcript`. `--from-file SRC DEST` copies a file; `--from-session DEST --anchor-start "…" --anchor-end "…"` extracts a transcript straight from the session .jsonl: a pasted message, or else a connector (MCP) result, including large results Claude Code saved to its own tool-results folder (no other path is followed). DEST is never overwritten unless you pass `--force`; the error suggests a `-2` name. Finds sessions under `$CLAUDE_CONFIG_DIR` (default `~/.claude`), so `--from-session` is Claude Code only; in another agent, the transcript file is written directly. Zero model tokens either way. Self-test: `python3 tools/save_transcript.py --self-test`.
- `memory_pass.py` — Stop-hook background memory updater, Claude Code only; see "The memory pass hook" below. Self-test: `python3 tools/memory_pass.py --self-test`.
- `memory_gate.py` — PreToolUse write gate for the memory pass. Deny-by-default:
  - **Paths:** the `me/` memory files, workspace and project `tasks.md` / `decisions.md` / `open-threads.md`, and existing workstream files; symlink- and traversal-safe.
  - **Strict append:** `replace_all` is refused; an Edit's `new_string` must be its `old_string` (matching the file exactly once) with whole new lines added before or after it, and a Write must keep the file as an exact prefix. No existing line may change, join, split, or move, and added lines may not contain `~~` or `<!--`.
  - **tasks.md:** parsed before and after with `tasks.py`. Every existing task keeps its exact line, notes, and section; each added task is open, has no ID, and isn't dropped. So the pass can add a task but never tick, hide, drop, re-file, or change one.
  - **Other files:** an added heading must sit right before a heading of the same or a higher level, so it can't take over an existing entry.
  - At most 3 edits per session (a locked counter). MultiEdit and NotebookEdit are denied. Any error anywhere exits 2 (fail closed).
  - **Team workspaces are off limits**: any write under a workspace with a `team.md` is denied, because teammates read it and the pass works from private conversations.
  - Registered per pass in `~/.claude/marty-memory-pass/.claude/settings.json`, so it never touches live sessions. Self-test: `python3 tools/memory_gate.py --self-test` (against a throwaway fixture and state folder; safe on a fresh clone).

## The memory pass hook

`memory_pass.py` is the one hook Marty ships, and it runs only in Claude Code: other agents have no background pass, so in-session writes and `/marty-update` are the checkpoints there. If you add a hook, copy how it works:

1. **Off until you turn it on.** It runs only with `memory_mode: auto` in `me/settings.md` (the default is `manual`) and only once its Stop hook is in `.claude/settings.local.json` (see "Hook setup" below). Switching back to `manual` is one line of markdown; the hook then exits at once.
2. **Never blocks the live session.** Entry mode checks the setting, detaches a worker (`start_new_session=True`), and exits 0. All real work is out-of-band.
3. **One log line per run** in `me/memory-pass.log` (kept out of git: each machine has its own), so every firing is auditable. Errors are one line too.
4. **Deterministic first, model second.** Code extracts the last exchange. Then a headless `claude -p` on a cheap model (`memory_pass_model`) runs from a neutral folder (`~/.claude/marty-memory-pass/`) with only Read/Grep/Glob/Edit/Write and no MCP servers, behind `memory_gate.py`. A Claude Code too old to restrict the tool list (no `--tools`) gets no pass at all: the log says so.
5. **One run at a time**, through a pid lock in `me/.memory-pass.lock`. A stale lock clears itself.

New tasks from the pass go in without an ID (`- [ ] Title added:… src:memory-pass`); `tasks.py brief` gives them IDs at the next session start, so the pass can never pick a duplicate.

## Candidates for later

A script for the source-staleness check (today session start does it by reading each project's `sources/state.md`), task-signal digests between sessions, knowledge-map desync detection. Each would follow the same five rules.

## Hook setup (for a fresh clone)

`memory_pass.py` runs as a Claude Code Stop hook, registered in `.claude/settings.local.json`, which is gitignored, so a fresh clone does not have it. To enable the background memory pass, add to that file:

```json
"hooks": {
  "Stop": [{ "hooks": [{ "type": "command",
    "command": "python3 \"$CLAUDE_PROJECT_DIR/tools/memory_pass.py\"",
    "timeout": 10 }] }]
}
```

Then set `memory_mode: auto` in `me/settings.md`. Without the hook the setting is inert; without `auto` the hook exits instantly.

## Self-tests

Each tool with a `--self-test` runs against throwaway temp folders and never touches your data. Run them on every Python you use (macOS ships 3.9 as `/usr/bin/python3`):

```
python3 tools/tasks.py --self-test
python3 tools/scaffold.py --self-test
python3 tools/sources.py --self-test
python3 tools/team.py --self-test
python3 tools/repo.py --self-test
python3 tools/memory_gate.py --self-test
python3 tools/memory_pass.py --self-test
python3 tools/save_transcript.py --self-test
python3 tools/migrate.py --self-test
python3 tools/agents.py --self-test
```
