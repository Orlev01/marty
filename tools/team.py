#!/usr/bin/env python3
"""Marty team tool: set up, join, check, and sync a workspace that several people's Martys share.

A team workspace is an ordinary workspace folder that is also its own git repository, cloned into
each person's Marty at workspaces/<ws>/. The Marty folder's own repository (the app) leaves
workspaces/ out, so updating Marty never touches it. Its team.md lists the people, one line each:

    ## Members
    - Dana Reyes                known by the slug of their name: their task files are tasks/dana-reyes.md
    ## Former members
    - Sam Hill                  someone who left

Each person's new tasks go in their own files (tasks/<handle>.md, in the workspace and in each
project). IDs are plain (DAT-12); if two people take the same number before syncing, sync renumbers
the new task that wasn't shared yet, and says so. Anyone may change any task
where it stands, and anything else in the workspace: git records who changed what, and sync names
the tasks of yours a teammate changed. Task lists merge task by task and decisions.md entry by
entry (a merge driver this tool sets up), so only two different edits to one task or one decision
conflict. Nothing private belongs in the repository: each person's me/ stays outside it, with their
profiles of teammates and their own settings for the workspace (me/workspaces/<ws>.md, whose
`- repo:` line lets their other computers fetch it).

    python3 tools/team.py init WS --member "Dana Reyes" --member "Jo Lee" [--transcripts shared] [--apply]
        Turn an existing workspace into a team workspace. Shows the plan; --apply does it: moves
        your task lists into tasks/<you>.md (IDs unchanged), makes you the lead of each project,
        moves your profiles of teammates to me/people/ (unlinking them), moves your role,
        reporting, calendar, DMs, and coaching level to me/workspaces/WS.md, turns owner: and for:
        names (first names, full names, profile slugs, me) into members' handles in every task, open
        or closed, listing any it can't match, writes the repo's .gitignore (--transcripts shared
        leaves raw transcripts in), runs git init, and writes team.md last, with the workspace's
        name and the transcripts setting under ## Settings. Refuses a workspace that already has git history, which would be shared with it.
    python3 tools/team.py join URL [WS]
        Clone a teammate's team workspace into workspaces/WS. Without WS, the name its team.md records
        (- workspace: acme); with none recorded, it refuses and asks for one rather than guess. Checks
        that team.md lists you, and starts your me/workspaces/WS.md (with its repo line). Your own
        folder of that name stops it: set it aside first.
    python3 tools/team.py set-aside WS [--apply]
        Your own workspace has the team's name (you tracked this work before joining): rename it to
        WS-old and give its keys, and every ID in it, a letter O on the end (ACM-12 reads ACMO-12),
        so nothing clashes with the team's once you join. Shows the plan; --apply does it.
    python3 tools/team.py settings WS [--transcripts shared|local]
        Record the workspace's name in team.md (## Settings), and set whether raw meeting
        transcripts are shared (committed for everyone) or local (each stays on its own computer,
        the default). A .gitignore whose transcripts line was taken out by hand counts as shared.
    python3 tools/team.py remote WS URL [--confirm-private]
        Point the team workspace at its shared repository, once it's checked private and reachable.
    python3 tools/team.py status [WS]
        Who you are, the people, and the repo's state.
    python3 tools/team.py sync [WS] [--no-push]
        Commit your changes, pull, push, and say what teammates changed: the tasks of yours they
        changed, and anything that steers every member's Marty (skills/, team.md, AGENTS.md,
        CLAUDE.md, a project's config/ or operating-mode.md). Refuses only a shared tasks.md, an
        ID used twice, and a profile of a teammate in the shared people/.
    python3 tools/team.py share-project WS/PROJECT --as NEWWS --member "Full Name" ... [--apply]
        Move one project into a team workspace of its own (its own repository), to share just that
        project with someone outside the team. Shows the plan; --apply does it.
    python3 tools/team.py resolve WS PATH... [--theirs | --drop]
        Settle a file a sync couldn't merge line by line (deleted on one side, or not plain text):
        keep yours, take the other side's, or let it go.
    python3 tools/team.py restore WS PATH...
        Undo uncommitted changes to these files (back to the last sync; a new file is deleted).

Python 3.8+ and git, no other dependencies. Self-test: python3 tools/team.py --self-test
"""
from __future__ import annotations

import argparse
import os
import re
import shlex
import shutil
import subprocess
import sys
import tempfile
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import tasks  # noqa: E402  (team.md, task parsing, settings)

REPO = tasks.REPO
GITIGNORE = [
    "# Kept on each person's machine, never shared (written by tools/team.py)",
    ".tasks.lock", ".tasks-*.tmp", ".batch*.json", "**/sources/state.md", "**/sources/pulled/",
    "sources-state.md", "**/meetings/transcripts/", "**/ideas/", ".DS_Store",
]
STEERING = ("skills/", "team.md", "CLAUDE.md", "AGENTS.md", "GEMINI.md", ".claude/", ".gemini/", ".agents/", "config/",
            "operating-mode.md")
PERSONAL_SECTIONS = ("your role", "reporting")             # workspace.md headings, matched whole
PERSONAL_SOURCES = re.compile(r"\b(calendars?|dms?|direct messages)\b", re.I)  # sources.md headings
EMPTY_TREE = "4b825dc642cb6eb9a060e54bf8d69288fbee4904"     # git's empty tree: the base of a first commit


class Refuse(Exception):
    pass


def rel(p) -> str:
    try:
        return str(Path(p).relative_to(REPO))
    except ValueError:
        return str(p)


def git(wsdir: Path, *args, check: bool = True, timeout: int = 120) -> subprocess.CompletedProcess:
    env = dict(os.environ, GIT_TERMINAL_PROMPT="0")  # never hang on a password prompt
    try:
        r = subprocess.run(["git", "-c", "core.quotePath=false", "-C", str(wsdir)] + list(args),
                           capture_output=True, env=env,
                           timeout=timeout, encoding="utf-8", errors="surrogateescape")
    except FileNotFoundError:
        raise Refuse("git isn't installed")
    except subprocess.TimeoutExpired:
        raise Refuse(f"git {args[0]} took more than {timeout}s (network?): try again")
    if check and r.returncode != 0:
        raise Refuse(f"git {' '.join(args)}: {(r.stderr or r.stdout).strip()}")
    return r


def read(p: Path) -> str:
    return p.read_text(encoding="utf-8", errors="surrogateescape")


def write(p: Path, text: str):
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(text, encoding="utf-8", errors="surrogateescape")


def team_workspaces(only: str | None = None) -> list:
    out = [c for c in tasks.containers() if c.kind == "workspace" and c.team]
    if only:
        out = [c for c in out if c.slug == only]
        if not out:
            raise Refuse(f"no team workspace '{only}' (a team workspace has a team.md)")
    return out


def sections(text: str) -> list:
    """[(heading or None, block)] split at `## ` headings; the blocks join back to the text."""
    out, cur, head = [], [], None
    for line in text.splitlines(keepends=True):
        if line.startswith("## "):
            out.append((head, "".join(cur)))
            cur, head = [line], line[3:].strip()
        else:
            cur.append(line)
    out.append((head, "".join(cur)))
    return out


# ── init ────────────────────────────────────────────────────────────────────

def parse_member(raw: str) -> tuple:
    """--member "Full Name": the person is known by the slug of their name (dana-reyes)."""
    name = " ".join(str(raw).split())
    h = tasks.person_key(name)
    if ":" in name or "(" in name or ")" in name:
        raise Refuse(f"--member '{raw}': give just the person's first and last name, e.g. --member \"Jo Lee\"")
    if len(name.split()) < 2:
        raise Refuse(f"--member '{raw}': give a first and last name, so the person is known as first-last")
    if not tasks.HANDLE_RE.fullmatch(h):
        raise Refuse(f"--member '{raw}': a name of letters, spaces and hyphens, starting with a letter")
    return h, name, ""


def link_re(slug: str):
    """A markdown link to a profile, from anywhere in the workspace: [Name](../../people/slug.md)."""
    return re.compile(r"\[([^\]\n]+)\]\((?:\.\./)*(?:people/)?" + re.escape(slug) + r"\.md\)")


def team_text(ws_name: str, members: list, slug: str = "", transcripts: str = "local") -> str:
    settings = (f"## Settings\n\n- workspace: {slug}\n- transcripts: {transcripts}\n\n" if slug else "")
    return (f"# Team — {ws_name}\n\n"
            "Who shares this workspace, one line each: `- Full Name`. Marty knows each person by the slug of "
            "their name (dana-reyes): it names their task files (tasks/dana-reyes.md) and fills owner: fields. "
            "Someone who leaves moves to Former members. Settings: `workspace` is the folder name teammates "
            "join as; `transcripts` is `local` (raw meeting transcripts stay on each computer) or `shared` "
            "(committed here for everyone); change it with python3 tools/team.py settings. See "
            "core/project-structure.md (Team workspaces).\n\n" + settings +
            "## Members\n\n" + "".join(f"- {name}\n" for _, name, _ in members) + "\n## Former members\n\n")


def name_resolver(wsdir: Path, team, me: str):
    """A function from an owner: or for: value to a member's handle, or None: `me`, a handle, a full
    name, a first name only one member has, or the slug of a profile in the workspace's people/."""
    profiles = {}
    for f in sorted((wsdir / "people").glob("*.md")):
        name = tasks.read_meta(f)[1]
        h = team.canon(name) if name and f.stem != "index" else None
        if h:
            profiles[f.stem] = h

    def resolve(v):
        k = tasks.person_key(v)
        if k == "me":
            return me
        return team.canon(v) or profiles.get(k)
    return resolve


def convert_names(text: str, resolve, person: str) -> tuple:
    """(new text, tasks changed, Counter of values that name no member) for one task list: every task,
    open or closed, gets member handles in owner: and for:, and no owner where it's the file's person."""
    lines, nl, bom = tasks.split_text(text)
    changed, unknown = 0, Counter()
    for start, _e, _i, _c, _tid, _title, fields, _sec in tasks.scan_lines(lines):
        line = lines[start]
        new = line
        for key in ("owner", "for"):
            v = fields.get(key)
            if not v:
                continue
            h = resolve(v)
            if not h:
                unknown[f"{key}:{v}"] += 1
                continue
            token = f"{key}:{v}"
            repl = "" if key == "owner" and h == person else f"{key}:{h}"
            at = new.rfind(token)
            if at >= 0 and repl != token:
                new = (new[:at] + repl if repl else new[:at].rstrip(" ")) + new[at + len(token):]
        if new != line:
            lines[start] = new
            changed += 1
    return ("\ufeff" if bom else "") + nl.join(lines) + nl, changed, unknown


def plan_init(a) -> tuple:
    wsdir = REPO / "workspaces" / a.ws
    if not (wsdir / "workspace.md").is_file():
        raise Refuse(f"no workspace '{a.ws}' (workspaces/{a.ws}/workspace.md)")
    if (wsdir / "team.md").exists():
        raise Refuse(f"{a.ws} is already a team workspace (see: python3 tools/team.py status {a.ws})")
    if (wsdir / ".git").exists() and git(wsdir, "rev-parse", "-q", "--verify", "HEAD", check=False).returncode == 0:
        raise Refuse(f"{rel(wsdir)} is already a git repository with history, and every past version in it "
                     "would be shared with the team. Move its .git folder somewhere private (it's your "
                     "backup), then run init again")
    members = [parse_member(m) for m in a.member or []]
    if len(members) < 2:
        raise Refuse("a team needs at least two --member entries, you included")
    for i, (h, name, _) in enumerate(members):
        if any(h == o[0] for o in members[:i]):
            raise Refuse(f"{name} is listed twice")
    ws_name = tasks.read_meta(wsdir / "workspace.md")[1] or a.ws
    transcripts = getattr(a, "transcripts", None) or "local"
    text = team_text(ws_name, members, a.ws, transcripts)
    team = tasks.Team(wsdir / "team.md", text)
    me = team.me
    if not me:
        raise Refuse("none of the members matches the name in me/settings.md: include yourself, or add "
                     "`- handle: <your handle>` to me/settings.md")
    steps = []
    lists = [wsdir] + [p for p in sorted((wsdir / "projects").glob("*")) if p.is_dir()
                       and not p.name.startswith(("_", ".")) and (p / "project.md").is_file()]
    resolve, unknown = name_resolver(wsdir, team, me), Counter()
    sources = [d / "tasks.md" for d in lists] + [d / "_archive" / "tasks-done.md" for d in lists] + \
        sorted((wsdir / "projects" / "_archive").glob("*/tasks.md"))
    for f in [x for x in sources if x.is_file()]:
        new, n, unk = convert_names(read(f), resolve, me)
        unknown += unk
        if n:
            steps.append((f"{rel(f)}: owner: and for: name team members by handle in {n} task(s) (you as owner "
                          "in your own list is left blank)", lambda f=f, t=new: write(f, t)))
    if unknown:
        steps.append(("note: these owner: and for: values name no one on the team, so they stay as they are "
                      "(a client, say; fix any that are a teammate written another way): "
                      + ", ".join(f"{k} ({n})" for k, n in sorted(unknown.items())), lambda: None))
    for d in lists:
        src, dest = d / "tasks.md", d / "tasks" / f"{me}.md"
        if src.exists():
            if dest.exists():
                raise Refuse(f"{rel(dest)} already exists: move {rel(src)}'s tasks into it by hand")
            steps.append((f"move {rel(src)} -> {rel(dest)} (your tasks; IDs unchanged)",
                          lambda s=src, t=dest: (t.parent.mkdir(parents=True, exist_ok=True), s.rename(t))))
        pm = d / "project.md"
        if d != wsdir and not re.search(r"^- lead:", read(pm), re.M):
            steps.append((f"{rel(pm)}: you're its lead (- lead: {me})", lambda p=pm: set_lead(p, me)))
    me_people = REPO / "me" / "people"
    for h, name, _ in members:
        if h == me:
            continue
        slug = tasks.person_key(name)
        prof = wsdir / "people" / f"{slug}.md"
        if not prof.exists():
            continue
        if (me_people / f"{slug}.md").exists():
            raise Refuse(f"{rel(prof)} and {rel(me_people / (slug + '.md'))} both exist: merge them into the "
                         "me/people/ one by hand and delete the workspace copy (teammates would read it)")
        steps.append((f"move your profile of {name} to {rel(me_people / (slug + '.md'))}, private, and "
                      "unlink it in the workspace", lambda p=prof, s=slug: move_profile(p, me_people, s, wsdir)))
    mine = REPO / "me" / "workspaces" / f"{a.ws}.md"
    if mine.exists():
        steps.append((f"note: {rel(mine)} exists already: move your role, reporting, calendar and DMs into it "
                      "by hand", lambda: None))
    else:
        moving, staying = personal_headings(wsdir)
        steps.append((f"move to {rel(mine)}, private (teammates' Martys would read them as their own person's): "
                      + (", ".join(moving) or "nothing found") + ", and any coaching: line in a project's "
                      "operating-mode.md", lambda: move_settings(wsdir, a.ws, ws_name, mine)))
        if staying:
            steps.append(("note: these sources.md sections stay shared, so move any DMs of yours in them to "
                          f"{rel(mine)} by hand: " + ", ".join(staying), lambda: None))
    gi = wsdir / ".gitignore"
    steps.append((f"{'add to' if gi.exists() else 'write'} {rel(gi)}: "
                  + ("ideas/, and lock and source-state files stay on each machine; raw transcripts are shared"
                     if transcripts == "shared" else "raw transcripts, ideas/, and lock and source-state files "
                     "stay on each machine (--transcripts shared would share transcripts)"),
                  lambda: write_gitignore(gi, transcripts)))
    if not (wsdir / ".git").exists():
        steps.append((f"git init {rel(wsdir)} (its own repository, branch main; none of this Marty's "
                      "history goes with it)", lambda: git_init(wsdir)))
    if marty_repo():
        steps.append((f"leave {rel(wsdir)} out of this Marty's own repository from now on (it has its own)",
                      lambda: keep_out_of_marty_repo(wsdir)))
    steps.append((f"write {rel(wsdir / 'team.md')}: " + ", ".join(f"{n} ({h})" for h, n, _ in members),
                  lambda: write(wsdir / "team.md", text)))  # last: until it exists, init can run again
    return wsdir, me, steps


