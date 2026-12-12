# Project Template

`/marty-new-project {name}` copies this directory to `workspaces/<ws>/projects/{slug}/` and fills the placeholders. It copies the shared files only: `_README.md` notes and per-item `{braced}` templates (like `workstreams/{workstream}.md`) stay here. A project is usable the moment it exists: status `active`, owned by [client], health `on track`, no target date. Nothing has to be filled in first.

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

- `workstreams/`: one file per workstream (from `workstreams/{workstream}.md` in this template), each with a row in `knowledge-map.md`.
- `meetings/`: meeting notes from `/marty-process-transcript` (`{type}-{label}-{date}.md`), with raw transcripts in `meetings/transcripts/` (same base name; may contain sensitive content, never share it).
- `artifacts/`: produced docs: plans, roadmaps, briefs, analyses, diagrams.
- `reports/`: status reports from `/marty-report`.
- `stakeholders/`: people who only matter inside this project. Everyone else lives in the workspace's `people/`.
- `evidence/`: heavy external source documents, with a `README.md` manifest.
- `config/`: per-project command extensions, created only when the project needs one (the formats are in `config/_README.md` in this template).
- `operating-mode.md`: only if this project needs different handling. A `- coaching: standard | light` line (it overrides `me/settings.md` for this project only; see `core/coaching-posture.md`), then a `## Posture` section in plain words ("keep it brief, this one's on autopilot").
- `ideas/`: project-scoped ideas, read only when asked.
- `_archive/`: superseded files and archived tasks, kept for reference, never loaded.
