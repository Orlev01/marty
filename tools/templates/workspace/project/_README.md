# The project form

`/marty-new-project {name}` copies this folder to `workspaces/<ws>/projects/<slug>/` and fills the placeholders. It copies the shared files only: `_README.md` notes and the workstream form (`workstreams/workstream.md`, which has its own command) stay here. A project is usable the moment it exists: status `active`, owned by [client], health `on track`, no target date. Nothing has to be filled in first.

## Built on creation

- `project.md`: status, health, key, dates, goal, milestones, stakeholders, risks, open questions, and the optional coaching check.
- `tasks.md`: empty `## Open` / `## Done`.
- `decisions.md`, `knowledge-map.md` (the workstream index).
- `sources/`: `registry.md`, `state.md`, `pulled/`.

## Asked once, never required

1. **Goal**: one sentence. If [client] skips it, the project still works; `/marty-review` asks again for a missing goal or success criteria, at most once a month.
2. **First tasks**: "What's the next thing that has to happen?" Captured with defaults.
3. **Target date and milestones**: only if they exist.
4. **Coaching check** (kill criteria, payoff): offered, not required. The `commitment-framing` skill runs it when [client] says yes, and again if the project drifts.

## Created on demand

- `workstreams/`: one file per workstream (from `workstreams/workstream.md` in this form), each with a row in `knowledge-map.md`.
- `meetings/`: meeting notes from `/marty-process-transcript` (`{type}-{label}-{date}.md`), with raw transcripts in `meetings/transcripts/` (same base name; may contain sensitive content, so never share one outside the workspace). In a team workspace, raw transcripts stay on each person's computer unless its `team.md` says `- transcripts: shared`.
- `artifacts/`: produced docs: plans, roadmaps, briefs, analyses, diagrams.
- `reports/`: status reports from `/marty-report`.
- `stakeholders/`: people who only matter inside this project. Everyone else lives in the workspace's `people/`.
- `evidence/`: documents copied in from outside (decks, contracts, exports, a handoff from another agent), with a `README.md` manifest. Filing one also files what it settles and asks (`core/project-structure.md`, Sources and evidence).
- `config/`: per-project command extensions, created only when the project needs one (the formats are in `config/_README.md` in this form).
- `operating-mode.md`: only if this project needs different handling. A `- coaching: standard | light` line (it overrides `me/settings.md` for this project only; see `core/coaching-posture.md`), then a `## Posture` section in plain words ("keep it brief, this one's on autopilot").
- `ideas/`: project-scoped ideas, read only when asked.
- `_archive/`: superseded files and archived tasks, kept for reference, never loaded.