def set_lead(pm: Path, me: str):
    text = read(pm)
    new, n = re.subn(r"^- owner:[ \t]*me\b.*$", f"- lead: {me}", text, count=1, flags=re.M)
    if not n:
        new, n = re.subn(r"^(- status:.*)$", lambda m: m.group(1) + f"\n- lead: {me}", text, count=1, flags=re.M)
    if not n:
        new = re.sub(r"\A(# [^\n]*\n)", lambda m: m.group(1) + f"\n- lead: {me}\n", text, count=1)
    write(pm, new)


def move_profile(prof: Path, me_people: Path, slug: str, wsdir: Path):
    me_people.mkdir(parents=True, exist_ok=True)
    shutil.move(str(prof), str(me_people / f"{slug}.md"))
    idx = wsdir / "people" / "index.md"
    line = None
    if idx.exists():
        lines = read(idx).splitlines()
        hit = [l for l in lines if f"({slug}.md)" in l]
        if hit:
            line = hit[0]
            write(idx, "\n".join(l for l in lines if l not in hit) + "\n")
    mi = me_people / "index.md"
    if line:
        if mi.exists():
            text = read(mi)
            if f"({slug}.md)" not in text:
                write(mi, text.rstrip("\n") + "\n" + line + "\n")
        else:
            write(mi, f"# People\n\n{line}\n")
    for f in sorted(wsdir.rglob("*.md")):  # found now, after the earlier steps have moved files
        if ".git" in f.parts or "transcripts" in f.parts:
            continue
        text = read(f)
        new = link_re(slug).sub(lambda m: m.group(1), text)
        if new != text:
            write(f, new)


def personal_section(head: str | None, which: str) -> bool:
    if not head:
        return False
    if which == "workspace":
        return re.sub(r"\(.*?\)", "", head).strip().lower() in PERSONAL_SECTIONS
    return bool(PERSONAL_SOURCES.search(head))


def personal_headings(wsdir: Path) -> tuple:
    """([headings that move to me/workspaces/], [sources.md headings that stay shared])."""
    moving, staying = [], []
    for name, which in (("workspace.md", "workspace"), ("sources.md", "sources")):
        f = wsdir / name
        for head, _ in sections(read(f)) if f.exists() else []:
            if personal_section(head, which):
                moving.append(f"{name} '{head}'")
            elif head and which == "sources" and not head.lower().startswith("how "):
                staying.append(f"'{head}'")
    return moving, staying


def move_settings(wsdir: Path, ws: str, ws_name: str, dest: Path):
    """[client]'s own parts of the workspace go private: workspace.md's Your Role and Reporting,
    sources.md's DMs and calendar, and a coaching: line in a project's operating-mode.md."""
    out = [f"# {ws_name} — your own settings\n\n",
           "Yours alone, for this team workspace: teammates' Martys read its shared files as their own "
           "person's, so these live here. Marty reads this file at session start in place of those parts "
           "of workspace.md and sources.md (core/project-structure.md, Team workspaces).\n\n"]
    wm = wsdir / "workspace.md"
    kept = []
    for head, block in sections(read(wm)):
        if personal_section(head, "workspace"):
            out.append(block.rstrip("\n") + "\n\n")
            kept.append(f"## {head}\n\nEach member keeps theirs in their own `me/workspaces/{ws}.md`.\n\n")
        else:
            kept.append(block)
    write(wm, "".join(kept).rstrip("\n") + "\n")
    sm = wsdir / "sources.md"
    if sm.exists():
        kept, moved = [], []
        for head, block in sections(read(sm)):
            if personal_section(head, "sources"):
                moved.append(block.rstrip("\n") + "\n\n")
            else:
                kept.append(block)
        if moved:
            out.append("## Calendar and DMs\n\nFrom the workspace's sources.md.\n\n")
            out += [re.sub(r"\A## ", "### ", b) for b in moved]
            kept.insert(1, f"## Calendar and DMs\n\nEach member's are in their own `me/workspaces/{ws}.md`.\n\n")
            write(sm, "".join(kept).rstrip("\n") + "\n")
    coaching = []
    for om in sorted((wsdir / "projects").glob("*/operating-mode.md")):
        text = read(om)
        lines = text.splitlines()
        hit = [l for l in lines if re.match(r"^[-*]\s+coaching:", l.strip())]
        if hit:
            coaching.append(f"- {om.parent.name}: {hit[0].strip()[2:].strip()}")
            write(om, "\n".join(l for l in lines if l not in hit) + "\n")
    if coaching:
        out.append("## Coaching\n\nYour coaching level for work in this workspace, by project.\n\n"
                   + "\n".join(coaching) + "\n")
    write(dest, "".join(out).rstrip("\n") + "\n")


TRANSCRIPTS_LINE = "**/meetings/transcripts/"
SHARED_NOTE = "# Raw meeting transcripts are shared with the team here (team.md: - transcripts: shared)"


def write_gitignore(gi: Path, transcripts: str = "local"):
    """The repository's .gitignore. With transcripts shared, raw transcripts are committed like any
    other file, so their line is never added (and a note says why)."""
    have = read(gi).splitlines() if gi.exists() else []
    want = [l for l in GITIGNORE if not (transcripts == "shared" and l == TRANSCRIPTS_LINE)]
    if transcripts == "shared" and SHARED_NOTE not in have:
        want.append(SHARED_NOTE)
    missing = [l for l in want if l not in have]
    if missing:
        write(gi, "\n".join(have + ([""] if have else []) + missing) + "\n")


def transcripts_mode(wsdir: Path) -> str:
    """'shared' or 'local': team.md's `- transcripts:` setting. Without one, a .gitignore that no longer
    keeps transcripts out (someone took the line out on purpose; every init wrote it) means shared."""
    t = tasks.team_of(wsdir)
    v = (t.settings.get("transcripts", "") if t else "").lower()
    if v in ("shared", "local"):
        return v
    gi = wsdir / ".gitignore"
    return "shared" if gi.exists() and TRANSCRIPTS_LINE not in read(gi).splitlines() else "local"


def set_team_settings(wsdir: Path, values: dict) -> list:
    """Write `- key: value` lines into team.md's ## Settings (added above ## Members if missing).
    Returns what changed."""
    path = wsdir / "team.md"
    lines = read(path).splitlines()
    head = next((i for i, l in enumerate(lines) if l.strip().lower().startswith("## setting")), None)
    if head is None:
        at = next((i for i, l in enumerate(lines) if l.strip().lower().startswith("## member")), len(lines))
        lines[at:at] = ["## Settings", "", ""]
        head = at
    changed = []
    for k, v in values.items():
        end = head + 1
        while end < len(lines) and not lines[end].startswith("## "):
            end += 1
        hit = next((i for i in range(head + 1, end) if re.match(rf"[-*]\s+{re.escape(k)}:", lines[i].strip())), None)
        line = f"- {k}: {v}"
        if hit is not None:
            if lines[hit].strip() != line:
                lines[hit] = line
                changed.append(line)
        else:
            at = end
            while at > head + 2 and not lines[at - 1].strip():
                at -= 1
            lines.insert(at, line)
            changed.append(line)
    text = "\n".join(lines).rstrip("\n") + "\n"
    text = re.sub(r"\n{3,}", "\n\n", text)
    write(path, text)
    tasks._TEAM_CACHE.clear()
    return changed


def cmd_settings(a) -> int:
    """Record the workspace's name, and set whether raw transcripts are shared."""
    c = team_workspaces(a.ws)[0]
    wsdir = c.dir
    want = {}
    t = tasks.team_of(wsdir)
    if not t.settings.get("workspace"):
        want["workspace"] = c.slug
    now = transcripts_mode(wsdir)
    if a.transcripts:
        want["transcripts"] = a.transcripts
    elif not t.settings.get("transcripts"):
        want["transcripts"] = now  # write down what's true now, so nothing guesses later
    changed = set_team_settings(wsdir, want) if want else []
    mode = want.get("transcripts", now)
    gi = wsdir / ".gitignore"
    have = read(gi).splitlines() if gi.exists() else []
    if mode == "shared":
        keep = [l for l in have if l != TRANSCRIPTS_LINE]
        if SHARED_NOTE not in keep:
            keep.append(SHARED_NOTE)
        if keep != have:
            write(gi, "\n".join(keep).strip("\n") + "\n")
    else:
        keep = [l for l in have if l != SHARED_NOTE]
        if keep != have:
            write(gi, "\n".join(keep).strip("\n") + "\n")
        write_gitignore(gi, "local")
    print(f"{c.slug}: workspace name {t.settings.get('workspace') or c.slug}; raw transcripts {mode}"
          + (" (shared with the team)" if mode == "shared" else " (each stays on its own computer)"))
    for line in changed:
        print(f"  team.md: {line}")
    if a.transcripts == "local" and now == "shared":
        print("  Transcripts already in the repository stay there; new ones stay on each computer.")
    if a.transcripts == "shared" and now == "local":
        waiting = [f for f in wsdir.glob("**/meetings/transcripts/*") if f.is_file()]
        print(f"  Raw transcripts already on this computer ({len(waiting)}) go to the team at your next sync, and "
              "each teammate's at theirs: anyone who'd rather keep one should move it out of meetings/transcripts/ "
              "first.")
    if changed or read(gi).splitlines() != have:
        print(f"  Teammates get this at their next sync: python3 tools/team.py sync {c.slug}")
    return 0


def git_init(wsdir: Path):
    git(wsdir, "init", "-q")
    git(wsdir, "symbolic-ref", "HEAD", "refs/heads/main")
    merge_setup(wsdir)


def marty_repo() -> bool:
    """Is this Marty folder itself a git repository (its own, not one it happens to sit inside)?"""
    r = git(REPO, "rev-parse", "--show-toplevel", check=False)
    return r.returncode == 0 and Path(r.stdout.strip()).resolve() == REPO.resolve()


def keep_out_of_marty_repo(wsdir: Path) -> list:
    """Leave a team workspace out of this Marty's own repository: its name goes in
    workspaces/.gitignore (a file of the person's, shared by their computers, never the product's
    .gitignore), and if the repository tracks the folder, it's untracked (the files stay on disk).
    Returns what it did."""
    if not marty_repo():
        return []
    try:
        relp = wsdir.relative_to(REPO)
    except ValueError:
        raise Refuse(f"{wsdir} isn't inside this Marty's workspaces/ folder")
    if relp.parent != Path("workspaces"):
        raise Refuse(f"{relp} isn't a workspace folder (workspaces/<name>)")
    name, gi = relp.name, REPO / "workspaces" / ".gitignore"
    tracked = bool(git(REPO, "ls-files", "--", f"workspaces/{name}").stdout.strip())
    if not tracked and git(REPO, "check-ignore", "-q", f"workspaces/{name}", check=False).returncode == 0:
        return []  # the Marty folder's own repository already leaves every workspace out
    have = read(gi).splitlines() if gi.exists() else []
    did = []
    if f"/{name}/" not in have:
        head = [] if have else ["# Team workspaces: each is a git repository of its own, shared with the team, so it",
                                "# isn't part of this Marty's repository (tools/team.py, tools/repo.py)."]
        write(gi, "\n".join(have + head + [f"/{name}/"]) + "\n")
        did.append("listed in workspaces/.gitignore, so this Marty's repository leaves it out on every computer of yours")
    if git(REPO, "ls-files", "--", f"workspaces/{name}").stdout.strip():
        git(REPO, "rm", "-r", "--cached", "-q", "--", f"workspaces/{name}")
        did.append("no longer tracked by this Marty's repository (the files stay; the next "
                   "`python3 tools/repo.py sync` records it)")
    return did


