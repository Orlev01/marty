# Templates

A blank copy of your data tree. The `/marty-*` commands copy from here (through `tools/scaffold.py`) when they create something, and each file sits where its copy will land. Files named `_README.md` are notes about the template and are never copied.

```
core/templates/                          your data (gitignored)
  me/                                ->  me/
    weeks/
      {YYYY}-W{ww}.md                ->  me/weeks/2026-W51.md
  workspaces/
    {workspace}/                     ->  workspaces/acme/
      workspace.md  tasks.md  decisions.md  open-threads.md  sources.md
      people/
        index.md
        {firstname-lastname}.md      ->  workspaces/acme/people/dana-reyes.md
      projects/
        {project}/                   ->  workspaces/acme/projects/website-refresh/
          project.md  tasks.md  decisions.md  knowledge-map.md
          sources/
          workstreams/
            {workstream}.md          ->  workspaces/acme/projects/website-refresh/workstreams/pricing.md
          config/_README.md              the formats for optional command extensions (never copied)
```

A name in `{braces}` is one item of many: a week, a person, a project, a workstream. It's created by its own command, not copied along with its parent. A project gets a `config/` folder only when it needs a command extension.

| What | Created by |
|------|-----------|
| `me/` | `/marty-onboard` (first run) |
| a workspace | `/marty-new-workspace` or `/marty-onboard` |
| a project | `/marty-new-project` or `/marty-onboard` |
| a person | `/marty-onboard`, `/marty-process-transcript`, `/marty-new-workspace`, or `python3 tools/scaffold.py person` (`me` in place of the workspace for someone you know across workspaces) |
| a week | `/marty-plan`, `/marty-review` |
| a workstream | whichever command opens one (`python3 tools/scaffold.py workstream`) |

These files are part of the product: they update with `git pull`, and nothing personal is ever stored here.

**Placeholders** the commands fill in:
- `{Name}`: the human name
- `{slug}`: the folder name
- `{KEY}`: the task-ID prefix
- `{Workspace}`: the workspace's name
- `{kind}`: the workspace kind
- `{date}`: today
- `{YYYY}`, `{ww}`: the ISO year and week

Any other text in `{curly braces}` is a setup prompt: leave it until there's a real answer. The `name: [client]` line in `me/settings.md` is filled in at onboarding; everywhere else, `[client]` is how Marty's own instructions refer to you.

**Changing a template.** Don't edit these files to change how your things start: they're product files, so an edit can make a later `git pull` stop. Copy the file to the same path under `me/templates/` (for example `me/templates/workspaces/{workspace}/projects/{project}/project.md`) and edit the copy; `scaffold.py` uses your copy when one exists. To change one existing project, edit that project.
