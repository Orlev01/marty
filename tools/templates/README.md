# Templates

These are blank forms, not your data. When you onboard, or create a workspace, project, person, week, or workstream, `tools/scaffold.py` copies the matching form from here and fills in the names.

**Your real files are not here.** They're in `me/` and `workspaces/`, at the top of your Marty folder, on your own computer. Git never commits those two folders, so GitHub never shows them. This folder is laid out like them, so you can see where each form lands.

**Why some entries are files and some are folders:** lists are files (tasks, decisions, open threads and sources each sit in one file, next to the profile, `workspace.md` or `project.md`); things that each need their own page (people, projects, meetings, workstreams) get a folder with one file per item. A project's `sources/` is a folder because `/marty-reconcile` also keeps snapshots there.

Files named `_README.md` are notes about a template and are never copied.

```
tools/templates/                     ->  your data (on your computer only)
  me/                                ->  me/
    settings.md  values.md  north-star.md  me.md  decisions.md  open-threads.md  ideas/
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

A name in `{braces}` is one item of many: a workspace, a project, a person, a week, a workstream. It's created by its own command, not copied along with its parent. A project gets a `config/` folder only when it needs a command extension.

| What | Created by |
|------|-----------|
| `me/` | `/marty-onboard` (first run) |
| a workspace | `/marty-new-workspace` or `/marty-onboard` |
| a project | `/marty-new-project` or `/marty-onboard` |
| a person | `/marty-onboard`, `/marty-process-transcript`, `/marty-new-workspace`, or `python3 tools/scaffold.py person` (`me` in place of the workspace for someone you know across workspaces) |
| a week | `/marty-plan`, `/marty-review` |
| a workstream | whichever command opens one (`python3 tools/scaffold.py workstream`) |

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