def record_repo(ws: str, url: str):
    """me/workspaces/<ws>.md keeps `- repo: <url>`: the list a second computer rebuilds everything
    from (python3 tools/repo.py restore)."""
    f = REPO / "me" / "workspaces" / f"{ws}.md"
    line = f"- repo: {url}"
    if f.exists():
        text = read(f)
        if re.search(r"^- repo:.*$", text, re.M):
            text = re.sub(r"^- repo:.*$", lambda _: line, text, count=1, flags=re.M)
        else:
            parts = text.rstrip("\n").split("\n\n", 2)
            text = "\n\n".join(parts[:2] + [line] + parts[2:])
    else:
        name = tasks.read_meta(REPO / "workspaces" / ws / "workspace.md")[1] or ws
        text = f"# {name} — your own settings\n\nYours alone, for this workspace (core/project-structure.md).\n\n{line}"
    write(f, text.rstrip("\n") + "\n")


def listed_as_team(name: str) -> bool:
    gi = REPO / "workspaces" / ".gitignore"
    return gi.exists() and f"/{name}/" in read(gi).splitlines()


def cmd_init(a) -> int:
    wsdir, me, steps = plan_init(a)
    print(f"Team workspace {a.ws}: you are {me}.")
    for desc, _ in steps:
        print(f"  - {desc}")
    if not a.apply:
        print("Nothing changed yet: run the same command with --apply.")
        return 0
    for desc, fn in steps:
        fn()
    print("Done. Next: create a completely empty private repository (GitHub or similar) that every member can "
          "reach, then:\n"
          f"  python3 tools/team.py remote {a.ws} <url>\n"
          f"  python3 tools/team.py sync {a.ws}\n"
          f"Each teammate then runs, in their own Marty: python3 tools/team.py join <url> {a.ws}")
    return 0


# ── your own older copy of a team's workspace ──────────────────────────────

def cmd_set_aside(a) -> int:
    """Rename your own workspace that has the team workspace's name to <ws>-old, giving its keys (and
    every ID in it) a letter O on the end, so its tasks never clash with the team's once you join."""
    src = REPO / "workspaces" / a.ws
    if not (src / "workspace.md").is_file():
        raise Refuse(f"no workspace '{a.ws}' (workspaces/{a.ws}/workspace.md)")
    if (src / "team.md").exists():
        raise Refuse(f"{a.ws} is a team workspace: there's nothing of yours to set aside")
    new, n = f"{a.ws}-old", 2
    while (REPO / "workspaces" / new).exists():
        new, n = f"{a.ws}-old-{n}", n + 1
    dest = REPO / "workspaces" / new
    boxes = [c for c in tasks.containers(include_archived=True)
             if c.dir.resolve() == src.resolve() or src.resolve() in c.dir.resolve().parents]
    taken = {c.key for c in tasks.containers(include_archived=True)}
    rekey = {}
    for c in sorted(boxes, key=lambda c: c.key):
        cand, i = (c.key + "O")[:10] if len(c.key) < 10 else c.key[:9] + "O", 2
        while cand in taken or cand in rekey.values():
            cand, i = (c.key[:10 - len(str(i)) - 1] + "O" + str(i)), i + 1
        rekey[c.key] = cand
    print(f"Set aside workspaces/{a.ws}: it becomes workspaces/{new}, so the team's {a.ws} can join beside it.")
    for k, v in rekey.items():
        print(f"  - key {k} becomes {v}, and its IDs with it ({k}-12 reads {v}-12)")
    mine = REPO / "me" / "workspaces" / f"{a.ws}.md"
    if mine.exists():
        print(f"  - me/workspaces/{a.ws}.md becomes me/workspaces/{new}.md")
    if not a.apply:
        print("Nothing changed yet: run the same command with --apply.")
        return 0
    shutil.move(str(src), str(dest))
    if mine.exists():
        shutil.move(str(mine), str(mine.with_name(f"{new}.md")))
    for f in sorted(dest.rglob("*.md")):
        text = read(f)
        out = text
        for k in sorted(rekey, key=len, reverse=True):
            out = re.sub(rf"(?m)^(\s*[-*]\s+key:\s*){re.escape(k)}\b", lambda m, v=rekey[k]: m.group(1) + v, out)
            out = re.sub(rf"\b{re.escape(k)}-(?=[A-Z]?\d)", rekey[k] + "-", out)
        if out != text:
            write(f, out)
    tasks._TEAM_CACHE.clear()
    print(f"Done: workspaces/{new}. Next: python3 tools/team.py join <url> {a.ws}; then move your open tasks across "
          f"(python3 tools/tasks.py move ID --to {a.ws}/<project>), merge client profiles into the team's people/, "
          f"keep profiles of teammates in me/people/, and archive workspaces/{new} (/marty-team, join).")
    return 0


# ── one project, shared with someone outside the team ──────────────────────

def cmd_share_project(a) -> int:
    """Move a project into a team workspace of its own: GitHub grants access per repository, so this
    is how a contractor or client sees that one project and nothing else."""
    ws, _, proj = a.project.partition("/")
    src = REPO / "workspaces" / ws / "projects" / proj
    if not proj or not (src / "project.md").is_file():
        raise Refuse(f"no project '{a.project}' (give it as workspace/project, e.g. acme/website)")
    if not tasks.HANDLE_RE.fullmatch(a.as_ws):
        raise Refuse(f"'{a.as_ws}' isn't a usable workspace name (lowercase letters, digits, hyphens)")
    dest = REPO / "workspaces" / a.as_ws
    if dest.exists():
        raise Refuse(f"{rel(dest)} already exists: pick another name for the new workspace")
    members = [parse_member(m) for m in a.member or []]
    team = tasks.Team(dest / "team.md", team_text(a.as_ws, members)) if members else None
    if not team or len(members) < 2 or not team.me:
        raise Refuse("give every member of the new workspace with --member \"Full Name\", you included "
                     "(and the outsider)")
    pname = tasks.read_meta(src / "project.md")[1] or proj
    print(f"Share {a.project} as its own team workspace, {a.as_ws}:")
    for line in (f"create workspaces/{a.as_ws}/ (\"{a.name or pname}\")",
                 f"copy {rel(src)} into it, then make it a team workspace (team.py init): "
                 + ", ".join(f"{n} ({h})" for h, n, _ in members),
                 f"then remove {rel(src)}, and note in workspaces/{ws}/workspace.md where it went"):
        print(f"  - {line}")
    if not a.apply:
        print("Nothing changed yet: run the same command with --apply.")
        return 0
    import scaffold  # noqa: PLC0415
    scaffold.REPO = REPO
    with open(os.devnull, "w") as quiet:
        old, sys.stdout = sys.stdout, quiet
        try:
            rc = scaffold.main(["workspace", a.as_ws, "--name", a.name or pname, "--kind", "client"])
        finally:
            sys.stdout = old
    if rc != 0 or not (dest / "workspace.md").exists():
        raise Refuse(f"couldn't create workspaces/{a.as_ws} (python3 tools/scaffold.py workspace {a.as_ws} says why)")
    try:
        shutil.copytree(str(src), str(dest / "projects" / proj))
        tasks._TEAM_CACHE.clear()
        src_ws = REPO / "workspaces" / ws
        _, me, steps = plan_init(argparse.Namespace(ws=a.as_ws, member=a.member, apply=True, transcripts=(
            transcripts_mode(src_ws) if (src_ws / "team.md").exists() else "local")))
        for _, fn in steps:
            fn()
    except Exception:
        shutil.rmtree(dest, ignore_errors=True)  # the original is untouched until the copy is a team workspace
        raise
    shutil.rmtree(src)
    wm = REPO / "workspaces" / ws / "workspace.md"
    note = (f"- {proj}: moved to its own team workspace, `{a.as_ws}`, on {tasks.today().isoformat()}, to share it "
            f"with {', '.join(n for h, n, _ in members if h != me)} (python3 tools/team.py join <its url> {a.as_ws})")
    text = read(wm).rstrip("\n")
    write(wm, text + ("\n" if "\n## Linked workspaces\n" in f"\n{text}\n" else "\n\n## Linked workspaces\n\n") + note + "\n")
    print(f"Done: {rel(dest)} is a team workspace with {proj} in it. Next: create a completely empty private "
          "repository that every member can reach, then:\n"
          f"  python3 tools/team.py remote {a.as_ws} <url>\n  python3 tools/team.py sync {a.as_ws}\n"
          f"Give each member the url to join with: python3 tools/team.py join <url> {a.as_ws}")
    if (REPO / "workspaces" / ws / "team.md").exists():
        print(f"  {ws} is a team workspace: its next sync takes the project out for everyone there too.")
    return 0


# ── join ────────────────────────────────────────────────────────────────────

def cmd_join(a) -> int:
    root = REPO / "workspaces"
    root.mkdir(parents=True, exist_ok=True)
    tmp = None
    ws = a.ws
    if not ws:  # the name the team recorded in team.md (- workspace: acme); never a guess from the URL
        tmp = Path(tempfile.mkdtemp(prefix=".joining-", dir=str(root)))
        try:
            git(root, "clone", "-q", a.url, tmp.name, timeout=600)
            if not (tmp / "team.md").exists() and git(tmp, "rev-parse", "-q", "--verify", "origin/main",
                                                    check=False).returncode == 0:
                git(tmp, "checkout", "-q", "main")
            if not (tmp / "team.md").exists():
                raise Refuse(f"{a.url} has no team.md, so it isn't a team workspace. Nothing was kept")
            ws = tasks.Team(tmp / "team.md", read(tmp / "team.md")).settings.get("workspace", "")
            if not ws:
                raise Refuse("this team workspace doesn't record its name, so Marty won't guess one from the "
                             f"repository's. Give the name your team uses: python3 tools/team.py join {a.url} <name> "
                             "(ask whoever set it up; they can record it with python3 tools/team.py settings <name>)")
        except Exception:
            shutil.rmtree(tmp, ignore_errors=True)
            raise
    if not tasks.HANDLE_RE.fullmatch(ws):
        if tmp:
            shutil.rmtree(tmp, ignore_errors=True)
        raise Refuse(f"'{ws}' isn't a usable workspace name: give one, e.g. team.py join {a.url} acme")
    dest = root / ws
    if dest.exists() or dest.is_symlink():
        if (dest / ".git").exists():
            if tmp:
                shutil.rmtree(tmp, ignore_errors=True)
            raise Refuse(f"{rel(dest)} is a repository already (joined before? python3 tools/team.py status {ws})")
        kept = [f for f in dest.rglob("*") if f.is_file() and f.name not in (".tasks.lock", ".DS_Store")
                and not f.name.endswith(".tmp")] if dest.is_dir() and not dest.is_symlink() else [dest]
        if not kept:
            shutil.rmtree(dest)  # only lock files and the like, left when the folder's files went
        elif listed_as_team(ws):  # your old copy, from before it became a team workspace on another computer
            aside = REPO / "me" / "_left-behind" / f"{ws}-{tasks.today().isoformat()}"
            n = 2
            while aside.exists():
                aside = aside.with_name(f"{ws}-{tasks.today().isoformat()}-{n}")
                n += 1
            aside.parent.mkdir(parents=True, exist_ok=True)
            shutil.move(str(dest), str(aside))
            print(f"Your old copy of {ws} (from before it became a team workspace) is in {rel(aside)}: redo any "
                  "changes from it in the team workspace, then delete it.")
        else:
            if tmp:
                shutil.rmtree(tmp, ignore_errors=True)
            raise Refuse(f"{rel(dest)} already exists: your own workspace of that name. Set it aside first (it "
                         f"becomes {ws}-old, with its own task keys), then join again: python3 tools/team.py "
                         f"set-aside {ws} (it shows the plan; then the same with --apply). The /marty-team skill (join) then "
                         "moves your open tasks across")
    if tmp:
        shutil.move(str(tmp), str(dest))
    else:
        try:
            git(root, "clone", "-q", a.url, ws, timeout=600)
        except Refuse:
            shutil.rmtree(dest, ignore_errors=True)  # a clone cut short leaves nothing behind
            raise
    if not (dest / "team.md").exists() and git(dest, "rev-parse", "-q", "--verify", "origin/main",
                                                 check=False).returncode == 0:
        git(dest, "checkout", "-q", "main")  # a remote whose default branch isn't the team's
    if not (dest / "team.md").exists():
        shutil.rmtree(dest, ignore_errors=True)
        raise Refuse(f"{a.url} has no team.md, so it isn't a team workspace. Nothing was kept")
    keep_out_of_marty_repo(dest)
    merge_setup(dest)
    tasks._TEAM_CACHE.clear()
    team = tasks.team_of(dest)
    print(f"Joined {ws}: {rel(dest)}")
    if team.me:
        print(f"  you: {team.me} ({team.name(team.me)})")
    else:
        print(f"  {rel(dest / 'team.md')} doesn't list you yet: ask whoever set it up to add your line, or add "
              "`- handle: <your handle>` to me/settings.md if your line is there under another name")
    mine = REPO / "me" / "workspaces" / f"{ws}.md"
    if not mine.exists():
        name = tasks.read_meta(dest / "workspace.md")[1] or ws
        write(mine, f"# {name} — your own settings\n\nYours alone, for this team workspace "
                    "(core/project-structure.md, Team workspaces).\n\n## Your Role\n\n{Title, scope, who you "
                    "report to.}\n\n## Reporting\n\n- report_to: none\n\n## Calendar and DMs\n\n"
                    "- calendar: primary ({your email})\n")
        print(f"  started {rel(mine)}: your role, reporting, calendar and DMs for this workspace go there")
    record_repo(ws, a.url)
    print("  Your profiles of teammates belong in me/people/, never in the shared people/.")
    return 0


