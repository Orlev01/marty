# Maintaining Marty

For whoever maintains this template: a person, or an agent that has never seen how it was built. Users don't need this file; `README.md` is theirs, and `SPEC.md` holds the design and the reasons behind it. Read `SPEC.md` before changing how anything works.

Current release: **v4.1.0**. Each release is an annotated, signed tag on `main`; `git tag -l -n1` lists them.

## What this repository is

This repository is the **app**: Marty's rules, commands and tools. People clone it into a folder, and that folder *is* their Marty. Their data lives in two folders this repository ignores:

- `me/`: one person's own files (settings, weekly plans, people, their own skills and form overrides). It can save to a private repository of its own.
- `workspaces/<ws>/`: one workspace each. A team workspace (it has `team.md`) is a private repository shared by its members; any other workspace can have a private repository of its own, or stay on that computer.

So an update replaces the app and never touches anyone's data, and nothing a user writes ever comes back here.

## Layout

```
AGENTS.md            the rulebook every agent reads (Codex natively); keep it under Codex's 32 KiB cap, no @ imports
CLAUDE.md, GEMINI.md import AGENTS.md and the core files for Claude Code and Gemini CLI
core/                the rules Marty follows every session (identity, tasks, session start, memory, structure)
skills/              coaching and knowledge skills Marty pulls in when a conversation calls for one
.agents/skills/      the /marty-* commands, one SKILL.md each: the only place a command's text lives
.claude/commands/,   generated wrappers so Claude Code and Gemini CLI expose each command: never edit by hand
.gemini/commands/
.claude/settings.json  pre-approves `python3 tools/<tool>.py` for Claude Code
tools/               the deterministic helpers (Python 3.8+, standard library only), each with --self-test:
  tasks.py             the task engine: IDs, dates, the brief, team rules
  team.py              team workspaces: init, join, sync, settings, set-aside, share-project, the merge driver
  repo.py              the app apart from the data: setup, one sync, update, restore, adopt
  sources.py           sources, links, folders, and the connector lists
  scaffold.py          copies the blank forms in tools/templates/ into place
  migrate.py           moves data from older layouts
  agents.py            writes the command wrappers from .agents/skills/
  save_transcript.py   saves a transcript verbatim
  memory_pass.py,      the optional background memory pass (a Claude Code Stop hook)
  memory_gate.py
tools/templates/     the blank forms (a user's own copies in me/templates/ win)
dev/                 maintainer scripts: rehearse.py (the rehearsal), privacy_check.py (the privacy check)
SPEC.md              the design, and why
README.md            for users
```

## Design rules to hold

