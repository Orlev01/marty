# tools/ — deterministic helpers

Mechanical steps belong in code, not in model instructions. A command that needs an ID assigned, a date resolved, a byte-exact copy, a timestamp comparison, or a count calls a script here and reads its output; the model spends tokens only on judgment. Scripts print verifiable results (the changed line, byte counts, first/last snippets, one-line logs) so Marty can sanity-check without redoing the work. Python 3.8+, no dependencies.

## Inventory

- `templates/` — the blank forms `scaffold.py` copies, each named for what it creates: `profile/` becomes your `me/`, `workspace/` each workspace, and the `project/` inside it each project; `person.md`, `week.md` and `workstream.md` are the single-file forms (`templates/README.md`). Not your data: that lives in `me/` and `workspaces/` on your computer. To change a form, copy it to the same path under `me/templates/`.
- `tasks.py` — the task engine. Adds, updates, and queries the `tasks.md` files under `workspaces/` (`add`, `add-batch`, `done`, `drop`, `reopen`, `set`, `note`, `move`), resolves dates like `fri` / `next-mon` / `eom`, assigns IDs, counts re-dates, and prints the views: `brief` (session start), `list`, `person`, `week`, `milestones`, `projects`. `lint --fix` repairs hand-edited lines; `archive` moves old done tasks to `_archive/`. Format and defaults: `core/tasks.md`.
  - **IDs never repeat.** A new ID is one past the highest number its key has ever had, in any list or archive, including archived projects and workspaces (`workspaces/_archive/<ws>/`). `move` writes the copy first, then removes the original and leaves `- moved OLD → NEW (date)` under the old list's `## Done`; `show OLD` (and `done OLD`, `set OLD …`) still find the task.
  - **Task lines without an ID** (a hand edit, or a task the background memory pass added) get one from `brief`, the only write `brief` does, and from any other write to that file. `brief` prints `New task IDs: …`; other commands print `assigned KEY-N to a task that had no ID: …`.
  - **Writes are locked** (`.tasks.lock` in the list's folder) and atomic, keep the file's mode, line endings, and any symlink, and notice a file that changed on disk mid-write (they retry). A byte that isn't UTF-8 is a warning naming the file and line, and a write keeps it exactly.
  - **Re-dating:** `set ID due=…` counts `moved` only when the date moves later, prints `due OLD → NEW (later; re-dated Nx)` or `(earlier; not a slip, …)`, and leaves a dated note under the task.
  - **`list --json`** gives each task's fields plus `due_day` (`Wed 12-16`) and `idle_days` (days since last touched), so commands never compute a weekday or an age themselves.
  - Self-test: `python3 tools/tasks.py --self-test`.
- `sources.py` — what a workspace or project draws context from. Lists the connected apps, local folders, and links registered in `sources.md` / `sources/registry.md`. `add` / `set` / `remove` register a folder (path, what it holds, use-when topics, watch) or a link (`--url` with a `--name`; never watched or pulled) and change it (`set NAME --watch` / `--no-watch`, `--what`, `--use-when`, `--look-for`, `--name`). `peek` gives a folder at a glance: README, layout, file types, newest files. `changes` lists new and changed files in watched folders since the last pull, counting files that arrive with an old timestamp (copies, syncs, unzips), plus commits for a git repo; it covers projects and workspaces (`--mark` moves the watermark). `access` lists registered folders Claude Code can't read yet, with the setting that fixes it (exit 1 only for a missing folder). Self-test: `python3 tools/sources.py --self-test`.
- `scaffold.py` — copies templates into place and fills placeholders: `me`, `workspace`, `project`, `week`, `workstream` (also adds the knowledge-map row), `person` (also adds the index line). Never overwrites. `week [--date D]` makes `me/weeks/<YYYY>-W<ww>.md`, one file per person with a section per workspace (an old `week <ws>` still works; the workspace is ignored). Templates come from `tools/templates/`; a file at the same path under `me/templates/` wins, and extra files there are copied too, so you customise without editing tracked files. Self-test: `python3 tools/scaffold.py --self-test`.
- `migrate.py` — moves a pre-workspaces Marty (`memory/`, `people/`, `missions/`, personal edits in `core/`) to the current layout (`me/`, `workspaces/<ws>/projects/`). Dry run by default; `--apply` to move, backing up first. It checks a fast-forward pull can work before touching anything (when the public history has been replaced, as it was on 2026-12-12, a checkout with no commits of its own is moved onto it with `git reset --hard` once its edits are backed up), never overwrites (an `_archive/` name already taken gets `-2`), is safe to run again (a finished migration's settings and sources are never re-applied), and resumes a run that stopped halfway. See "Updating" in the README. Self-test: `python3 tools/migrate.py --self-test`.
- `save_transcript.py` — verbatim transcript save for `/marty-process-transcript`. `--from-file SRC DEST` copies a file; `--from-session DEST --anchor-start "…" --anchor-end "…"` extracts a transcript straight from the session .jsonl: a pasted message, or else a connector (MCP) result, including large results Claude Code saved to its own tool-results folder (no other path is followed). DEST is never overwritten unless you pass `--force`; the error suggests a `-2` name. Finds sessions under `$CLAUDE_CONFIG_DIR` (default `~/.claude`). Zero model tokens either way. Self-test: `python3 tools/save_transcript.py --self-test`.
- `memory_pass.py` — Stop-hook background memory updater; see "The memory pass hook" below. Self-test: `python3 tools/memory_pass.py --self-test`.
- `memory_gate.py` — PreToolUse write gate for the memory pass. Deny-by-default:
  - **Paths:** the `me/` memory files, workspace and project `tasks.md` / `decisions.md` / `open-threads.md`, and existing workstream files; symlink- and traversal-safe.
  - **Strict append:** `replace_all` is refused; an Edit's `new_string` must be its `old_string` (matching the file exactly once) with whole new lines added before or after it, and a Write must keep the file as an exact prefix. No existing line may change, join, split, or move, and added lines may not contain `~~` or `<!--`.
  - **tasks.md:** parsed before and after with `tasks.py`. Every existing task keeps its exact line, notes, and section; each added task is open, has no ID, and isn't dropped. So the pass can add a task but never tick, hide, drop, re-file, or change one.
  - **Other files:** an added heading must sit right before a heading of the same or a higher level, so it can't take over an existing entry.
  - At most 3 edits per session (a locked counter). MultiEdit and NotebookEdit are denied. Any error anywhere exits 2 (fail closed).
  - Registered per pass in `~/.claude/marty-memory-pass/.claude/settings.json`, so it never touches live sessions. Self-test: `python3 tools/memory_gate.py --self-test` (against a throwaway fixture and state folder; safe on a fresh clone).

## The memory pass hook

`memory_pass.py` is the one hook Marty ships. If you add another, copy how it works:

1. **Off until you turn it on.** It runs only with `memory_mode: auto` in `me/settings.md` (the default is `manual`) and only once its Stop hook is in `.claude/settings.local.json` (see "Hook setup" below). Switching back to `manual` is one line of markdown; the hook then exits at once.
2. **Never blocks the live session.** Entry mode checks the setting, detaches a worker (`start_new_session=True`), and exits 0. All real work is out-of-band.
3. **One log line per run** in `me/memory-pass.log` (gitignored with the rest of `me/`), so every firing is auditable. Errors are one line too.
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
python3 tools/memory_gate.py --self-test
python3 tools/memory_pass.py --self-test
python3 tools/save_transcript.py --self-test
python3 tools/migrate.py --self-test
```