# ── status and restore ──────────────────────────────────────────────────────

def cmd_status(a) -> int:
    for c in team_workspaces(a.ws):
        team, wsdir = c.team, c.dir
        me = team.me
        print(f"{c.slug}: team workspace ({rel(wsdir)})")
        print(f"  you: {me + ' (' + team.name(me) + ')' if me else 'not in team.md'}")
        print("  members: " + " · ".join(f"{n} ({h})" for h, (n, _) in team.members.items()))
        mode = transcripts_mode(wsdir)
        print(f"  workspace name: {team.settings.get('workspace') or 'not recorded (python3 tools/team.py settings ' + c.slug + ')'}"
              f" · raw transcripts: {mode}" + ("" if team.settings.get("transcripts") else " (not recorded)"))
        if team.former:
            print("  former: " + " · ".join(f"{h} {n}" for h, (n, _) in team.former.items()))
        for p in team.problems:
            print(f"  problem in team.md: {p}")
        if not (wsdir / ".git").exists():
            print("  repo: not a git repository yet (team.py init sets one up)")
            continue
        if (wsdir / ".git" / "MERGE_HEAD").exists():
            print("  an unfinished sync: resolve the conflict, then run team.py sync")
        head = git(wsdir, "status", "--porcelain=v1", "--branch").stdout.splitlines()
        print(f"  repo: {head[0][3:] if head else '?'}")
        remotes = git(wsdir, "remote", "-v").stdout.split()
        print(f"  remote: {remotes[1] if len(remotes) > 1 else 'none yet (python3 tools/team.py remote ' + c.slug + ' <url>)'}")
        changed = [l[3:] for l in head[1:]]
        if changed:
            print(f"  not synced yet ({len(changed)}): " + ", ".join(changed[:8]) + (" ..." if len(changed) > 8 else ""))
    return 0


def cmd_remote(a) -> int:
    """Point a team workspace at its shared repository, after checking it's private and reachable."""
    import repo  # noqa: PLC0415  (repo.py imports this module)
    c = team_workspaces(a.ws)[0]
    wsdir = c.dir
    if not (wsdir / ".git").exists():
        raise Refuse(f"{rel(wsdir)} isn't a git repository (python3 tools/team.py init {c.slug} sets one up)")
    if repo.template_like(a.url):
        raise Refuse("that's the Marty template, not the team's repository")
    how = f"python3 tools/team.py remote {c.slug} {a.url} --confirm-private"
    v = repo.CHECK(a.url)
    if v == "public":
        raise Refuse(f"{a.url} is a public repository: everything in the team workspace would be published. "
                     "Make it private, or create a private one")
    if v == "unknown" and repo.on_github(a.url):
        raise Refuse(f"couldn't confirm that {a.url} is private (no network?). Nothing changed: try again")
    if v == "unknown" and not a.confirm_private:
        raise Refuse(f"Marty can't check whether {a.url} is private. If it is, say so: {how}")
    if marty_repo() and any(repo.same_repo(a.url, u) for u in urls(REPO, "origin") + urls(REPO, "origin", push=True)):
        raise Refuse("that's your own Marty's repository, which holds your private data: the team needs a "
                     "repository of its own")
    r = git(wsdir, "ls-remote", "--heads", a.url, check=False, timeout=60)
    if r.returncode != 0:
        raise Refuse(f"can't reach {a.url}: create it first (completely empty), and check every member can push "
                     "to it (for GitHub: gh auth login once, or an SSH key)")
    if r.stdout.strip():
        git(wsdir, "fetch", "-q", a.url, "+refs/heads/*:refs/marty-check/*", timeout=600)
        refs = git(wsdir, "for-each-ref", "--format=%(refname)", "refs/marty-check").stdout.split()
        try:
            extra = sorted({n for ref in refs for n in foreign_content(wsdir, ref)})
        finally:
            for ref in refs:
                git(wsdir, "update-ref", "-d", ref, check=False)
        if extra:
            raise Refuse(f"{a.url} already holds other work ({', '.join(extra[:5])}): use the team's own "
                         "repository, or a completely empty one")
    has = "origin" in git(wsdir, "remote").stdout.split()
    git(wsdir, "remote", "set-url" if has else "add", "origin", a.url)
    repo.vet_origin(a.url, root=wsdir, confirmed=a.confirm_private, how=how)
    record_repo(c.slug, a.url)
    print(f"{c.slug}: origin is {a.url} (noted in me/workspaces/{c.slug}.md, so your other computers can "
          f"fetch it). Next: python3 tools/team.py sync {c.slug}")
    return 0


def cmd_resolve(a) -> int:
    c = team_workspaces(a.ws)[0]
    for line in resolve_paths(c.dir, a.paths, "theirs" if a.theirs else "drop" if a.drop else "keep"):
        print(f"  {line}")
    print(f"Then: python3 tools/team.py sync {c.slug}")
    return 0


def cmd_restore(a) -> int:
    """Back to the last sync. Mid-merge, back to the teammate's side of it, since that's the version
    the finished merge is checked against."""
    c = team_workspaces(a.ws)[0]
    wsdir = c.dir.resolve()
    src = "MERGE_HEAD" if (wsdir / ".git" / "MERGE_HEAD").exists() else "HEAD"
    plan = []
    for raw in a.paths:  # check every path before touching any
        p = Path(raw)
        if not p.is_absolute():
            if p.parts[:2] == ("workspaces", c.slug):
                p = Path(*p.parts[2:])
            p = wsdir / p
        try:
            relp = Path(os.path.abspath(str(p))).relative_to(wsdir)
            Path(os.path.realpath(str(p))).relative_to(wsdir)
        except ValueError:
            raise Refuse(f"{raw} isn't inside {rel(wsdir)}: restore only touches the team workspace")
        if not relp.parts or relp.parts[0] == ".git" or ".." in relp.parts:
            raise Refuse(f"{raw}: give a file inside the workspace")
        if (wsdir / relp).is_dir():
            raise Refuse(f"{raw} is a folder: give the files in it")
        plan.append(relp.as_posix())
    for path in plan:
        git(wsdir, "reset", "-q", "--", path, check=False)
        if git(wsdir, "cat-file", "-e", f"{src}:{path}", check=False).returncode == 0:
            git(wsdir, "checkout", "-q", src, "--", path)
            print(f"restored {path} " + ("to the teammate's version (a merge is in progress)" if src != "HEAD"
                                         else "to the last sync"))
        elif (wsdir / path).is_file() or (wsdir / path).is_symlink():
            (wsdir / path).unlink()
            print(f"removed {path} (it wasn't in the last sync)")
        else:
            print(f"{path}: nothing to restore")
    return 0


# ── sync ────────────────────────────────────────────────────────────────────

def show(wsdir: Path, spec: str) -> str | None:
    r = git(wsdir, "show", spec, check=False)
    return r.stdout if r.returncode == 0 else None


def task_owner(path: str) -> tuple:
    """(handle, kind) for a per-person task file or task archive, else (None, None)."""
    p = Path(path)
    if p.suffix == ".md" and p.parent.name == "tasks" and tasks.HANDLE_RE.fullmatch(p.stem):
        return p.stem, "task file"
    m = re.fullmatch(r"tasks-done-([a-z][a-z0-9-]{0,30})\.md", p.name)
    if p.parent.name == "_archive" and m:
        return m.group(1), "task archive"
    return None, None


def task_ids(text: str) -> Counter:
    return Counter(t["id"] for t in tasks.parse_text(text or "") if t["id"])


def check_changes(c, wsdir: Path, base: str) -> list:
    """[(paths, why)] for each staged change (against `base`) the team workspace can't take. Any member
    may change anything else, a teammate's tasks and notes included: git records who changed what.
    - a shared tasks.md (in a team workspace, tasks go in tasks/<handle>.md);
    - a profile of a teammate in the shared people/ (keep it in your me/people/);
    - a new ID that's already in use in another file."""
    team = c.team
    everyone = {**team.members, **team.former}
    names = {}
    for h, (n, _) in everyone.items():
        for k in (h, tasks.person_key(n)):
            names[k] = h
        first = tasks.person_key(n).split("-")[0]
        if sum(1 for _, (m, _) in everyone.items() if tasks.person_key(m).split("-")[0] == first) == 1:
            names.setdefault(first, h)
    out = git(wsdir, "diff", "--cached", "-z", "--name-status", "-M", base).stdout.split("\0")
    bad, i, grew = [], 0, []
    while i < len(out) - 1:
        st = out[i]
        if st[:1] in ("R", "C"):
            old, new = out[i + 1], out[i + 2]
            i += 3
            if task_owner(old)[0] or task_owner(new)[0]:
                grew.append((old, new))
            continue
        path = out[i + 1]
        i += 2
        p = Path(path)
        if st[:1] in ("A", "M") and len(p.parts) == 2 and p.parts[0] == "people" and p.stem in names:
            bad.append(((path,), f"{path}: a profile of {team.name(names[p.stem])} in the shared people/ "
                                 "(keep it in your me/people/)"))
            continue
        if st[:1] == "A" and (path == "tasks.md" or re.fullmatch(r"projects/[^/]+/tasks\.md", path)):
            bad.append(((path,), f"{path}: a shared tasks.md doesn't belong in a team workspace (tasks go in "
                                 "tasks/<handle>.md: python3 tools/tasks.py add)"))
            continue
        if st[:1] in ("A", "M") and task_owner(path)[0]:
            grew.append((path if st[:1] != "A" else None, path))
    if grew:  # a new ID must not already be in use anywhere (a copied file would make every one ambiguous)
        index = [f for f in git(wsdir, "ls-files", "-z").stdout.split("\0") if f and task_owner(f)[0]
                 or f.endswith("/tasks.md") or f == "tasks.md"]
        where = {}
        for f in index:
            for tid in task_ids(show(wsdir, f":{f}")):
                where.setdefault(tid, []).append(f)
        for old, new in grew:
            added = task_ids(show(wsdir, f":{new}")) - task_ids(show(wsdir, f"{base}:{old}") if old else "")
            for tid in added:
                others = [f for f in where.get(tid, []) if f != new]
                if others:
                    bad.append(((new,), f"{new}: {tid} is already used in {others[0]}"))
                elif task_ids(show(wsdir, f":{new}"))[tid] > 1:
                    bad.append(((new,), f"{new}: {tid} is on two lines"))
    return bad


def what_changed(o: dict | None, n: dict | None) -> str:
    if not n:
        return "removed"
    if not o:
        return "new"
    bits = []
    if o["checked"] != n["checked"]:
        bits.append(("dropped" if n["fields"].get("status") == "dropped" else "done") if n["checked"] else "reopened")
    for k in ("owner", "due", "status", "pri", "for"):
        if k == "status" and o["checked"] != n["checked"]:
            continue
        if o["fields"].get(k) != n["fields"].get(k):
            bits.append(f"{k} {n['fields'].get(k) or 'cleared'}")
    if o["title"] != n["title"]:
        bits.append("title")
    if o["notes"] != n["notes"]:
        bits.append("note")
    return ", ".join(bits) or "edited"


def your_tasks_changed(wsdir: Path, before: str, now: str) -> list:
    """'ID (what changed)' for each task of yours (you own it, or it's in your file with no other owner,
    before or after) that the incoming commits changed, when someone other than you made them."""
    try:
        team = tasks.Team(wsdir / "team.md", read(wsdir / "team.md"))
    except Exception:  # noqa: BLE001  (a team.md that doesn't read: sync reports that elsewhere)
        return []
    me = team.me
    mail = git(wsdir, "config", "user.email", check=False).stdout.strip().lower()
    if not me:
        return []
    out = []
    for f in git(wsdir, "diff", "--name-only", before, now).stdout.splitlines():
        person, kind = task_owner(f)
        if kind != "task file":
            continue
        authors = {a.strip().lower() for a in git(wsdir, "log", "--no-merges", "--format=%ae",
                                                  f"{before}..{now}", "--", f).stdout.splitlines() if a.strip()}
        if not authors - ({mail} if mail else set()):
            continue  # only you (from another computer of yours)
        old = {t["id"]: t for t in tasks.parse_text(show(wsdir, f"{before}:{f}") or "") if t["id"]}
        new = {t["id"]: t for t in tasks.parse_text(show(wsdir, f"{now}:{f}") or "") if t["id"]}
        for tid in sorted(set(old) | set(new)):
            o, n = old.get(tid), new.get(tid)
            if o and n and (o["line"], o["notes"]) == (n["line"], n["notes"]):
                continue
            owners = {team.canon(t["fields"].get("owner") or person) for t in (o, n) if t}
            if me in owners:
                out.append(f"{tid} ({what_changed(o, n)})")
    return out


# ── merging task lists and decisions entry by entry ─────────────────────────

ATTRIBUTES = ["# Merge task lists task by task, and decisions entry by entry (tools/team.py merge-driver)",
              "tasks/*.md merge=marty", "projects/*/tasks/*.md merge=marty",
              "decisions.md merge=marty", "projects/*/decisions.md merge=marty"]
TASK_LINE = re.compile(r"^- \[[ xX]\] (?:([A-Z][A-Z0-9]*-[A-Z]?\d+)\b)?")


