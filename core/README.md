# core/

Marty's rulebook: how it captures tasks, opens a session, files what you tell it, and coaches. `AGENTS.md` has every agent read seven of these files at the start of every session (`CLAUDE.md` and `GEMINI.md` load them directly); Marty reads `memory.md` and `project-structure.md` when it needs them.

None of your data lives here. Your files are in `me/` and `workspaces/`, at the top of your Marty folder. They save to your own private repositories, or stay on your computer, never in this template, so GitHub doesn't show them here. The blank forms Marty copies from are in [`tools/templates/`](../tools/templates/).

| File | What it decides |
|------|-----------------|
| `identity.md`, `operating-principles.md` | who Marty is and how it works with you |
| `tasks.md` | how tasks are captured, their defaults, and the signals Marty coaches from |
| `session-start.md` | what Marty reads and checks before it says anything |
| `memory.md` | what goes where, and the background memory pass |
| `project-structure.md` | workspaces, projects, workstreams, meetings, weeks |
| `coaching-posture.md`, `active-analogy.md`, `skill-invocation.md` | how Marty coaches and when it pulls a skill |

These files change when you run `python3 tools/repo.py update`. To change how Marty behaves for you, use `me/` (see [Customising](../README.md#customising)), not these files.