1. **The app stays apart from the data.** `.gitignore` ignores `/me/` and `/workspaces/`, and the template never tracks a file inside them, not even a README: `git ls-files me workspaces` must always print nothing. Never store anyone's data in a product file, and never tell users to edit product files: their additions go in `me/`.
2. **Rules live in tools, not instructions.** Anything that must hold every time (IDs, dates, who may write where, what sync refuses, how files merge) is Python with a self-test. An instruction to the model alone doesn't reliably hold, especially across three different agents.
3. **Any agent.** `AGENTS.md` is the one rulebook. A command lives once, in `.agents/skills/marty-<name>/SKILL.md`; run `python3 tools/agents.py` after adding, renaming or removing one, or changing its description. A feature only one agent has (the memory pass, Claude Code's settings) is labelled "Claude Code only" and is never required.
4. **Never push to the template from a user's Marty.** `repo.py setup` disables the app's push URL to the template; `repo.py` and `team.py` refuse the template, and any public GitHub repository, as a home for data. Keep those guards.
5. **No one's personal or employer details in the template.** Examples use made-up people (Dana Reyes, Jo Lee, Kim Park) and workspaces (acme, crew). The privacy check below enforces it.
6. **Plain files, standard library, no network in tests.** Tools are Python 3.8+ with no dependencies. Self-tests use temp folders and local bare repositories only, and isolate git config (`GIT_CONFIG_GLOBAL`), so they never touch the maintainer's identity, keys or settings.
7. **They/them** for anyone whose pronouns aren't recorded, in every file.

## Self-tests

Every tool has `--self-test`. Run all of them on every supported Python: 3.8 (the oldest), 3.9 (macOS's `/usr/bin/python3`), and the newest you have.

```bash
for py in python3.8 /usr/bin/python3 python3; do
  $py --version
  for t in tasks team repo scaffold sources migrate save_transcript memory_gate memory_pass agents; do
    printf '  %-16s %s\n' "$t" "$($py tools/$t.py --self-test 2>&1 | tail -1)"
  done
  $py dev/privacy_check.py --self-test | tail -1
done
```

No Python 3.8? `uv python install 3.8` gives you one without touching the system's.

## The rehearsal

```bash
python3 dev/rehearse.py          # --keep leaves the scratch folder for a look
```

It copies this working tree into a scratch template and plays a team's whole story with the real tools: install; a team workspace made from tasks with first-name owners; a teammate joining without a workspace name; open editing; two people taking the same task number; shared and local transcripts; a hand-edited `.gitignore` surviving an update and a sync; a teammate joining from an older Marty with a clashing folder; a second computer; an update that sets a product edit aside; connectors; and the brief. It runs with a throwaway `HOME` and git config, and only local repositories. When you add a feature that touches more than one tool, or more than one person, add a step to it.

## Releasing

Before every push to `main`:

1. All self-tests pass on every supported Python (above).
2. `python3 dev/rehearse.py` passes.
3. `python3 tools/agents.py --check` is clean.
4. `git ls-files me workspaces` prints nothing.
5. **The privacy check**: `python3 dev/privacy_check.py --history origin/main..HEAD` comes back clean, or with only hits you've read and accepted (a made-up fixture name, say). It checks the files you'd commit, every line the new commits add, and their authors and messages. Your private terms list lives **outside the repository**, at `~/.config/marty/private-terms.txt` on your own computer (or wherever `MARTY_PRIVATE_TERMS` points): one word or phrase per line, `re:` for a pattern. Put in your own and your employer's names, colleagues' and clients' names, internal project names, and your work email domain. Never commit it.
6. **Signed commits, from your public identity.** Commit as the account that owns the public repository, with its GitHub noreply email, signed with that account's key, never an employer's identity or key. Check: `git log origin/main..HEAD --format='%h %G? %GK %an <%ae>'` shows `G` or `U` (both mean a good signature; with SSH signing, `U` only means git has no allowed-signers list), your own key's fingerprint, and the right name on every line.
7. Push `main` (a normal, fast-forward push: never force-push `main`), then tag: `git tag -s vX.Y.Z -m "…"` and `git push origin vX.Y.Z`. Note the new tag at the top of this file.
8. **Fresh-clone check**: clone from GitHub into a temp folder, then `python3 tools/scaffold.py me --name "Test Person"`, `python3 tools/scaffold.py workspace acme --name Acme`, `python3 tools/tasks.py add --to acme/ "Try it"`, `python3 tools/tasks.py brief`, `python3 tools/repo.py setup`. The app's repository must stay clean (`git status --porcelain` prints nothing).

## How users get an update, and what must never break

Users run `python3 tools/repo.py update`. It fetches the template and **fast-forwards** their app; a product file they edited is copied to `me/_product-edits/<date>/` first, then restored. So:

- **Never rewrite `main`'s history.** A force-push strands every user: their update stops fast-forwarding.
- **Older Martys keep a way in.** `repo.py adopt OLD_FOLDER` brings data from a Marty that saved data and app in one repository, and `migrate.py` from layouts older still (pre-workspaces). Keep both working; the rehearsal and their self-tests cover them.
- **Data formats only grow.** A task line, `team.md`, `me/settings.md` and the forms must keep reading what older versions wrote. Examples that must keep working:
  - a `team.md` line written as `- jo: Jo Lee (J)` (a handle and an ID letter);
  - lettered task IDs (`DAT-J12`);
  - a team whose `.gitignore` had the raw-transcripts line taken out by hand, before `- transcripts:` existed. It counts as shared, and nothing may ever put that line back in a workspace whose transcripts are shared.

  A format change needs a reader for the old one, a self-test, and a `migrate.py` step if data must move.
- **Team workspaces are shared by people on different versions.** A change to what sync writes, or how files merge, must not break a teammate who hasn't updated yet. For example, a missing merge driver falls back to git's own merge.
- **Users' customisations in `me/`** (`me/templates/`, `me/skills/`) are never touched by an update.

## Never touch users' repositories

As maintainer you work only in this repository. Users' `me/` repositories, their private workspace repositories, and their teams' shared repositories are theirs: never clone, change or push to them, even when you have access.

## Known gaps

Ideas and gaps not built yet, each with why it matters. Move an item into `SPEC.md`'s history when it ships.

- **No live test with Codex or Gemini CLI.** Marty's rules are agent-neutral by construction, but nobody has yet run a real session in each agent. It's the biggest unknown: whether each one reads `AGENTS.md` and its command format as expected.
- **Nothing runs without a session open.** No brief arrives unless someone opens their agent, and nothing is captured from Slack or email between sessions. A scheduled job that syncs and posts each person's brief would close that.
- **No phone or browser view.** Teammates who don't use an agent see nothing. A generated read-only status page in the team repository would help them.
- **`tasks.py move` takes one ID at a time.** Moving many tasks (joining from an older Marty) is one command each.
- **Profiles of teammates under other file names.** Init moves `people/<first-last>.md` to `me/people/`, but a profile saved under another name stays in the shared `people/`.
- **Connector setup steps for Codex and Gemini** come from their documentation as of late 2026. Check them against a real install.
- **No way to turn coaching off.** `coaching: light` saves coaching for the weekly review, but a team that wants project management only has no `off`.