def merge_config(wsdir: Path):
    """Point git at Marty's merge driver for this workspace. It's in .git/config, so per machine, and set
    on every sync (the Marty folder may have moved)."""
    cmd = " ".join(shlex.quote(x) for x in (sys.executable, str(Path(__file__).resolve()), "merge-driver"))
    git(wsdir, "config", "merge.marty.name", "Marty: task by task, decision by decision")
    git(wsdir, "config", "merge.marty.driver", f"{cmd} %O %A %B %P")


def merge_setup(wsdir: Path) -> bool:
    """merge_config, and make sure .gitattributes names the files the driver merges. True if
    .gitattributes changed."""
    merge_config(wsdir)
    ga = wsdir / ".gitattributes"
    have = read(ga).splitlines() if ga.exists() else []
    missing = [l for l in ATTRIBUTES if l not in have]
    if missing:
        write(ga, "\n".join(have + ([""] if have else []) + missing) + "\n")
    return bool(missing)


def blocks(lines: list, decisions: bool) -> list:
    """[(key, lines)]: a task with its indented notes keyed by its ID (or its line, with no ID yet), a
    decision keyed by its ### heading down to the next heading, a blank line keyed None, any other line
    keyed by itself."""
    out, i = [], 0
    while i < len(lines):
        l = lines[i]
        if not l.strip():
            out.append((None, [l]))
            i += 1
            continue
        if decisions and l.startswith("### "):
            j = i + 1
            while j < len(lines) and not lines[j].startswith(("### ", "## ", "# ")):
                j += 1
            while j > i + 1 and not lines[j - 1].strip():  # trailing blanks separate, they don't belong
                j -= 1
            out.append((("d", l.strip()), lines[i:j]))
            i = j
            continue
        m = None if decisions else TASK_LINE.match(l)
        if m:
            j = i + 1
            while j < len(lines) and lines[j].strip() and lines[j][:1] in (" ", "\t"):
                j += 1
            out.append((("t", m.group(1) or l.strip()), lines[i:j]))
            i = j
            continue
        out.append((("l", l), [l]))
        i += 1
    return out


def merge_hunk(ours: list, base: list, theirs: list, decisions: bool):
    """Settle one conflicting stretch entry by entry, or None if two different edits hit one entry."""
    ob, bb, tb = (blocks(x, decisions) for x in (ours, base, theirs))
    keyed = [[k for k, _ in b if k is not None] for b in (ob, bb, tb)]
    if any(len(k) != len(set(k)) for k in keyed):
        return None
    od, bd, td = ({k: v for k, v in b if k is not None} for b in (ob, bb, tb))
    out = []
    for k, v in ob:
        if k is None:
            out.append((k, v))
            continue
        if k in td:
            t = td[k]
            if t == v or t == bd.get(k):
                pass
            elif v == bd.get(k):
                v = t
            else:
                return None
        elif k in bd:  # theirs took it out
            if v != bd[k]:
                return None
            continue
        out.append((k, v))
    for i, (k, v) in enumerate(tb):
        if k is None or k in od:
            continue
        if k in bd:  # ours took it out
            if v != bd[k]:
                return None
            continue
        prev = next((pk for pk, _ in reversed(tb[:i]) if pk is not None and any(pk == ok for ok, _ in out)), None)
        at = next((j + 1 for j, (ok, _) in enumerate(out) if ok == prev), None) if prev is not None else None
        if at is None:
            at = len(out)
            while at and out[at - 1][0] is None:  # new entries go before trailing blank lines
                at -= 1
        new = [(k, v)]
        if decisions and at and out[at - 1][0] is not None:  # a decision keeps its blank line above
            new.insert(0, (None, [""]))
        out[at:at] = new
    return [l for _, v in out for l in v]


def merge_text(ours: str, base: str, theirs: str, decisions: bool, labels=("yours", "base", "theirs")):
    """(merged text, clean?). git merges line by line first; only its conflicts are settled entry by
    entry, and only when no entry ends up twice. Otherwise the usual conflict markers stay."""
    with tempfile.TemporaryDirectory(prefix="marty-merge-") as d:
        paths = []
        for name, text in zip(("ours", "base", "theirs"), (ours, base, theirs)):
            f = Path(d) / name
            f.write_bytes(text.encode("utf-8", "surrogateescape"))
            paths.append(str(f))

        def merge_file(*opts):
            r = subprocess.run(["git", "merge-file", "-p", *opts, "-L", labels[0], "-L", labels[1], "-L", labels[2],
                                paths[0], paths[1], paths[2]], capture_output=True)
            return r.returncode, r.stdout.decode("utf-8", "surrogateescape")
        rc, plain = merge_file()
        if rc == 0:
            return plain, True
        rc3, diff3 = merge_file("--diff3")
    if rc3 < 0:
        return plain, False
    out, part, cur = [], None, {}
    for l in diff3.split("\n"):
        if l.startswith("<<<<<<< ") and part is None:
            part, cur = "o", {"o": [], "b": [], "t": []}
        elif l.startswith("||||||| ") and part == "o":
            part = "b"
        elif l == "=======" and part == "b":
            part = "t"
        elif l.startswith(">>>>>>> ") and part == "t":
            got = merge_hunk(cur["o"], cur["b"], cur["t"], decisions)
            if got is None:
                return plain, False
            out += got
            part = None
        elif part:
            cur[part].append(l)
        else:
            out.append(l)
    if part is not None:
        return plain, False
    text = "\n".join(out)
    keys = [k for k, _ in blocks(text.split("\n"), decisions) if k is not None and k[0] != "l"]
    if len(keys) != len(set(keys)):
        return plain, False
    return text, True


def cmd_merge_driver(a) -> int:
    """git's merge driver (see merge_setup): writes the result over %A; 1 leaves conflict markers."""
    ours, base, theirs = (Path(x).read_bytes().decode("utf-8", "surrogateescape") for x in (a.ours, a.base, a.theirs))
    text, clean = merge_text(ours, base, theirs, Path(a.path).name == "decisions.md")
    Path(a.ours).write_bytes(text.encode("utf-8", "surrogateescape"))
    return 0 if clean else 1


def renumber_clashes(c, wsdir: Path) -> list:
    """After a pull: an ID now in two task files, whose copy in your file wasn't shared yet (a teammate
    took the number first), gets the next free number. Returns 'OLD → NEW' for each."""
    up, me = upstream(wsdir), c.team.me
    if not up or not me:
        return []
    files = [f for f in git(wsdir, "ls-files", "-z").stdout.split("\0") if f and task_owner(f)[1] == "task file"]
    where = {}
    for f in files:
        for tid in task_ids(read(wsdir / f) if (wsdir / f).exists() else ""):
            where.setdefault(tid, []).append(f)
    done = []
    for tid, fs in sorted(where.items()):
        mine = [f for f in fs if task_owner(f)[0] == me and tid not in task_ids(show(wsdir, f"{up}:{f}") or "")]
        if len(fs) < 2 or not mine or len(mine) == len(fs):
            continue
        for f in mine:
            box = next((x for x in tasks.containers() if x.dir.resolve() == (wsdir / f).parent.parent.resolve()), None)
            if not box:
                continue
            with tasks.locked(box):
                tf = tasks.TaskFile(box, me)
                t = next((x for x in tf.tasks if x.id == tid), None)
                if not t:
                    continue
                t.id = tf.next_id()
                tf.lines[t.start] = t.render()
                tf.lines.insert(t.end, f"{t.indent}  - {tasks.today().isoformat()}: was {tid}, a number a teammate "
                                       "took first")
                tf.save()
                done.append(f"{tid} → {t.id}")
    return done


def save_renumbered(c, wsdir: Path):
    clash = renumber_clashes(c, wsdir)
    if clash:
        git(wsdir, "add", "-A")
        git(wsdir, "commit", "-q", "-m", f"Marty sync: {c.team.me} renumbered {', '.join(clash)}")
        print("  RENUMBERED YOUR NEW TASKS (a teammate took the number first): " + ", ".join(clash))


def upstream(wsdir: Path) -> str | None:
    r = git(wsdir, "rev-parse", "--abbrev-ref", "--symbolic-full-name", "@{u}", check=False)
    return r.stdout.strip() if r.returncode == 0 else None


def head(wsdir: Path, rev: str = "HEAD") -> str | None:
    r = git(wsdir, "rev-parse", "-q", "--verify", rev, check=False)
    return r.stdout.strip() if r.returncode == 0 else None


def report_incoming(wsdir: Path, before: str | None, after: str | None = None):
    now = after or head(wsdir)
    if not before or not now or before == now:
        print("  nothing new from teammates")
        return
    files = [f for f in git(wsdir, "diff", "--name-only", before, now).stdout.splitlines() if f]
    who = sorted({l for l in git(wsdir, "log", "--no-merges", "--format=%an", f"{before}..{now}").stdout.splitlines() if l})
    print(f"  from teammates ({', '.join(who) or '?'}): {len(files)} file(s) changed")
    for f in files[:15]:
        print(f"    {f}")
    if len(files) > 15:
        print(f"    ... and {len(files) - 15} more")
    yours = your_tasks_changed(wsdir, before, now)
    if yours:
        print("  YOUR TASKS A TEAMMATE CHANGED: " + "; ".join(yours[:12])
              + (f"; and {len(yours) - 12} more" if len(yours) > 12 else ""))
    steer = [f for f in files if f.startswith(STEERING) or Path(f).name in ("CLAUDE.md", "AGENTS.md", "GEMINI.md", "operating-mode.md")
             or "/config/" in f or "/.claude/" in f or "/.gemini/" in f or "/.agents/" in f]
    if steer:
        print("  CHANGED, AND IT STEERS EVERY MEMBER'S MARTY: " + ", ".join(steer)
              + ". Read it before relying on it.")


CONFLICT_RE = re.compile(r"^(<<<<<<<|>>>>>>>)( |$)", re.M)
NOT_CONTENT = re.compile(r"(?i)^((readme|license|licence|copying)(\..*)?|\.gitignore|\.gitattributes)$")


def index_conflicts(root: Path) -> dict:
    """{path: {stage: (mode, sha)}} for each half-merged file: stage 1 the common version, 2 this
    side's, 3 the other side's."""
    out = {}
    for rec in git(root, "ls-files", "-u", "-z").stdout.split("\0"):
        if rec:
            meta, path = rec.split("\t", 1)
            mode, sha, stage = meta.split()
            out.setdefault(path, {})[stage] = (mode, sha)
    return out


def _text_blob(root: Path, sha: str) -> bool:
    try:
        r = subprocess.run(["git", "-C", str(root), "cat-file", "blob", sha], capture_output=True, timeout=60)
    except (OSError, subprocess.TimeoutExpired):
        return False
    return r.returncode == 0 and b"\0" not in r.stdout


def line_merged(root: Path, path: str, stages: dict) -> bool:
    """Both sides changed the same plain-text file, so git wrote both versions into it, between
    conflict lines. Anything else (one side deleted it, a binary file, a link) needs a decision."""
    f = root / path
    return ("2" in stages and "3" in stages and all(stages[s][0] in ("100644", "100755") for s in ("2", "3"))
            and f.is_file() and not f.is_symlink() and all(_text_blob(root, stages[s][1]) for s in ("2", "3")))


def has_markers(root: Path, path: str) -> bool:
    f = root / path
    if f.is_symlink() or not f.is_file():
        return False
    return bool(CONFLICT_RE.search(f.read_bytes().decode("utf-8", "surrogateescape")))


def waiting(root: Path) -> tuple:
    """(files that still have conflict lines in them, files that need a decision)."""
    ic = index_conflicts(root)
    lines = sorted(p for p, s in ic.items() if line_merged(root, p, s) and has_markers(root, p))
    decide = sorted(p for p, s in ic.items() if not line_merged(root, p, s))
    return lines, decide


def conflict_report(lines: list, decide: list, resolve: str, again: str) -> str:
    out = []
    if lines:
        out.append("  changed in both places (edit each one, keep what's right, often both, and delete the "
                   "<<<<<<< ======= >>>>>>> lines): " + ", ".join(lines))
    if decide:
        out.append("  can't be merged line by line (changed on one side and deleted on the other, or not plain "
                   f"text). Keep yours: {resolve} PATH · take the other side's: {resolve} PATH --theirs · or let "
                   f"it go: {resolve} PATH --drop. Files: " + ", ".join(decide))
    out.append(f"  Then run {again}.")
    return "\n".join(out)


def resolve_paths(root: Path, paths: list, how: str) -> list:
    """Settle half-merged files: keep this side's file as it is on disk, take 'theirs', or 'drop' it."""
    ic = index_conflicts(root)
    done = []
    for raw in paths:
        p = Path(raw)
        try:
            relp = (p.resolve().relative_to(root.resolve()) if p.is_absolute() else p).as_posix()
        except ValueError:
            raise Refuse(f"{raw} isn't inside {root}")
        if relp not in ic:
            raise Refuse(f"{relp} isn't waiting on a decision")
        if how == "drop" or (how == "theirs" and "3" not in ic[relp]):
            git(root, "rm", "-q", "-f", "--", relp)
            done.append(f"{relp}: let go")
        elif how == "theirs":
            git(root, "checkout", "--theirs", "--", relp)
            git(root, "add", "--", relp)
            done.append(f"{relp}: took the other side's")
        else:
            f = root / relp
            if not (f.exists() or f.is_symlink()):
                raise Refuse(f"{relp} isn't on disk, so there's nothing to keep: use --theirs or --drop")
            if has_markers(root, relp):
                raise Refuse(f"{relp} still has <<<<<<< and >>>>>>> lines: settle them first")
            git(root, "add", "--", relp)
            done.append(f"{relp}: kept yours")
    return done


def urls(root: Path, name: str, push: bool = False) -> list:
    r = git(root, "remote", "get-url", *(["--push"] if push else []), "--all", name, check=False)
    return [l.strip() for l in r.stdout.splitlines() if l.strip()]


