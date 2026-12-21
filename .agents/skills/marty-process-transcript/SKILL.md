---
name: marty-process-transcript
description: After a meeting — route the transcript to a project, save it, write the meeting note, capture tasks and decisions, update people
---

Process a meeting transcript into the right project: route it, classify it, save the raw, capture every action as a task, write the meeting note, update people, and log decisions and workstream moves. Project-agnostic; a project's own taxonomy, signals, and post-steps live in its `config/marty-process-transcript.md`. Run: `/marty-process-transcript [project]`.

## Step 1 — Locate the transcript
Find the most recent transcript in the conversation. If there isn't one, check the source settings before asking for a paste: read the `transcript_source_*` keys in `me/settings.md`.
- For each source set to `ask`: list the recent candidates through that connector (Granola: recent meetings via the Granola tools; Google Meet: recent transcript docs in Drive; Notion: recent meeting notes) and offer them. [client] picks one, several, or none. Never process a fetched transcript they didn't pick.
- A source set to `auto`: pull the most recent transcript without asking, but always say what was pulled before processing it.
- A source set to `off` (or a connector that isn't available in this session): never mention it.
- Paste is always available and needs no config; if the sources offer nothing useful, ask [client] to paste.
Extract participants, date, approximate duration.

**Not a meeting?** This command takes the record of a conversation: a transcript (who said what), or notes or a summary of one (a recorder's notes, Notion meeting notes, a summary from chat). A prepared document (a plan, a brief, a spec, a handoff from another agent) isn't one, even under a recorder-style header. For a document, say so in one line, route it as in Step 2, and file it as evidence instead (`core/project-structure.md`, Sources and evidence): save it verbatim into that `evidence/` with `tools/save_transcript.py` as in Step 7 (files that came together go in one dated folder), add its manifest line, then file what it settles and asks. A handoff from another agent also gets its `meetings/agent-{topic}-{date}.md` note (in a team workspace, ending `-{handle}`). Then stop. Given a recording and documents together, process the recording here and file the documents. If you can't tell whether a conversation happened, ask in one line.

**A solo recording** (one person thinking aloud, a dictated plan) is still a transcript: type it `build`, or the project extension's equivalent. One speaker isn't proof it was solo: a room on one microphone, or a call whose other side wasn't captured, shows one speaker too. If the words show other people talking, process it as the meeting it was, and say the transcript is one-sided.

## Step 2 — Route to a project
- If `[project]` is given, use it.
- Otherwise run `python3 tools/tasks.py projects` (each project's goal line, health, next milestone). With several workspaces, settle the workspace first from the participants and topic; the meeting stays inside it. If there's one active project, use it after a sanity check that the transcript actually fits; if it clearly doesn't, flag it. With more than one, **infer**: shortlist from the goal lines, then score the participants and topic against each candidate's `knowledge-map.md` trigger words and its people (the workspace's `people/index.md`, the project's `stakeholders/`). Pick the best match, **state which project and why, and confirm before writing**. A tie or low confidence → ask.
- A meeting about the workspace in general (a 1:1 with a manager that spans projects, a team meeting): route to the workspace itself. Its tasks still go to whichever of the workspace's projects they belong to.
- No projects yet: route to the workspace, and mention `/marty-new-project` once.
- Fits nothing → say so and ask (new project, or out of scope).

**A team workspace** (its folder has a `team.md`; teammates' Martys share it): run `python3 tools/team.py sync {ws}` now, then look in the target's `meetings/` for this meeting (same date, same people or topic, usually filed by a teammate as `…-{their handle}.md`). If it's already filed, don't write a second note or log its decisions again. Read their note, add only the tasks of [client]'s that it missed (Step 8, into [client]'s own list), still save [client]'s transcript (Step 7, which says where it goes) and update [client]'s private profiles (Step 10, `me/people/` only), tell [client] it was already filed and by whom, run `team.py sync {ws}`, and stop.

**A workspace meeting** uses `workspaces/<ws>/` wherever the steps below say the project: the note in its `meetings/`, the transcript in its `meetings/transcripts/`, decisions in its `decisions.md`, and each topic the meeting moved as a dated `**Update (YYYY-MM-DD):**` line in its `open-threads.md` (in place of workstream Logs).

## Step 3 — Load context
Read the workspace's `people/index.md` (and each participant's profile if it exists), the project's `decisions.md` (Active) and `knowledge-map.md` (for a workspace meeting, the workspace's `decisions.md` and `open-threads.md`, Active sections), and **`config/marty-process-transcript.md` if it exists**: the project's type taxonomy, question sets, signal taxonomy, and post-steps. Run `python3 tools/tasks.py list --to {ws}/{p}` (for a workspace meeting, `--workspace {ws}`) so you know what's already open. No extension → use the base behaviour below.

## Step 4 — Classify the type
Base types: `1on1`, `group`, `build` (technical/working session), `discovery` (first substantive meeting with a new stakeholder), `advisory`, `external`. If the project extension defines its own taxonomy and filename prefixes, use those instead.

## Step 5 — Extract the universal buckets (every transcript)
1. **Actions**: who does what, by when. Every one becomes a task in Step 8.
2. **Decisions**: what was settled, and what was explicitly deferred.
3. **State impact**: did anything shift the goal, a milestone, a timeline, a priority, the project's health?
4. **Blockers**: what is actually preventing progress, named precisely.
5. **Wins / solutions**: what's working, built, shipped; worth replicating.
6. **Value / ROI signals**: evidence of value; quote numbers when given.
7. **People intelligence**: how each person thinks, what they care about or fear, how the relationship with [client] is evolving.
If a bucket is empty, write "Nothing surfaced."

## Step 6 — Type-specific additions
If the project extension defines type-specific extraction (e.g. exec positions for a leadership sync, readiness scores for a discovery), apply it. Otherwise skip.

## Step 7 — Name it, and save the raw transcript (deterministic — no model tokens)
The base name is `{type}-{label}-{date}` (label = lastname / firstname / topic; the project extension may override type→prefix mappings). In a team workspace, end it with `-{[client]'s handle}` (from `team.md`), so two people filing the same day never write one file. If a note or transcript with that name already exists, add `-2` before the handle (`{type}-{label}-{date}-2-{handle}`). The transcript, the note, and every task's `src:` use this base name.

Save the transcript exactly as provided to `meetings/transcripts/{base}.md` via `tools/save_transcript.py`. Never retype transcript text through the model.

- Transcript exists as a file → `python3 tools/save_transcript.py --from-file {src} {dest}`
- Transcript was pasted into the conversation → `python3 tools/save_transcript.py --from-session {dest} --anchor-start "{first ~8 words, verbatim}" --anchor-end "{last ~8 words, verbatim}"`. The script pulls the paste straight from the session .jsonl and saves the slice between the anchors inclusive. `--from-session` reads Claude Code's session log, so it's Claude Code only: in another agent, write the file directly, exactly as pasted, and say so.
- Transcript was fetched through a connector (Step 1) → in Claude Code, the same `--from-session` command with anchors: when no pasted message matches, the script searches connector results too, including large ones Claude Code saved to a file. In another agent, write the file directly, as above.

The script prints a byte count and the first/last 80 chars: check they match the transcript's real start and end before moving on. If the script fails or the check looks wrong, fall back to writing the file directly and say so. Transcripts stay in this folder, and go only to the workspace's own private repository, if it has one. In a team workspace, `team.md` says where they go, under `## Settings`:
- `- transcripts: local` (the default): the workspace's `.gitignore` keeps `meetings/transcripts/` on [client]'s computer. Teammates get the note, not the raw words.
- `- transcripts: shared`: the next sync commits the transcript, and every teammate can read the raw words. Say so in Step 13.
- No line: local, unless the workspace's `.gitignore` no longer lists `**/meetings/transcripts/` (someone took it out by hand), which counts as shared.

They may contain sensitive content: never share them beyond the workspace, and redact identifying details if one ever goes anywhere else.

## Step 8 — Capture the tasks
Every action from Step 5, [client]'s and everyone else's, in one batch (`add-batch --file workspaces/.batch.json`, as in `core/tasks.md`). Each gets `src:` set to the base name. Fill `owner`, `due`, and `for` from what was said, and use defaults for the rest. Actions that already exist as tasks get `tasks.py set` / `note` instead of a twin. Tasks completed in the meeting get `tasks.py done`. Keep the IDs the tool prints: the note cites them.

## Step 9 — Write the meeting note
`meetings/{base}.md`. Write only sections that have content:
```
# {Type}: {Name(s)} — {Date}
## Meeting Metadata      [participants, date, duration. **Source transcript:** `transcripts/{base}.md`]
## Conversation Tone     [one paragraph]
## [universal buckets with content]
## [type-specific sections with content]
## Immediate Follow-ups  [the Step 8 task IDs and titles; owners and dates live in tasks.md]
## Key Quotes            [verbatim, weight-bearing]
```

## Step 10 — Update people
For each participant with a profile (the workspace's `people/`, `me/people/`, or the project's `stakeholders/`), update only what changed, in the profile's own sections: relationship to [client], observed patterns, what they care about or fear, a dated line in History of Significant Interactions, current dynamic, how to engage. Never copy tasks into a profile; `tasks.py person` shows them. In a team workspace, a teammate's profile lives in `me/people/` (they can read the workspace's `people/`), and the note itself carries no private reads on teammates. A significant new person: `python3 tools/scaffold.py person {ws} {firstname-lastname} --name "{Full Name}" --role "{role}"`, then fill what the meeting showed.

## Step 11 — Decisions, workstreams, health
**Meetings are not workstreams.** The note is the meeting's record; everything else points to it.
- **Decisions:** each one settled or deferred → an Active entry in the project's `decisions.md` (or the workspace's, for cross-project ones), linking the note.
- **Workstreams:** each one the meeting moved gets a dated Log line linking the note, and a refreshed current-state paragraph if the state changed. If a real new workstream emerged, create it with `python3 tools/scaffold.py workstream {ws}/{p} {slug} --name "…" --triggers "…" --state "…"`, which also adds its knowledge-map row.
- **Health and milestones:** if the meeting changed them, propose the edit to `project.md`. Don't apply it silently.

## Step 12 — Project extensions (post-steps)
If `config/marty-process-transcript.md` defines post-steps (e.g. signal-log extraction), run them following that file. Otherwise skip.

## Step 13 — Confirm
Tell [client]:
- which project it was filed under
- the tasks captured (IDs, [client]'s first)
- decisions logged
- people updated
- the one or two things that actually matter

Name any action [client] must take soon. In a team workspace, run `python3 tools/team.py sync {ws}` last, so teammates get the note and their tasks. If its transcripts are shared, say in a line that the raw transcript went to the team too.

## Principles
- Extract what was said, not what should have been. An empty bucket gets one line.
- People intelligence is often the most valuable output. A quote that reveals how someone thinks beats a list of actions.
- ROI signals decay fast: capture them with dates and numbers.
- The note is a record meant to be useful six months from now, not a form to demonstrate thoroughness.
