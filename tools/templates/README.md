# Templates

These are blank forms, not your data. When you onboard, or create a workspace, project, person, week, or workstream, `tools/scaffold.py` copies the matching form from here and fills in the names. They live in `tools/` because only the scripts there use them.

**Your real files are not here.** They're in `me/` and `workspaces/`, at the top of your Marty folder. They save to private repositories of their own (or stay on your computer), never to this template, so GitHub never shows them here. Each form here is named for what it creates, and the arrows below show where its copy lands.

**Why some entries are files and some are folders:** lists are files (tasks, decisions, open threads and sources each sit in one file, next to `workspace.md` or `project.md`); things that each need their own page (people, projects, meetings, workstreams) get a folder with one file per item. A project's `sources/` is a folder because `/marty-reconcile` also keeps snapshots there.

Files named `_README.md` are notes about a form and are never copied.

```
tools/templates/                ->  what each form becomes (in your Marty)
  profile/                      ->  me/
    settings.md  values.md  north-star.md  me.md  decisions.md  open-threads.md  ideas/
    weeks/week.md               ->  me/weeks/2026-W51.md
  workspace/                    ->  workspaces/acme/
    workspace.md  tasks.md  decisions.md  open-threads.md  sources.md  people/index.md
    people/person.md            ->  workspaces/acme/people/dana-reyes.md
    project/                    ->  workspaces/acme/projects/website-refresh/
      project.md  tasks.md  decisions.md  knowledge-map.md  sources/
      workstreams/workstream.md ->  workspaces/acme/projects/website-refresh/workstreams/pricing.md
      config/_README.md             the formats for optional command extensions (never copied)
```

The project form sits inside the workspace form, as your projects sit inside a workspace. A project, a person, a week and a workstream are each made by their own command, never copied along with the form they sit in, so a new workspace starts with no projects and no people. A project gets a `config/` folder only when it needs a command extension.

| Form | Becomes | Created by |
|------|---------|-----------|
| `profile/` | `me/` | `/marty-onboard` (first run) |
| `workspace/` | a workspace | `/marty-new-workspace` or `/marty-onboard` |
| `workspace/project/` | a project | `/marty-new-project` or `/marty-onboard` |
| `workspace/people/person.md` | a person | `/marty-onboard`, `/marty-process-transcript`, `/marty-new-workspace`, or `python3 tools/scaffold.py person` (`me` in place of the workspace for someone you know across workspaces) |
| `profile/weeks/week.md` | a week | `/marty-plan`, `/marty-review` |
| `workspace/project/workstreams/workstream.md` | a workstream | whichever command opens one (`python3 tools/scaffold.py workstream`) |

**Placeholders** the commands fill in:
- `{Name}`: the human name
- `{slug}`: the folder name
- `{KEY}`: the task-ID prefix
- `{Workspace}`: the workspace's name
- `{kind}`: the workspace kind
- `{date}`: today
- `{YYYY}`, `{ww}`, `{monday}`, `{sunday}`: the ISO year and week, and its first and last day

Any other text in `{curly braces}` is a setup prompt: leave it until there's a real answer. The `name: [client]` line in `me/settings.md` is filled in at onboarding; everywhere else, `[client]` is how Marty's own instructions refer to you.

**Changing a form.** Don't edit these files to change how your things start: they're product files, so an edit can make a later update stop. Copy the file to the same path under `me/templates/` (for example `me/templates/workspace/project/project.md`) and edit the copy; `scaffold.py` uses your copy when one exists. To change one existing project, edit that project.

**Copies under the old names.** Before 14 December 2026 the forms were named like your folders. `scaffold.py` skips any copy in `me/templates/` that still uses those names, and lists it each time it runs. Move each file, not its folder (moving `workspaces/{workspace}/` whole would carry `projects/{project}/` along under its old name), then delete the emptied old folders:

| Old path in `me/templates/` | New path in `me/templates/` |
|---|---|
| `me/<path>` | `profile/<path>` |
| `me/weeks/{YYYY}-W{ww}.md` | `profile/weeks/week.md` |
| `workspaces/{workspace}/<path>` | `workspace/<path>` |
| `workspaces/{workspace}/people/{firstname-lastname}.md` | `workspace/people/person.md` |
| `workspaces/{workspace}/projects/{project}/<path>`, or `project/<path>` | `workspace/project/<path>` |
| `workspaces/{workspace}/projects/{project}/workstreams/{workstream}.md` | `workspace/project/workstreams/workstream.md` |