def foreign_content(root: Path, ref: str) -> list:
    """Files at the top of `ref` that make it more than an empty new repository (a README, a
    licence, a .gitignore), when it shares no history with this one."""
    if head(root) and git(root, "merge-base", "HEAD", ref, check=False).returncode == 0:
        return []
    return [n for n in git(root, "ls-tree", "--name-only", "-z", ref).stdout.split("\0") if n and not NOT_CONTENT.match(n)]


def refuse_lines(wsdir: Path, ws: str, bad: list):
    print("  not synced: the team workspace can't take these changes:")
    for _, why in bad:
        print(f"    {why}")
    paths = sorted({p for ps, _ in bad for p in ps})
    print(f"  Fix them, or undo them with: python3 tools/team.py restore {ws} " + " ".join(paths)
          + "\n  (then redo the parts you meant with tasks.py).")


def pull(wsdir: Path, branch: str | None) -> tuple:
    """(ok, before): merge the remote's work in. With no upstream yet, merge the remote branch of
    the same name if it exists (a repository created with a README, say)."""
    before = head(wsdir)
    if upstream(wsdir):
        r = git(wsdir, "pull", "--no-rebase", "--no-edit", check=False)
    else:
        git(wsdir, "fetch", "-q", "origin", check=False, timeout=600)
        if not branch or not head(wsdir, f"refs/remotes/origin/{branch}"):
            return True, before
        extra = foreign_content(wsdir, f"origin/{branch}")
        if extra:
            raise Refuse(f"origin already holds other work ({', '.join(extra[:5])}), so it isn't this team's "
                         f"repository. Point it at the team's own, or a completely empty one: python3 tools/team.py "
                         f"remote {wsdir.name} <url>")
        r = git(wsdir, "merge", "--no-edit", "--allow-unrelated-histories", f"origin/{branch}", check=False)
    if r.returncode != 0:
        if index_conflicts(wsdir):
            print("  pulled, with conflicts:\n" + conflict_report(*waiting(wsdir), f"python3 tools/team.py resolve "
                                                                  f"{wsdir.name}", "team.py sync again"))
            return False, before
        raise Refuse(f"git pull: {(r.stderr or r.stdout).strip()}")
    report_incoming(wsdir, before)
    return True, before


def sync_one(c, push: bool) -> int:
    wsdir, team = c.dir, c.team
    me = team.me
    print(f"{c.slug}:")
    if not (wsdir / ".git").exists():
        raise Refuse(f"{rel(wsdir)} isn't a git repository (python3 tools/team.py init {c.slug} sets one up)")
    has_remote = bool(git(wsdir, "remote").stdout.strip())
    branch = git(wsdir, "symbolic-ref", "-q", "--short", "HEAD", check=False).stdout.strip() or None
    merge_config(wsdir)
    if me and not team.problems and not (wsdir / ".git" / "MERGE_HEAD").exists():
        merge_setup(wsdir)  # the .gitattributes line, if it's missing, goes out with your changes
    dirty = bool(git(wsdir, "status", "--porcelain=v1", "--untracked-files=all").stdout.strip())
    if not me or team.problems:  # not able to write here yet: only bring in the team's work
        why = ("team.md doesn't list you" if not me else "team.md has problems: " + "; ".join(team.problems))
        if dirty or (wsdir / ".git" / "MERGE_HEAD").exists() or not has_remote:
            raise Refuse(f"{why}. Fix that before syncing your changes")
        print(f"  {why}: pulling only")
        ok, _ = pull(wsdir, branch)
        return 0 if ok else 1
    if (wsdir / ".git" / "MERGE_HEAD").exists():  # finishing a pull that conflicted
        lines, decide = waiting(wsdir)
        if lines or decide:
            print("  still conflicted:\n" + conflict_report(lines, decide, f"python3 tools/team.py resolve {c.slug}",
                                                             "team.py sync again"))
            return 1
        git(wsdir, "add", "-A")
        bad = check_changes(c, wsdir, "MERGE_HEAD")
        if bad:
            refuse_lines(wsdir, c.slug, bad)
            return 2
        git(wsdir, "commit", "-q", "--no-edit")
        print("  merge finished")
        report_incoming(wsdir, head(wsdir, "HEAD^1"))
    elif dirty:
        git(wsdir, "add", "-A")
        bad = check_changes(c, wsdir, "HEAD" if head(wsdir) else EMPTY_TREE)
        if bad:
            git(wsdir, "reset", "-q")
            refuse_lines(wsdir, c.slug, bad)
            return 2
        n = len([l for l in git(wsdir, "diff", "--cached", "--name-only").stdout.splitlines() if l])
        if n:
            git(wsdir, "commit", "-q", "-m", f"Marty sync: {me}, {tasks.today().isoformat()}")
            print(f"  committed {n} change(s) of yours")
    if not has_remote:
        print(f"  no remote yet: python3 tools/team.py remote {c.slug} <url>, then sync again")
        return 0
    ok, _ = pull(wsdir, branch)
    if not ok:
        return 1
    save_renumbered(c, wsdir)
    if not push:
        return 0
    up = upstream(wsdir)
    ahead = int(git(wsdir, "rev-list", "--count", f"{up}..HEAD").stdout.strip() or 0) if up else 1
    if not ahead or not head(wsdir):
        print("  nothing to push")
        return 0
    import repo  # noqa: PLC0415  (repo.py imports this module)
    for u in urls(wsdir, "origin", push=True):
        if repo.template_like(u):
            raise Refuse(f"origin pushes to the Marty template ({u}): python3 tools/team.py remote {c.slug} <url>")
        repo.vet_origin(u, root=wsdir, how=f"python3 tools/team.py remote {c.slug} <url> --confirm-private")
    r = git(wsdir, "push", "-u", "origin", "HEAD", check=False, timeout=600)
    if r.returncode != 0:  # a teammate pushed meanwhile: bring their work in once more, then push
        ok, _ = pull(wsdir, branch)
        if not ok:
            return 1
        save_renumbered(c, wsdir)
        r = git(wsdir, "push", "-u", "origin", "HEAD", check=False, timeout=600)
        if r.returncode != 0:
            raise Refuse(f"git push: {(r.stderr or r.stdout).strip()}")
    print("  pushed")
    return 0


def cmd_sync(a) -> int:
    rc = 0
    for c in team_workspaces(a.ws):
        rc = max(rc, sync_one(c, not a.no_push))
    return rc


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="team.py", description=__doc__.split("\n\n")[0])
    sub = ap.add_subparsers(dest="cmd")
    p = sub.add_parser("init", help="turn a workspace into a team workspace (shows the plan; --apply does it)")
    p.add_argument("ws")
    p.add_argument("--transcripts", choices=("local", "shared"), default="local",
                   help="local (default): raw meeting transcripts stay on each computer; shared: commit them for everyone")
    p.add_argument("--member", action="append", help='"Full Name", once per person, you included')
    p.add_argument("--apply", action="store_true")
    p.set_defaults(fn=cmd_init)
    p = sub.add_parser("join", help="clone a teammate's team workspace into workspaces/")
    p.add_argument("url")
    p.add_argument("ws", nargs="?", help="the workspace's name (default: the name its team.md records)")
    p.set_defaults(fn=cmd_join)
    p = sub.add_parser("status", help="who you are, the people, and the repo's state")
    p.add_argument("ws", nargs="?")
    p.set_defaults(fn=cmd_status)
    p = sub.add_parser("sync", help="commit your changes, pull, push, and say what teammates changed")
    p.add_argument("ws", nargs="?")
    p.add_argument("--no-push", action="store_true")
    p.set_defaults(fn=cmd_sync)
    p = sub.add_parser("remote", help="point a team workspace at its shared private repository")
    p.add_argument("ws")
    p.add_argument("url")
    p.add_argument("--confirm-private", action="store_true", help="for a host Marty can't check: you've made sure it's private")
    p.set_defaults(fn=cmd_remote)
    p = sub.add_parser("resolve", help="settle a file a sync couldn't merge line by line")
    p.add_argument("ws")
    p.add_argument("paths", nargs="+")
    g = p.add_mutually_exclusive_group()
    g.add_argument("--theirs", action="store_true", help="take the other side's version")
    g.add_argument("--drop", action="store_true", help="let the file go")
    p.set_defaults(fn=cmd_resolve)
    p = sub.add_parser("settings", help="record the workspace's name, and share or stop sharing raw transcripts")
    p.add_argument("ws")
    p.add_argument("--transcripts", choices=("local", "shared"))
    p.set_defaults(fn=cmd_settings)
    p = sub.add_parser("set-aside", help="rename your own workspace that has a team workspace's name to <ws>-old")
    p.add_argument("ws")
    p.add_argument("--apply", action="store_true")
    p.set_defaults(fn=cmd_set_aside)
    p = sub.add_parser("share-project", help="move one project into a team workspace of its own, to share "
                       "just that project with someone outside the team")
    p.add_argument("project", help="workspace/project")
    p.add_argument("--as", dest="as_ws", required=True, help="the new workspace's folder name")
    p.add_argument("--member", action="append", help='"Full Name", once per person, you included')
    p.add_argument("--name", help="the new workspace's name (default: the project's)")
    p.add_argument("--apply", action="store_true")
    p.set_defaults(fn=cmd_share_project)
    p = sub.add_parser("merge-driver", help=argparse.SUPPRESS)
    p.add_argument("base")
    p.add_argument("ours")
    p.add_argument("theirs")
    p.add_argument("path")
    p.set_defaults(fn=cmd_merge_driver)
    p = sub.add_parser("restore", help="undo uncommitted changes to files (back to the last sync)")
    p.add_argument("ws")
    p.add_argument("paths", nargs="+")
    p.set_defaults(fn=cmd_restore)
    a = ap.parse_args(argv)
    if not getattr(a, "fn", None):
        ap.print_help()
        return 0
    try:
        return a.fn(a)
    except (Refuse, tasks.UserError) as e:
        print(f"team.py: {e}", file=sys.stderr)
        return 2
    except OSError as e:
        print(f"team.py: {e.strerror or e}" + (f": {e.filename}" if e.filename else ""), file=sys.stderr)
        return 2


# ── self-test ───────────────────────────────────────────────────────────────

def self_test() -> int:
    import contextlib
    import io
    global REPO
    real = REPO
    tmp = Path(tempfile.mkdtemp(prefix="marty-team-test-")).resolve()
    REPO = tasks.REPO = tmp
    tasks._SETTINGS_CACHE.clear()
    tasks._TEAM_CACHE.clear()
    os.environ["MARTY_TODAY"] = "2026-12-14"
    saved_env = {k: os.environ.pop(k) for k in list(os.environ)
                 if k.startswith(("GIT_AUTHOR_", "GIT_COMMITTER_", "GIT_CONFIG"))}  # a launcher's identity
    (tmp / "gitconfig").write_text("", encoding="utf-8")
    os.environ.update(GIT_CONFIG_GLOBAL=str(tmp / "gitconfig"), GIT_CONFIG_NOSYSTEM="1")  # not the machine's config
    passed = failed = 0

    def check(name, got, want):
        nonlocal passed, failed
        ok = got == want
        passed += ok
        failed += not ok
        print(f"{'PASS' if ok else 'FAIL'}  {name}" + ("" if ok else f"\n      got  {got!r}\n      want {want!r}"))

    def run(*argv):
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf), contextlib.redirect_stderr(buf):
            rc = main(list(argv))
        return rc, buf.getvalue()

    def tasks_run(*argv):
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf), contextlib.redirect_stderr(buf):
            rc = tasks.main(list(argv))
        return rc, buf.getvalue()

    def sh(cwd, *args):
        return subprocess.run(["git", "-C", str(cwd)] + list(args), capture_output=True, text=True,
                              env=dict(os.environ, GIT_TERMINAL_PROMPT="0"))

    def local_git(d, name):  # a throwaway identity, never the machine's (and no signing)
        for k, v in (("user.name", name), ("user.email", f"{name}@example.com"), ("commit.gpgsign", "false")):
            sh(d, "config", k, v)

    try:
        ws = tmp / "workspaces" / "crew"
        pil = ws / "projects" / "pilot"
        (pil / "meetings").mkdir(parents=True)
        (ws / "people").mkdir()
        (tmp / "me").mkdir()
        (tmp / "me" / "settings.md").write_text("- name: Kim Park\n", encoding="utf-8")
        (ws / "workspace.md").write_text("# Workspace: Crew\n\n- key: CRW\n\n## What This Is\n\nA crew.\n\n"
                                         "## Your Role\n\nFounder, reports to the board.\n\n## Reporting\n\n"
                                         "- report_to: Board\n\n## Norms\n\nShip often.\n", encoding="utf-8")
        (ws / "sources.md").write_text("# Sources — Crew\n\nIntro.\n\n## Slack (example)\n\n- channel-id: D1, name: Jo DM\n\n"
                                       "## Calendar (example)\n\n- calendar: primary (kim@example.com)\n\n"
                                       "## Links (example)\n\n- type: link, url: https://x.com, name: X\n", encoding="utf-8")
        (ws / "tasks.md").write_text("# Crew — Tasks\n\n## Open\n\n- [ ] CRW-1 Admin thing, see [Jo Lee](people/jo-lee.md)\n\n"
                                     "## Done\n", encoding="utf-8")
        (pil / "project.md").write_text("# Project: Pilot\n\n- status: active\n- owner: me\n- key: PIL\n\n"
                                        "## Stakeholders\n\n- [Jo Lee](../../people/jo-lee.md): co-founder\n"
                                        "- [Sam Client](../../people/sam-client.md): the client\n", encoding="utf-8")
        (pil / "operating-mode.md").write_text("# Operating mode\n\n- coaching: light\n- cadence: weekly\n", encoding="utf-8")
        (pil / "tasks.md").write_text("# Pilot — Tasks\n\n## Open\n\n- [ ] PIL-1 Mine owner:Kim for:me\n"
                                      "- [ ] PIL-2 Jo's owner:Jo\n- [ ] PIL-0 For the client for:Sam-Client\n\n## Done\n",
                                      encoding="utf-8")
        (pil / "_archive").mkdir()
        (pil / "_archive" / "tasks-done.md").write_text("- [x] PIL-00 Old one owner:jo-lee-profile done:2026-11-01\n",
                                                        encoding="utf-8")
        (ws / "people" / "jo-lee-profile.md").write_text("# Jo Lee\n", encoding="utf-8")
        (ws / "people" / "jo-lee.md").write_text("# Jo Lee\n\nPrivate read on Jo.\n", encoding="utf-8")
        (ws / "people" / "sam-client.md").write_text("# Sam Client\n", encoding="utf-8")
        (ws / "people" / "index.md").write_text("# People\n\n- [Jo Lee](jo-lee.md): co-founder\n"
                                                "- [Sam Client](sam-client.md): client\n", encoding="utf-8")
        members = ["--member", "Kim Park", "--member", "Jo Lee"]

        rc, out = run("init", "crew", *members)
        check("init's plan names owners and for: values it will turn into handles, and lists the ones it can't",
              ("handle in 2 task(s)" in out, "tasks-done.md: owner: and for: name team members by handle in 1 task(s)" in out, "for:Sam-Client (1)" in out), (True, True, True))
        check("init shows the plan, including which sections go private and which stay shared",
              (rc, "--apply" in out, (ws / "team.md").exists(), "workspace.md 'Your Role'" in out,
               "sources.md 'Calendar (example)'" in out, "stay shared" in out and "'Slack (example)'" in out),
              (0, True, False, True, True, True))
        rc, out = run("init", "crew", "--member", "Kim Park", "--member", "Jo Lee", "--member", "jo  lee")
        check("init refuses a person listed twice", (rc, "listed twice" in out), (2, True))
        rc, out = run("init", "crew", "--member", "Pat Doe", "--member", "Jo Lee")
        check("init refuses a team without you in it", (rc, "include yourself" in out), (2, True))
        rc, out = run("init", "crew", "--member", "kim:Kim Park:K", "--member", "Jo Lee")
        check("init explains the member format", (rc, "first and last name" in out), (2, True))
        rc, out = run("init", "crew", "--member", "Kim", "--member", "Jo Lee")
        check("init wants a first and last name", rc, 2)
        hist = tmp / "workspaces" / "hist"
        hist.mkdir()
        (hist / "workspace.md").write_text("# Workspace: Hist\n", encoding="utf-8")
        sh(hist, "init", "-q")
        local_git(hist, "kim")
        sh(hist, "add", "-A")
        sh(hist, "commit", "-q", "-m", "private history")
        rc, out = run("init", "hist", *members)
        check("init refuses a workspace with git history (it would be shared)", (rc, "history" in out), (2, True))
        shutil.rmtree(hist)
        rc, out = run("init", "crew", *members, "--apply")
        check("init --apply", (rc, out.count("Traceback")), (0, 0))
        kp = read(pil / "tasks" / "kim-park.md")
        check("init: your lists move into your own files, IDs unchanged, names turned into handles",
              ((ws / "tasks.md").exists(), "CRW-1" in read(ws / "tasks" / "kim-park.md"), "PIL-2 Jo's owner:jo-lee" in kp,
               "PIL-1 Mine for:kim-park" in kp, "owner:jo-lee" in read(pil / "_archive" / "tasks-done.md"),
               "for:Sam-Client" in kp), (False, True, True, True, True, True))
        check("init: you lead each project", "- lead: kim-park" in read(pil / "project.md"), True)
        pm = read(pil / "project.md")
        check("init: your profile of a teammate goes private and unlinked everywhere; a client's stays",
              ((ws / "people" / "jo-lee.md").exists(), (tmp / "me" / "people" / "jo-lee.md").exists(),
               "jo-lee.md" in read(ws / "people" / "index.md"), "jo-lee.md" in read(tmp / "me" / "people" / "index.md"),
               "- Jo Lee: co-founder" in pm, "(../../people/sam-client.md)" in pm,
               "see Jo Lee" in read(ws / "tasks" / "kim-park.md")),
              (False, True, False, True, True, True, True))
        mine = read(tmp / "me" / "workspaces" / "crew.md")
        wm, sm = read(ws / "workspace.md"), read(ws / "sources.md")
        check("init: your role, reporting, calendar, DMs and coaching level go private",
              ("Founder, reports to the board" in mine, "report_to: Board" in mine, "kim@example.com" in mine,
               "Jo DM" in sm, "pilot: coaching: light" in mine, "Founder" in wm, "report_to" in wm,
               "kim@example.com" in sm, "https://x.com" in sm, "Ship often" in wm,
               "coaching" in read(pil / "operating-mode.md")),
              (True, True, True, True, True, False, False, False, True, True, False))
        check("init: a .gitignore and a repository, team.md last",
              ("**/ideas/" in read(ws / ".gitignore"), (ws / ".git").is_dir(), "## Former members" in read(ws / "team.md")),
              (True, True, True))
        rc, out = run("init", "crew", *members)
        check("init twice refuses", rc, 2)
        rc, out = tasks_run("add", "--to", "pilot", "After", "init")
        check("tasks after init: plain IDs, numbered past the old ones", out.split()[3], "PIL-3")
        rc, out = tasks_run("list", "--owner", "Jo Lee", "--to", "pilot")
        check("tasks after init: Jo's task is still Jo's, found by full name", "PIL-2" in out, True)
        rc, out = run("status", "crew")
        check("status", ("you: kim-park (Kim Park)" in out, "remote: none yet" in out), (True, True))

        if shutil.which("git") is None:
            print("SKIP  sync tests: git isn't installed")
        else:
            local_git(ws, "kim")
            rc, out = run("sync", "crew")
            check("sync with no remote commits and says how to add one",
                  (rc, "committed" in out, "no remote yet" in out), (0, True, True))
            remote = tmp / "remote.git"
            subprocess.run(["git", "init", "-q", "--bare", str(remote)], capture_output=True)
            seed = tmp / "seed"  # a hosted repository created with a README
            subprocess.run(["git", "clone", "-q", str(remote), str(seed)], capture_output=True)
            local_git(seed, "host")
            sh(seed, "symbolic-ref", "HEAD", "refs/heads/main")
            (seed / "README.md").write_text("# crew\n", encoding="utf-8")
            sh(seed, "add", "-A")
            sh(seed, "commit", "-q", "-m", "init")
            sh(seed, "push", "-q", "origin", "main")
            subprocess.run(["git", "--git-dir", str(remote), "symbolic-ref", "HEAD", "refs/heads/main"])
            rc, out = run("remote", "crew", "https://github.com/Orlev01/marty.git")
            check("remote refuses the Marty template", (rc, "template" in out), (2, True))
            rc, out = run("remote", "crew", str(remote))
            check("remote points the workspace at its repository",
                  (rc, sh(ws, "remote", "get-url", "origin").stdout.strip()), (0, str(remote)))
            busy = tmp / "busy"
            subprocess.run(["git", "init", "-q", str(busy)], capture_output=True)
            local_git(busy, "other")
            (busy / "notes.md").write_text("Someone else's work.\n", encoding="utf-8")
            sh(busy, "add", "-A")
            sh(busy, "commit", "-q", "-m", "other")
            rc, out = run("remote", "crew", str(busy))
            check("remote refuses a repository holding other work", (rc, "already holds other work" in out), (2, True))
            run("remote", "crew", str(remote))
            rc, out = run("sync", "crew")
            check("first sync merges a remote that already has a commit, then pushes",
                  (rc, "pushed" in out, (ws / "README.md").exists()), (0, True, True))
            jo = tmp / "jo-clone"
            subprocess.run(["git", "clone", "-q", str(remote), str(jo)], capture_output=True)
            local_git(jo, "jo")
            (jo / "projects" / "pilot" / "tasks").mkdir(exist_ok=True)
            (jo / "projects" / "pilot" / "tasks" / "jo-lee.md").write_text(
                "# Pilot — Tasks (Jo Lee)\n\n## Open\n\n- [ ] PIL-J4 Jo's own\n"
                "- [ ] PIL-J5 For Kim to do owner:kim-park\n\n## Done\n", encoding="utf-8")
            (jo / "skills").mkdir()
            (jo / "skills" / "proposal.md").write_text("# Proposal\n", encoding="utf-8")
            sh(jo, "add", "-A")
            sh(jo, "commit", "-q", "-m", "jo")
            sh(jo, "push", "-q")
            rc, out = run("sync", "crew")
            check("sync pulls a teammate's work and flags a changed team skill",
                  (rc, "projects/pilot/tasks/jo-lee.md" in out, "STEERS EVERY MEMBER'S MARTY: skills/proposal.md" in out),
                  (0, True, True))
            (ws / "projects" / "pilot" / "tasks.md").write_text("# Pilot\n\n## Open\n\n- [ ] PIL-9 Old style\n",
                                                               encoding="utf-8")
            rc, out = run("sync", "crew")
            check("sync refuses a new shared tasks.md", (rc, "a shared tasks.md doesn't belong" in out), (2, True))
            (ws / "projects" / "pilot" / "tasks.md").unlink()
            jo_md = ws / "projects" / "pilot" / "tasks" / "jo-lee.md"
            jo_text = read(jo_md)

            def refused(name, change, rel_paths):
                change()
                rc, out = run("sync", "crew")
                check(f"sync refuses {name}", (rc, "not synced" in out), (2, True))
                rc2, _ = run("restore", "crew", *rel_paths)
                check(f"restore undoes {name}", (rc2, sh(ws, "status", "--porcelain").stdout.strip()), (0, ""))

            refused("a second line with a teammate's ID",
                    lambda: write(jo_md, jo_text.replace("## Open\n\n", "## Open\n\n- [x] PIL-J4 Forged status:dropped\n")),
                    ["projects/pilot/tasks/jo-lee.md"])
            refused("a profile of a teammate in the shared people/",
                    lambda: write(ws / "people" / "jo-lee.md", "# Jo Lee\n\nPrivate.\n"), ["people/jo-lee.md"])
            refused("a teammate's handle as a profile in the shared people/",
                    lambda: write(ws / "people" / "jo.md", "# Jo\n"), ["people/jo.md"])
            refused("a copy of a teammate's file under another name",
                    lambda: write(pil / "tasks" / "zzz.md", jo_text), ["projects/pilot/tasks/zzz.md"])
            refused("a new file of your own that reuses a teammate's IDs",
                    lambda: write(ws / "tasks" / "kim-park.md", read(ws / "tasks" / "kim-park.md") + "- [ ] PIL-J4 Copied\n"),
                    ["tasks/kim-park.md"])
            write(jo_md, jo_text.replace("PIL-J4 Jo's own", "PIL-J4 Jo's own, with context from Kim"))
            write(pil / "meetings" / "group-kickoff-2026-12-14-2-jo.md", "# Added to by Kim\n")
            rc, out = run("sync", "crew")
            check("sync takes an edit to a teammate's own task, and to their note (anyone may edit anything)",
                  (rc, "pushed" in out), (0, True))
            jo_text = read(jo_md)
            rc, out = tasks_run("done", "PIL-J5")
            rc, out = run("sync", "crew")
            check("sync allows ticking your own task in a teammate's file", (rc, "pushed" in out), (0, True))
            write(ws / "decisions.md", "# Decisions\n\n## Active\n\n")
            run("sync", "crew")
            sh(jo, "pull", "-q", "--no-rebase", "--no-edit")
            with open(jo / "decisions.md", "a", encoding="utf-8") as fh:
                fh.write("### Price (2026-12-14)\nJo's version\n")
            (jo / "skills" / "refunds.md").write_text("# Refunds\n", encoding="utf-8")
            sh(jo, "add", "-A")
            sh(jo, "commit", "-q", "-m", "jo decision")
            sh(jo, "push", "-q")
            with open(ws / "decisions.md", "a", encoding="utf-8") as fh:
                fh.write("### Price (2026-12-14)\nKim's version\n")
            rc, out = run("sync", "crew")
            check("sync stops on a conflict and says how to resolve it",
                  (rc, "changed in both places" in out and "decisions.md" in out, "<<<<<<<" in out), (1, True, True))
            rc, out = run("sync", "crew")
            check("sync won't finish while markers remain", (rc, "still conflicted" in out), (1, True))
            text = read(ws / "decisions.md")
            write(ws / "decisions.md", "\n".join(l for l in text.splitlines()
                                                 if not l.startswith(("<<<<<<<", "=======", ">>>>>>>"))) + "\n")
            write(jo_md, read(jo_md).replace("Jo's own", "Jo's own, edited mid-merge"))
            rc, out = run("restore", "crew", "projects/pilot/tasks/jo-lee.md")
            check("restore mid-merge takes the teammate's version, so the next sync can finish",
                  (rc, "teammate's version" in out, "edited mid-merge" in read(jo_md)), (0, True, False))
            rc, out = run("sync", "crew")
            check("sync finishes the merge, reports what came in with it, and pushes",
                  (rc, "merge finished" in out, "skills/refunds.md" in out, "pushed" in out), (0, True, True, True))
            sh(jo, "pull", "-q", "--no-rebase", "--no-edit")
            text = read(jo / "decisions.md")
            check("both decisions reach the teammate", ("Jo's version" in text, "Kim's version" in text), (True, True))
            _, o1 = tasks_run("add", "--to", "crew/", "First thing")
            _, o2 = tasks_run("add", "--to", "crew/", "Second thing")
            first, second = (re.search(r"CRW-\d+", o).group(0) for o in (o1, o2))
            run("sync", "crew")
            sh(jo, "pull", "-q", "--no-rebase", "--no-edit")
            jo_kim = jo / "tasks" / "kim-park.md"
            write(jo_kim, read(jo_kim).replace(f"{first} First thing", f"{first} First thing due:2026-12-30"))
            with open(jo / "decisions.md", "a", encoding="utf-8") as fh:
                fh.write("\n### Hiring (2026-12-14)\nJo: one engineer.\n")
            sh(jo, "add", "-A")
            sh(jo, "commit", "-q", "-m", "jo edits Kim's task")
            sh(jo, "push", "-q")
            tasks_run("set", second, "due=2026-12-31")
            with open(ws / "decisions.md", "a", encoding="utf-8") as fh:
                fh.write("\n### Office (2026-12-14)\nKim: stay remote.\n")
            rc, out = run("sync", "crew")
            kim_text, dec = read(ws / "tasks" / "kim-park.md"), read(ws / "decisions.md")
            check("edits to neighbouring tasks and two new decisions merge without a conflict",
                  (rc, "pushed" in out, f"{first} First thing due:2026-12-30" in kim_text,
                   "due:2026-12-31" in kim_text, "### Hiring" in dec, "### Office" in dec, "<<<<<<<" in kim_text + dec),
                  (0, True, True, True, True, True, False))
            check("sync names your tasks a teammate changed", f"YOUR TASKS A TEAMMATE CHANGED: {first} (due 2026-12-30)" in out,
                  True)
            sh(jo, "pull", "-q", "--no-rebase", "--no-edit")
            _, o3 = tasks_run("add", "--to", "crew/", "Kim's new one")
            clash = re.search(r"CRW-\d+", o3).group(0)
            jo_ws = jo / "tasks" / "jo-lee.md"
            write(jo_ws, (read(jo_ws) if jo_ws.exists() else "# Crew — Tasks\n\n## Open\n\n## Done\n")
                  .replace("## Open\n", f"## Open\n\n- [ ] {clash} Jo's new one\n", 1))
            sh(jo, "add", "-A")
            sh(jo, "commit", "-q", "-m", "jo takes the same number")
            sh(jo, "push", "-q")
            rc, out = run("sync", "crew")
            kim_line = next((l for l in read(ws / "tasks" / "kim-park.md").splitlines() if "Kim's new one" in l), "")
            check("two people take the same number: the one not yet shared is renumbered, and sync says so",
                  (rc, "RENUMBERED YOUR NEW TASKS" in out, clash in kim_line, f"was {clash}" in read(ws / "tasks" / "kim-park.md"),
                   "pushed" in out), (0, True, False, True, True))
            check("the merge driver is set up for this workspace",
                  ("merge-driver" in sh(ws, "config", "merge.marty.driver").stdout,
                   "tasks/*.md merge=marty" in read(ws / ".gitattributes")), (True, True))
            write(ws / "team.md", read(ws / "team.md").replace("- Jo Lee", "- Jo Lee (j)"))
            rc, out = tasks_run("done", "PIL-J5")
            rc2, out2 = tasks_run("add", "--to", "crew/", "Blocked")
            check("a team.md line that doesn't read stops every write (it never opens a member's files)",
                  (rc, "needs fixing" in out, rc2, "needs fixing" in out2), (2, True, 2, True))
            sh(ws, "checkout", "-q", "--", "team.md")
            (ws / "projects" / "_archive").mkdir()
            shutil.move(str(pil), str(ws / "projects" / "_archive" / "pilot"))
            rc, out = run("sync", "crew")
            check("archiving a closed project moves teammates' files unchanged, and sync accepts it",
                  (rc, "pushed" in out), (0, True))
            ignored = sh(ws, "check-ignore", "projects/x/.tasks.lock", "projects/x/sources/state.md",
                         "projects/x/meetings/transcripts/group-x-2026-12-14.md", "projects/x/ideas/a.md").stdout
            check("lock files, source state, raw transcripts and ideas never reach the repo",
                  [x in ignored for x in (".tasks.lock", "sources/state.md", "transcripts/group-x", "ideas/a.md")],
                  [True] * 4)
            settings_before = read(tmp / "me" / "settings.md")
            rc, out = run("restore", "crew", "../../me/settings.md")
            rc2, out2 = run("restore", "crew", "projects")
            check("restore never touches anything outside the workspace, or a whole folder",
                  (rc, (tmp / "me" / "settings.md").exists() and read(tmp / "me" / "settings.md") == settings_before,
                   rc2), (2, True, 2))
            rc, out = run("join", str(remote), "crew")
            check("join refuses a workspace that already exists", rc, 2)
            plainrepo = tmp / "plain.git"
            subprocess.run(["git", "clone", "-q", "--bare", str(seed), str(plainrepo)], capture_output=True)
            rc, out = run("join", str(plainrepo), "plain")
            check("join of a repository with no team.md keeps nothing",
                  (rc, "no team.md" in out, (tmp / "workspaces" / "plain").exists()), (2, True, False))
            rc, out = run("join", str(remote), "crew2")
            check("join clones, says who you are, and starts your own settings file",
                  (rc, (tmp / "workspaces" / "crew2" / "team.md").exists(), "you: kim-park (Kim Park)" in out,
                   (tmp / "me" / "workspaces" / "crew2.md").exists()), (0, True, True, True))
            check("join notes the repository in me/workspaces/, for your other computers",
                  f"- repo: {remote}" in read(tmp / "me" / "workspaces" / "crew2.md"), True)
            (tmp / "me" / "settings.md").write_text("- name: Pat Doe\n", encoding="utf-8")
            rc, out = run("sync", "crew")
            check("someone not yet in team.md can still pull", (rc, "pulling only" in out), (0, True))
            (tmp / "me" / "settings.md").write_text("- name: Kim Park\n", encoding="utf-8")
            fresh = tmp / "workspaces" / "fresh"
            fresh.mkdir()
            (fresh / "workspace.md").write_text("# Workspace: Fresh\n\n- key: FRE\n", encoding="utf-8")
            run("init", "fresh", *members, "--apply")
            local_git(fresh, "kim")
            write(fresh / "tasks.md", "# Fresh\n\n## Open\n\n- [ ] FRE-9 Old style\n")
            rc, out = run("sync", "fresh")
            check("the very first commit is checked too", (rc, "a shared tasks.md" in out), (2, True))
            shutil.copytree(str(real / "tools" / "templates"), str(tmp / "tools" / "templates"))
            solo = tmp / "workspaces" / "solo"
            (solo / "projects" / "web").mkdir(parents=True)
            write(solo / "workspace.md", "# Workspace: Solo\n\n- key: SOL\n\n## What This Is\n\nMine.\n")
            write(solo / "projects" / "web" / "project.md", "# Project: Web\n\n- status: active\n- key: WEB\n")
            write(solo / "projects" / "web" / "tasks.md", "# Web — Tasks\n\n## Open\n\n- [ ] WEB-1 Build it\n\n## Done\n")
            share = ("share-project", "solo/web", "--as", "web-client", "--member", "Kim Park",
                     "--member", "Cy Vendor")
            wc = tmp / "workspaces" / "web-client"
            rc, out = run(*share)
            check("share-project shows the plan and changes nothing", (rc, "--apply" in out, wc.exists()), (0, True, False))
            rc, out = run(*share, "--apply")
            check("share-project moves the project into a team workspace of its own, and says where it went",
                  (rc, (wc / "team.md").exists(), "WEB-1 Build it" in read(wc / "projects" / "web" / "tasks" / "kim-park.md"),
                   (solo / "projects" / "web").exists(), "`web-client`" in read(solo / "workspace.md"),
                   (wc / ".git").exists()), (0, True, True, False, True, True))
            rc, out = run(*share, "--apply")
            check("share-project refuses a project that isn't there any more", rc, 2)

            # join takes the name team.md records, and never guesses one
            rc, out = run("join", str(remote))
            check("join with no name uses the one team.md records", (rc, "workspaces/crew is a repository already" in out),
                  (2, True))
            check("init records the workspace's name and the transcripts setting in team.md",
                  ("- workspace: crew" in read(ws / "team.md"), "- transcripts: local" in read(ws / "team.md")), (True, True))
            bare_wc = tmp / "web-client.git"
            subprocess.run(["git", "init", "-q", "--bare", str(bare_wc)], capture_output=True)
            local_git(wc, "kim")
            run("remote", "web-client", str(bare_wc))
            run("sync", "web-client")
            shutil.move(str(wc), str(tmp / "web-client-aside"))
            rc, out = run("join", str(bare_wc))
            check("join with no name: the folder is named from team.md, and nothing temporary is left",
                  (rc, (tmp / "workspaces" / "web-client" / "team.md").exists(),
                   [d.name for d in (tmp / "workspaces").iterdir() if d.name.startswith(".joining")]), (0, True, []))
            nameless = tmp / "nameless-work"
            nameless.mkdir()
            write(nameless / "team.md", "# Team\n\n## Members\n\n- Kim Park\n- Jo Lee\n")
            sh(nameless, "init", "-q")
            local_git(nameless, "jo")
            sh(nameless, "add", "-A")
            sh(nameless, "commit", "-q", "-m", "old team.md")
            rc, out = run("join", str(nameless))
            check("join with no name and none recorded refuses, asking for one",
                  (rc, "doesn't record its name" in out, [d.name for d in (tmp / "workspaces").iterdir()
                                                           if d.name.startswith(".joining") or d.name == "nameless-work"]),
                  (2, True, []))

            # raw transcripts: a setting, and a hand-edited .gitignore counts as shared
            text = read(ws / "team.md")
            write(ws / "team.md", re.sub(r"## Settings\n\n(- .*\n)+\n", "", text))
            write(ws / ".gitignore", "\n".join(l for l in read(ws / ".gitignore").splitlines() if l != TRANSCRIPTS_LINE)
                  + "\n# transcripts are shared\n")
            tasks._TEAM_CACHE.clear()
            check("a .gitignore with the transcripts line taken out by hand counts as shared", transcripts_mode(ws), "shared")
            write(ws / "projects" / "web" / "meetings" / "transcripts" / "call-2026-12-14.md", "Raw words.\n")
            rc, out = run("sync", "crew")
            check("sync shares the transcript, and never puts the line back",
                  (rc, bool(sh(ws, "ls-files", "projects/web/meetings/transcripts/call-2026-12-14.md").stdout.strip()),
                   TRANSCRIPTS_LINE in read(ws / ".gitignore")), (0, True, False))
            rc, out = run("settings", "crew")
            check("settings writes down what's true now: the name, and transcripts shared",
                  (rc, "- workspace: crew" in read(ws / "team.md"), "- transcripts: shared" in read(ws / "team.md"),
                   TRANSCRIPTS_LINE in read(ws / ".gitignore")), (0, True, True, False))
            rc, out = run("settings", "crew", "--transcripts", "local")
            check("settings --transcripts local puts the line back, and says shared ones stay",
                  (rc, TRANSCRIPTS_LINE in read(ws / ".gitignore"), "- transcripts: local" in read(ws / "team.md"),
                   "stay there" in out), (0, True, True, True))
            rc, out = run("settings", "crew", "--transcripts", "shared")
            check("settings --transcripts shared takes it out again, and warns that waiting transcripts will go",
                  (rc, TRANSCRIPTS_LINE in read(ws / ".gitignore"), transcripts_mode(ws), "go to the team" in out),
                  (0, False, "shared", True))
            rc, out = run("status", "crew")
            check("status shows the workspace's name and the transcripts setting",
                  ("workspace name: crew" in out, "raw transcripts: shared" in out), (True, True))

            # your own older copy of a team's workspace
            old = tmp / "workspaces" / "acme"
            (old / "projects" / "site" / "tasks").mkdir(parents=True)
            write(old / "workspace.md", "# Workspace: Acme\n\n- key: ACM\n")
            write(old / "projects" / "site" / "project.md", "# Project: Site\n\n- key: SIT\n")
            write(old / "projects" / "site" / "tasks.md", "# Site\n\n## Open\n\n- [ ] SIT-4 Launch it\n\n## Done\n\n"
                                                         "- moved SIT-2 → SIT-3 (2026-12-01)\n")
            rc, out = run("set-aside", "acme")
            check("set-aside shows the plan and changes nothing", (rc, "SIT becomes SITO" in out, old.exists()), (0, True, True))
            rc, out = run("set-aside", "acme", "--apply")
            moved = tmp / "workspaces" / "acme-old"
            st = read(moved / "projects" / "site" / "tasks.md")
            check("set-aside: <ws>-old, its keys and every ID with a letter O, tombstones included",
                  (rc, old.exists(), "- key: SITO" in read(moved / "projects" / "site" / "project.md"),
                   "- key: ACMO" in read(moved / "workspace.md"), "SITO-4 Launch it" in st, "moved SITO-2 → SITO-3" in st),
                  (0, False, True, True, True, True))
            rc, out = tasks_run("show", "SITO-4")
            check("...and tasks.py finds the task by its new ID", rc, 0)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
        REPO = tasks.REPO = real
        tasks._SETTINGS_CACHE.clear()
        tasks._TEAM_CACHE.clear()
        for k in ("MARTY_TODAY", "GIT_CONFIG_GLOBAL", "GIT_CONFIG_NOSYSTEM"):
            os.environ.pop(k, None)
        os.environ.update(saved_env)
    print(f"\n{passed} passed, {failed} failed")
    return 1 if failed else 0


if __name__ == "__main__":
    if "--self-test" in sys.argv:
        sys.exit(self_test())
    sys.exit(main())
