#!/usr/bin/env python3
"""Move a pre-workspaces Marty to the current layout. Dry run unless --apply.

Old layout                         New layout
  memory/{me,decisions,...}.md       me/
  core/values.md, north-star.md      me/values.md, me/north-star.md      (your edits)
  core/active-config.md Settings     me/settings.md                      (your values)
  core/active-analogy.md             me/analogy.md                       (only if you edited it)
  ideas/                             me/ideas/
  people/                            workspaces/<ws>/people/
  sources.md                         workspaces/<ws>/sources.md          (your edits)
  missions/<m>/                      workspaces/<ws>/projects/<m>/
    mission.md                         project.md (+ status/health/key header, Milestones table)
    memory/decisions.md                decisions.md
    memory/open-threads.md             workstreams/<one file per ### thread> + knowledge-map rows
    outreach/, transcripts/            meetings/, meetings/transcripts/
  missions/_archive/<m>/             workspaces/<ws>/projects/_archive/<m>/

Your personal edits to tracked product files would block `git pull`, so on an
old checkout the script first checks that a fast-forward pull can work, then
copies every locally modified tracked file to me/_from-old-layout/ (your
data folder), restores the originals, and pulls
(fast-forward only). Nothing is deleted or overwritten: anything it can't place
is left where it is and listed in the report, and a name already taken in an
_archive/ folder gets a -2 suffix.

Safe to run again. Once a run has finished (me/_from-old-layout/MIGRATION.md),
a later run never re-applies the old settings or replaces a workspace's
sources.md; a run that stopped halfway (MIGRATION.partial) picks up where it
left off. Every file is read and written byte-for-byte, so a stray non-UTF-8
character can't stop it.

Run it before pulling, straight from the fetched code:
    git fetch origin
    git show origin/main:tools/migrate.py | python3 - --workspace "Acme"            # the plan
    git show origin/main:tools/migrate.py | python3 - --workspace "Acme" --apply    # do it
Already on the new version (git pull worked):
    python3 tools/migrate.py --workspace "Acme" [--apply]

Options: --workspace NAME (where people, sources, and missions go), --kind
(company | client | own business | personal | other), --no-pull, --repo PATH.
Old action markers stay in the workstream files; /marty-thread-review turns
them into tasks.
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import re
import shutil
import subprocess
import sys
from pathlib import Path

PERSONAL_TRACKED = {
    "core/values.md": "me/values.md",
    "core/north-star.md": "me/north-star.md",
    "core/active-analogy.md": "me/analogy.md",
}
# old personal files, and a line that's only there while the file is still the untouched template
TEMPLATE_MARKS = {"core/values.md": "[Value 1 Name]", "core/north-star.md": "[Describe the person you are becoming",
                  "sources.md": "[DM channel id]", "core/active-config.md": None}
BACKUP = Path("me") / "_from-old-layout"
MIGRATED_MARK = "Workstreams migrated from open-threads.md on"


def read_text(p: Path) -> str:
    return p.read_bytes().decode("utf-8", "surrogateescape")  # byte-exact round trip


def write_text(p: Path, text: str):
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_bytes(text.encode("utf-8", "surrogateescape"))


def free_path(p: Path) -> Path:
    """p, or p-2, p-3 ... so an earlier file there is never replaced."""
    cand, n = p, 2
    while cand.exists() or cand.is_symlink():
        cand, n = p.with_name(f"{p.stem}-{n}{p.suffix}"), n + 1
    return cand


class Plan:
    def __init__(self, repo: Path, apply: bool):
        self.repo, self.apply, self.lines, self.notes = repo, apply, [], []

    def say(self, line: str):
        self.lines.append(line)
        print(("  " if self.apply else "  would ") + line)

    def note(self, line: str):
        self.notes.append(line)

    def move(self, src: Path, dest: Path):
        r = self.repo
        if dest.exists():
            self.note(f"left in place (destination exists): {src.relative_to(r)} -> {dest.relative_to(r)}")
            return False
        self.say(f"move {src.relative_to(r)} -> {dest.relative_to(r)}")
        if self.apply:
            dest.parent.mkdir(parents=True, exist_ok=True)
            shutil.move(str(src), str(dest))
        return True

    def write(self, path: Path, text: str, what: str):
        self.say(f"{what} {path.relative_to(self.repo)}")
        if self.apply:
            write_text(path, text)


def git(repo: Path, *args, check=True) -> str:
    r = subprocess.run(["git", "-C", str(repo), *args], capture_output=True, text=True, errors="replace")
    if check and r.returncode != 0:
        raise SystemExit(f"git {' '.join(args)} failed: {r.stderr.strip()}")
    return r.stdout


# Where the templates live: tools/templates/ now, core/templates/ in the first workspaces release
TEMPLATE_ROOTS = ("tools/templates", "core/templates")


def template(repo: Path, *candidates: str) -> Path:
    """The first candidate that exists. The forms are named by kind now (workspace/project/...);
    earlier checkouts mirrored the data tree (workspaces/{workspace}/...) or were flat (project/...),
    and a checkout that hasn't pulled yet still has those."""
    for root in TEMPLATE_ROOTS:
        for c in candidates:
            p = repo / root / c
            if p.exists():
                return p
    raise SystemExit(f"template not found: {TEMPLATE_ROOTS[0]}/{candidates[0]} (is this checkout up to date?)")


def is_git(repo: Path) -> bool:
    return (repo / ".git").exists()


def on_new_version(repo: Path) -> bool:
    """The workspaces layout: core/tasks.md plus a templates folder (in either place)."""
    return (repo / "core" / "tasks.md").exists() and any((repo / r).is_dir() for r in TEMPLATE_ROOTS)


def upstream_replaced(repo: Path) -> bool:
    """HEAD and its upstream share no history: the public repository's history was replaced
    (it was, on 2026-12-12), so `git pull` can never fast-forward."""
    r = subprocess.run(["git", "-C", str(repo), "merge-base", "HEAD", "@{u}"], capture_output=True, text=True)
    return r.returncode != 0


def on_old_upstream(repo: Path) -> bool:
    """With a replaced upstream: is HEAD somewhere on the history the upstream used to have, i.e.
    this checkout has no commits of its own? The upstream's reflog remembers where it pointed:
    each line of its log file starts with the old and new value (a clone doesn't log the first
    value, but the fetch that replaced it records it as the old one)."""
    ref = git(repo, "rev-parse", "--symbolic-full-name", "@{u}", check=False).strip()
    if not ref:
        return False
    olds = []
    log = repo / git(repo, "rev-parse", "--git-path", f"logs/{ref}", check=False).strip()
    if log.is_file():
        for line in read_text(log).splitlines():
            olds += line.split(" ")[:2]
    olds += git(repo, "rev-list", "--walk-reflogs", ref, check=False).split()
    for c in dict.fromkeys(o for o in olds if o.strip("0")):
        if subprocess.run(["git", "-C", str(repo), "merge-base", "--is-ancestor", "HEAD", c],
                          capture_output=True).returncode == 0:
            return True
    return False


def changed_tracked(repo: Path) -> list:
    """Tracked files with local changes (`git status --porcelain -z`, so odd names come back as-is)."""
    fields = git(repo, "status", "--porcelain", "-z").split("\0")
    out, i = [], 0
    while i < len(fields):
        entry = fields[i]
        i += 1
        if len(entry) < 4:
            continue
        code, path = entry[:2], entry[3:]
        if "R" in code or "C" in code:
            i += 1  # a rename or copy is followed by its original path
        if code == "??":
            continue
        out.append(path)
    return out


def detect_name(repo: Path, changed: list) -> str | None:
    """The old README suggested replacing [client] with your name across the repo.
    Recover that name by lining up edited lines against the committed ones."""
    counts = {}
    for rel in changed:
        if not rel.endswith(".md") or not (repo / rel).exists():
            continue
        old = git(repo, "show", f"HEAD:{rel}", check=False)
        if "[client]" not in old:
            continue
        ol, nl = old.splitlines(), read_text(repo / rel).splitlines()
        if len(ol) != len(nl):
            continue
        for a, b in zip(ol, nl):
            if a == b or "[client]" not in a:
                continue
            m = re.match("^" + re.escape(a).replace(re.escape("[client]"), "(.+?)") + "$", b)
            if m:
                for g in m.groups():
                    counts[g] = counts.get(g, 0) + 1
    return max(counts, key=counts.get) if counts else None


def slugify(text: str, limit: int = 60) -> str:
    s = re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")
    return (s[:limit].rstrip("-") or "item")


def listdir(p: Path):
    return sorted(x for x in p.iterdir() if not x.name.startswith(".")) if p.is_dir() else []


def old_data(repo: Path) -> dict:
    found = {
        "memory": [p for p in listdir(repo / "memory") if p.name != "README.md"],
        "people": [p for p in listdir(repo / "people") if p.name not in ("README.md", "_template.md")],
        "ideas": [p for p in listdir(repo / "ideas") if p.name != "README.md"],
        "missions": [p for p in listdir(repo / "missions") if p.is_dir() and p.name not in ("_template", "_archive")],
        "archived": listdir(repo / "missions" / "_archive"),
    }
    found["any"] = any(found[k] for k in ("memory", "people", "ideas", "missions", "archived"))
    return found


# ── phase 1: get onto the new product version ───────────────────────────────

def pre_pull(repo: Path, plan: Plan, pull: bool) -> bool:
    """On an old checkout: check a fast-forward pull can work, back up + restore personal edits,
    then pull. Returns True when the new templates are in place afterwards."""
    if on_new_version(repo):
        return True
    print("This checkout is the old version (before workspaces). Step 1: make `git pull` clean.")
    if not is_git(repo):
        raise SystemExit("not a git checkout: download the new version, copy your memory/, people/, "
                         "missions/, ideas/ and edited core files next to it, then run this script there")
    replaced = False
    if pull:  # before touching anything: can a fast-forward pull work at all?
        upstream = git(repo, "rev-parse", "--abbrev-ref", "--symbolic-full-name", "@{u}", check=False).strip()
        if not upstream:
            raise SystemExit("this branch has no upstream, so `git pull` can't update it. Nothing was changed. "
                             "Set one (git branch -u origin/main), or merge the new version yourself, then run "
                             "`python3 tools/migrate.py --apply ...`")
        replaced = upstream_replaced(repo)
        if replaced and not on_old_upstream(repo):
            raise SystemExit("the public repository's history was replaced on 2026-12-12, and this checkout has "
                             "commits of its own, so it can't move onto the new history by itself. Nothing was "
                             "changed. Clone the new version into a fresh folder, copy your memory/, people/, "
                             "missions/ and ideas/ folders and your edited core/values.md, core/north-star.md, "
                             "core/active-config.md and sources.md into it, then run "
                             "`python3 tools/migrate.py --workspace \"<name>\" --apply` there.")
        ahead = "0" if replaced else git(repo, "rev-list", "--count", "@{u}..HEAD", check=False).strip()
        if ahead and ahead != "0":
            raise SystemExit(f"your branch has {ahead} local commit(s), so a fast-forward pull isn't possible. "
                             "Nothing was changed. Merge the new version yourself, then run "
                             "`python3 tools/migrate.py --apply ...`")
    changed = changed_tracked(repo)
    name = detect_name(repo, changed)
    if name:
        plan.say(f"remember your name ({name}) for me/settings.md")
        if plan.apply:
            write_text(repo / BACKUP / "name.txt", name + "\n")
    for rel in changed:
        src = repo / rel
        dest = repo / BACKUP / rel
        if src.exists():
            plan.say(f"back up your edited {rel} -> {dest.relative_to(repo)}")
            if plan.apply:
                dest.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(str(src), str(dest))
    if changed:
        plan.say(f"restore {len(changed)} tracked file(s) to their committed version")
        if plan.apply:
            git(repo, "reset", "-q", "--", *changed, check=False)
            git(repo, "checkout", "-q", "HEAD", "--", *changed)
    if not pull:
        plan.say("stop here (--no-pull): run `git pull`, then `python3 tools/migrate.py --apply ...`")
        return False
    if replaced:
        plan.say("move onto the public repository's new history (`git reset --hard` to it): it was replaced on "
                 "2026-12-12, so `git pull` can't. Your edits are backed up first, and folders git doesn't "
                 "track (memory/, people/, missions/, ideas/) aren't touched")
    else:
        plan.say("git pull --ff-only")
    if plan.apply:
        cmd = ["reset", "-q", "--hard", "@{u}"] if replaced else ["pull", "--ff-only"]
        r = subprocess.run(["git", "-C", str(repo), *cmd], capture_output=True, text=True, errors="replace")
        if r.returncode != 0:
            raise SystemExit(f"git {' '.join(cmd)} failed: {r.stderr.strip()}\nYour edited files are backed up in "
                             f"{BACKUP}/. Fix the pull, then run `python3 tools/migrate.py --apply ...`")
        print(r.stdout.strip())
        if not (repo / "tools" / "tasks.py").exists() or not on_new_version(repo):
            raise SystemExit("the pull didn't bring the new version (no tools/tasks.py). If origin is your own copy, "
                             "add the template as a remote named `marty`, pull from it (git pull marty main), then run "
                             f"`python3 tools/migrate.py --apply ...`. Your edited files are in {BACKUP}/.")
        return True
    return False


# ── phase 2: move the data ──────────────────────────────────────────────────

SET_RE = re.compile(r"^[-*]\s+([a-z_]+):[ \t]*(.*?)[ \t]*(?:[ \t]#[ \t].*)?$", re.M)


def parse_settings(text: str) -> dict:
    """`- key: value   # comment` lines; a value may be several words."""
    return {m.group(1): m.group(2) for m in SET_RE.finditer(text) if m.group(2)}


def settings_section(cfg: str) -> str:
    m = re.search(r"^## Settings[ \t]*$(.*?)(?=^## |\Z)", cfg, re.M | re.S)
    return m.group(1) if m else ""


def active_missions(text: str) -> set | None:
    m = re.search(r"^## Active Missions\s*$(.*?)(?=^## |\Z)", text, re.M | re.S)
    if not m:
        return None
    return set(re.findall(r"missions/([^/`\s]+)/", m.group(1)))


def split_threads(text: str):
    """open-threads.md -> (threads [(title, body)], closed_text)."""
    act = re.search(r"^## Active\s*$", text, re.M)
    clo = re.search(r"^## Closed\s*$", text, re.M)
    active = text[act.end():clo.start() if clo and clo.start() > act.end() else len(text)] if act else ""
    closed = text[clo.start():] if clo else ""
    threads, title, buf = [], None, []
    for line in active.splitlines():
        if line.startswith("### "):
            if title is not None:
                threads.append((title, "\n".join(buf).strip("\n")))
            title, buf = line[4:].strip(), []
        elif title is not None:
            buf.append(line)
    if title is not None:
        threads.append((title, "\n".join(buf).strip("\n")))
    return threads, closed.strip()


def thread_slug(title: str, taken: set) -> str:
    t = re.sub(r"^\d+[.)]\s*", "", title)
    t = re.sub(r"\s*\((?:\d{4}-\d{2}-\d{2}[^)]*|ongoing)\)\s*$", "", t)
    base = slugify(t)
    slug, n = base, 2
    while slug in taken:
        slug, n = f"{base}-{n}", n + 1
    taken.add(slug)
    return slug


def archive_original(plan: Plan, src: Path, pdir: Path, name: str):
    dest = free_path(pdir / "_archive" / name)
    plan.say(f"keep the original as {dest.relative_to(plan.repo)}")
    if plan.apply:
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.move(str(src), str(dest))


def migrate_project(repo: Path, pdir: Path, plan: Plan, status: str, key: str, today: str):
    mission = pdir / "mission.md"
    project = pdir / "project.md"
    if mission.exists() and not project.exists():
        text = read_text(mission)
        text = re.sub(r"^# Mission:\s*", "# Project: ", text, count=1, flags=re.M)
        header = (f"\n- status: {status}                # active | paused | done\n"
                  f"- health: on track              # on track | at risk | off track\n"
                  f"- owner: me\n- key: {key}                    # task-ID prefix\n"
                  f"- started: unknown              # migrated {today}\n- target: none\n")
        lines = text.splitlines()
        h1 = next((i for i, l in enumerate(lines) if l.startswith("# ")), None)
        lines = lines[:h1 + 1] + header.splitlines() + lines[h1 + 1:] if h1 is not None else header.splitlines() + lines
        text = "\n".join(lines).rstrip("\n") + "\n"
        if not re.search(r"^## Milestones", text, re.M):
            text += "\n## Milestones\n\n| ID | Milestone | Target | Status |\n|----|-----------|--------|--------|\n"
        plan.write(project, text, f"turn mission.md into (status {status}, key {key})")
    if mission.exists() and (project.exists() or not plan.apply):
        archive_original(plan, mission, pdir, "mission.md")
    mem = pdir / "memory"
    if (mem / "decisions.md").exists():
        plan.move(mem / "decisions.md", pdir / "decisions.md")
    ot = mem / "open-threads.md"
    km = pdir / "knowledge-map.md"
    km_text = read_text(km) if km.exists() else "# Knowledge Map\n"
    if ot.exists() and MIGRATED_MARK not in km_text:
        threads, closed = split_threads(read_text(ot))
        taken = {p.stem for p in listdir(pdir / "workstreams")}
        rows = []
        for title, body in threads:
            slug = thread_slug(title, taken)
            text = (f"# {title}\n\n**Migrated from open-threads.md on {today}.** The current state is in the "
                    f"newest entries below. `/marty-thread-review` distills it and turns its action markers "
                    f"into tasks.\n\n## Log\n\n{body}\n")
            plan.write(pdir / "workstreams" / f"{slug}.md", text, "write workstream")
            rows.append(f"| {title.replace('|', '/')} | — | — | `workstreams/{slug}.md` | |")
        closed_file = free_path(pdir / "_archive" / "open-threads-closed.md")
        if closed:
            plan.write(closed_file, f"# Closed threads (before migration, {today})\n\n{closed}\n", "write")
        km_text = km_text.rstrip("\n") + (
            f"\n\n## Active\n\n{MIGRATED_MARK} {today}; "
            "fill in the state and trigger words as you go.\n\n"
            "| Workstream | Current state (one line) | Trigger words | Read first | Also check |\n"
            "|------------|--------------------------|---------------|------------|------------|\n"
            + "\n".join(rows) + "\n\n## Closed\n\n| Workstream | Outcome | File |\n|------------|---------|------|\n"
            + (f"| (closed before migration) | see file | `_archive/{closed_file.name}` |\n" if closed else ""))
        plan.write(km, km_text, "add workstream rows to")
    if ot.exists():
        archive_original(plan, ot, pdir, "open-threads.md")
    for p in listdir(mem):
        plan.move(p, free_path(pdir / "_archive" / p.name))
    if mem.is_dir() and plan.apply and not listdir(mem):
        mem.rmdir()
    if (pdir / "outreach").is_dir():
        plan.move(pdir / "outreach", pdir / "meetings")
    if (pdir / "transcripts").is_dir():
        plan.move(pdir / "transcripts", pdir / "meetings" / "transcripts")
    if not (pdir / "tasks.md").exists():
        tmpl = read_text(template(repo, "workspace/project/tasks.md", "workspaces/{workspace}/projects/{project}/tasks.md",
                                  "project/tasks.md"))
        first = read_text(project).splitlines()[:1] if project.exists() else []
        name = re.sub(r"^# (?:Mission|Project):\s*", "", first[0]) if first else pdir.name
        plan.write(pdir / "tasks.md", tmpl.replace("{Name}", name).replace("{KEY}", key), "create")
    if plan.apply:
        for f in pdir.rglob("*.md"):
            if "_archive" in f.parts or "pulled" in f.parts or "transcripts" in f.parts:
                continue
            t = read_text(f)
            new = t.replace("outreach/", "meetings/").replace("memory/decisions.md", "decisions.md")
            if new != t:
                write_text(f, new)


SKIP_REWRITE = {"_archive", "_from-old-layout", "transcripts", "pulled", "evidence"}


def rewrite_refs(repo: Path, plan: Plan, ws: str, projects: list):
    """Old root-relative links inside your notes (people profiles, decisions, workstreams...) point at
    the old layout. Repoint them. Archives, transcripts, snapshots, and evidence stay verbatim."""
    names = "|".join(re.escape(p) for p in sorted(projects, key=len, reverse=True)) or r"(?!x)x"
    W = f"workspaces/{ws}"
    shared = [
        (rf"\bmissions/(_archive/)?({names})/memory/decisions\.md", rf"{W}/projects/\1\2/decisions.md"),
        (rf"\bmissions/(_archive/)?({names})/memory/open-threads\.md", rf"{W}/projects/\1\2/knowledge-map.md"),
        (rf"\bmissions/(_archive/)?({names})/outreach/", rf"{W}/projects/\1\2/meetings/"),
        (rf"\bmissions/(_archive/)?({names})/transcripts/", rf"{W}/projects/\1\2/meetings/transcripts/"),
        (rf"\bmissions/(_archive/)?({names})/", rf"{W}/projects/\1\2/"),
        (r"\bcore/active-config\.md\b", "me/settings.md"),
        (r"(?<![\w/.-])people/index\.md", f"{W}/people/index.md"),
        (r"(?<![\w/.-])people/([a-z0-9][a-z0-9-]*\.md)", rf"{W}/people/\1"),
    ]
    root_memory = [(r"(?<![\w/.-])memory/((?:me|decisions|open-threads)(?:-archive[\w-]*)?\.md)", r"me/\1")]
    local_memory = [(r"(?<![\w/.-])memory/open-threads\.md", "knowledge-map.md"),
                    (r"(?<![\w/.-])memory/decisions\.md", "decisions.md")]
    # A bare outreach/<file> outside a project doesn't say which project: find the note.
    where = {}
    for d in sorted((repo / "workspaces" / ws / "projects").glob("**/meetings")):
        for m in d.glob("*.md"):
            where.setdefault(m.name, []).append(str(m.parent.relative_to(repo)))

    def locate(match):
        hits = where.get(match.group(1), [])
        return f"{hits[0]}/{match.group(1)}" if len(hits) == 1 else match.group(0)

    changed, leftovers = 0, []
    for base in (repo / "me", repo / "workspaces" / ws):
        for f in sorted(base.rglob("*.md")):
            rel = f.relative_to(repo)
            if SKIP_REWRITE & set(rel.parts):
                continue
            t = read_text(f)
            new = t
            for pat, rep in shared + (local_memory if "projects" in rel.parts else root_memory):
                new = re.sub(pat, rep, new)
            if "projects" not in rel.parts:
                new = re.sub(r"(?<![\w/.-])outreach/([\w.-]+\.md)", locate, new)
            if new != t:
                changed += 1
                if plan.apply:
                    write_text(f, new)
            if re.search(r"\bmissions/[a-z_{]|(?<![\w/.-])memory/(?:me|decisions|open-threads)\.md", new):
                leftovers.append(str(rel))
    plan.say(f"repoint old-layout links in {changed} of your notes (people, decisions, workstreams, artifacts)")
    if leftovers:
        plan.note("old-layout paths that weren't safe to rewrite automatically: "
                  + ", ".join(leftovers[:8]) + (f" … (+{len(leftovers) - 8})" if len(leftovers) > 8 else ""))


def post_pull(repo: Path, plan: Plan, ws_name: str | None, kind: str):
    sys.path.insert(0, str(repo / "tools"))
    import tasks  # noqa: E402
    import scaffold  # noqa: E402
    tasks.REPO = scaffold.REPO = repo
    today = tasks.today().isoformat()
    data = old_data(repo)
    backup = repo / BACKUP
    marker = backup / "MIGRATION.partial"
    done_before = (backup / "MIGRATION.md").exists()
    resume = {}
    if marker.exists():
        try:
            resume = json.loads(read_text(marker))
        except ValueError:
            resume = {}
        if not isinstance(resume, dict):
            resume = {}
        plan.say("pick up the migration that stopped halfway (" + BACKUP.as_posix() + "/MIGRATION.partial)")
    ws_name = ws_name or resume.get("workspace")

    def user_version(rel: str):
        """The user's own copy of an old tracked file: parked in the backup, or still in place with
        real content (not the untouched template)."""
        b = backup / rel
        if b.exists():
            return b
        w = repo / rel
        if rel in TEMPLATE_MARKS and w.exists():
            mark = TEMPLATE_MARKS[rel]
            if not (mark and mark in read_text(w)):
                return w
        return None

    # Everything that can stop the run is checked before anything is written.
    sources_src = None if done_before else user_version("sources.md")
    needs_ws = bool(data["people"] or data["missions"] or data["archived"] or sources_src)
    if needs_ws and not ws_name:
        raise SystemExit("\nGive a workspace for your people and missions: --workspace \"Acme\" "
                         "(your employer, client, or business; \"Personal\" works too). Nothing was changed.")
    ws = slugify(ws_name, 40) if ws_name else None
    wdir = repo / "workspaces" / ws if ws else None
    if needs_ws and wdir.exists() and not (wdir / "workspace.md").exists():
        raise SystemExit(f"workspaces/{ws}/ exists but has no workspace.md, so it isn't a workspace Marty knows. "
                         f"Move it aside or pick another --workspace name. Nothing was changed.")
    projects_done = sorted(set(resume.get("projects") or []))
    projects_now = [p.name for p in data["missions"] + data["archived"]]
    if plan.apply:
        write_text(marker, json.dumps({"workspace": ws_name, "ws": ws,
                                       "projects": sorted(set(projects_done) | set(projects_now))}) + "\n")

    def scaffolded(fn, ns):
        try:
            return fn(ns)
        except scaffold.Refuse as e:
            raise SystemExit(f"can't continue: {e}. Your data is untouched or already moved; fix that and run again.")

    # Without a git pull (a private copy, a download), old personal files are still in place.
    # Use them when they hold real content, and park them in the backup folder.
    for rel, mark in TEMPLATE_MARKS.items():
        w = repo / rel
        if not w.exists():
            continue
        if mark and mark in read_text(w):
            plan.say(f"remove {rel}: it's the untouched template, nothing personal in it")
            if plan.apply:
                w.unlink()
            continue
        dest = free_path(backup / rel)  # an earlier run's copy there is never replaced
        plan.say(f"park your old {rel} in {dest.relative_to(repo)}")
        if dest != backup / rel:
            plan.note(f"{rel} was back at the top level after an earlier migration: parked as "
                      f"{dest.relative_to(repo)}; merge it by hand if it matters")
        if plan.apply:
            dest.parent.mkdir(parents=True, exist_ok=True)
            shutil.move(str(w), str(dest))
    if sources_src is not None and plan.apply:
        sources_src = user_version("sources.md")

    cfg_src = None if done_before else user_version("core/active-config.md")
    old_cfg = read_text(cfg_src) if cfg_src else ""

    print("\nStep 2: move your data.")
    # me/: real memory first, then fill in whatever's missing from templates
    for p in data["memory"]:
        plan.move(p, repo / "me" / p.name)
    for p in data["ideas"]:
        plan.move(p, repo / "me" / "ideas" / p.name)
    for rel, dest in PERSONAL_TRACKED.items():
        src = user_version(rel) if rel in TEMPLATE_MARKS else (backup / rel if (backup / rel).exists() else None)
        if src and not (repo / dest).exists():
            plan.say(f"use your edited {rel} as {dest}")
            if plan.apply:
                (repo / dest).parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(str(src), str(repo / dest))
    if not (repo / "me" / "settings.md").exists() or not done_before:
        plan.say("create the rest of me/ from the blank forms in tools/templates/")
        if plan.apply:
            scaffolded(scaffold.cmd_me, argparse.Namespace(name=None))
    if old_cfg:
        vals = parse_settings(settings_section(old_cfg))
        if vals:
            plan.say(f"carry your settings into me/settings.md: {', '.join(f'{k}={v}' for k, v in vals.items())}")
            if plan.apply:
                sp = repo / "me" / "settings.md"
                t = read_text(sp)
                for k, v in vals.items():
                    t, n = re.subn(rf"^(- {re.escape(k)}:[ \t]*)(.*?)([ \t]+#[ \t].*)?$",
                                   lambda m: m.group(1) + v + (m.group(3) or ""), t, count=1, flags=re.M)
                    if not n:
                        t = t.rstrip("\n") + f"\n- {k}: {v}\n"
                write_text(sp, t)
    elif done_before:
        plan.say("keep your current me/settings.md (already migrated once)")
    name_file = backup / "name.txt"
    if name_file.exists() and not done_before:
        name = read_text(name_file).strip()
        plan.say(f"set name: {name} in me/settings.md")
        if plan.apply:
            sp = repo / "me" / "settings.md"
            write_text(sp, re.sub(r"^(- name:)\s*\[client\]", lambda m: f"{m.group(1)} {name}",
                                  read_text(sp), count=1, flags=re.M))
    if (backup / "core" / "session-start.md").exists() and not done_before:
        plan.note("you had edited core/session-start.md (a greeting?): it's in me/_from-old-layout/; "
                  "put a greeting in `greeting:` in me/settings.md")

    if not needs_ws and not projects_done:
        plan.say("no people, sources, or missions to place: no workspace needed yet")
    elif ws:
        created_now = not (wdir / "workspace.md").exists()
        if created_now:
            plan.say(f"create workspace {ws_name} (workspaces/{ws}/)")
            if plan.apply:
                scaffolded(scaffold.cmd_workspace, argparse.Namespace(slug=ws, name=ws_name, kind=kind, key=None))
        for p in data["people"]:
            dest = wdir / "people" / p.name
            if p.name == "index.md" and dest.exists() and plan.apply:
                tmpl_index = read_text(template(repo, "workspace/people/index.md", "workspaces/{workspace}/people/index.md"))
                if read_text(dest).strip() == tmpl_index.replace("{Name}", ws_name).strip():
                    dest.unlink()
            plan.move(p, dest)
        if sources_src:
            ws_sources = wdir / "sources.md"
            untouched = False
            if ws_sources.exists():
                fresh = read_text(template(repo, "workspace/sources.md", "workspaces/{workspace}/sources.md"))
                untouched = read_text(ws_sources).strip() == fresh.replace("{Name}", ws_name).strip()
            if ws_sources.exists() and not created_now and not untouched:
                plan.note(f"kept workspaces/{ws}/sources.md as it is; your old sources.md is in "
                          f"{BACKUP}/sources.md to merge by hand")
            else:
                plan.say(f"use your edited sources.md as workspaces/{ws}/sources.md")
                if plan.apply:
                    t = read_text(sources_src)
                    t = re.sub(r"^# Sources — Persistent", lambda m: f"# Sources — {ws_name}", t, count=1, flags=re.M)
                    write_text(ws_sources, t)
        active = active_missions(old_cfg)
        taken = {c.key for c in tasks.containers(include_archived=True)}
        for p in data["missions"] + data["archived"]:
            archived = p.parent.name == "_archive"
            dest = wdir / "projects" / ("_archive" if archived else "") / p.name
            if not plan.move(p, dest):
                continue
            status = "done" if archived else ("active" if active is None or p.name in active else "paused")
            key = scaffold.pick_key(p.name, None) if plan.apply else tasks.derive_key(p.name)
            while key in taken:
                key = key + "2"
            taken.add(key)
            if plan.apply:
                migrate_project(repo, dest, plan, status, key, today)
            else:
                plan.say(f"then convert {p.name}: project.md (status {status}), decisions.md, "
                         f"workstreams/ from open-threads.md, meetings/ from outreach/")
        for name in projects_done:  # a run that stopped halfway: finish converting what it had moved
            for dest in (wdir / "projects" / name, wdir / "projects" / "_archive" / name):
                if (dest / "mission.md").exists() and not (dest / "project.md").exists() and plan.apply:
                    key = scaffold.pick_key(name, None)
                    migrate_project(repo, dest, plan, "done" if dest.parent.name == "_archive" else "active", key, today)
        if plan.apply:
            rewrite_refs(repo, plan, ws, sorted(set(projects_done) | set(projects_now)))
        else:
            plan.say("then repoint old-layout links (missions/…, people/…, memory/…) inside your notes")
    # Old product files that a git pull would have deleted (none hold user data)
    for rel in ("memory/README.md", "people/README.md", "people/_template.md", "ideas/README.md",
                "missions/README.md", "missions/_template"):
        p = repo / rel
        if p.exists():
            plan.say(f"park old product file {rel} in {BACKUP / 'old-product' / rel}")
            if plan.apply:
                dest = repo / BACKUP / "old-product" / rel
                dest.parent.mkdir(parents=True, exist_ok=True)
                if not dest.exists():
                    shutil.move(str(p), str(dest))
    for d in ("memory", "people", "ideas", "missions/_archive", "missions"):
        p = repo / d
        if p.is_dir() and plan.apply:
            leftovers = [x for x in p.rglob("*") if x.is_file() and x.name not in (".DS_Store",)]
            if not leftovers:
                shutil.rmtree(p)
            else:
                plan.note(f"{d}/ still has files the script didn't recognise: "
                          + ", ".join(str(x.relative_to(repo)) for x in leftovers[:5]))


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Move an old-layout Marty to workspaces/ + me/ (dry run unless --apply)")
    ap.add_argument("--workspace", help="name for the workspace your people and missions go into")
    ap.add_argument("--kind", default="other", help="company | client | own business | personal | other")
    ap.add_argument("--apply", action="store_true")
    ap.add_argument("--no-pull", action="store_true")
    ap.add_argument("--repo", help="the Marty checkout (default: this script's repo, or the current directory)")
    a = ap.parse_args(argv)
    here = Path(__file__).resolve().parent.parent if "__file__" in globals() and Path(__file__).exists() else Path.cwd()
    repo = Path(a.repo).resolve() if a.repo else here
    if not (repo / "CLAUDE.md").exists():
        repo = Path.cwd()
    if not (repo / "CLAUDE.md").exists():
        raise SystemExit("run this from your Marty folder (the one with CLAUDE.md), or pass --repo")
    plan = Plan(repo, a.apply)
    print(f"Marty migration · {repo}" + ("" if a.apply else "  (dry run: nothing changes; add --apply)"))
    data = old_data(repo)
    backup = repo / BACKUP
    partial = (backup / "MIGRATION.partial").exists()
    migrated = (backup / "MIGRATION.md").exists()
    watch = tuple(TEMPLATE_MARKS) if on_new_version(repo) else ("core", "sources.md")
    dirty = is_git(repo) and any((repo / p).exists() and git(repo, "status", "--porcelain", "--", p).strip()
                                 for p in watch)
    if not data["any"] and not partial and not dirty and (migrated or not backup.exists()):
        print("Nothing to migrate: " + ("already migrated (see me/_from-old-layout/MIGRATION.md)." if migrated
                                        else "no memory/, people/, ideas/, or missions/ data."))
        return 0
    ready = pre_pull(repo, plan, pull=not a.no_pull)
    if not ready:
        if not a.apply:
            print("\nAfter the pull, step 2 moves your data:")
            for k in ("memory", "people", "ideas", "missions", "archived"):
                for p in data[k]:
                    print(f"  would move {p.relative_to(repo)}")
        return 0
    post_pull(repo, plan, a.workspace, a.kind)
    report = ["# Migration report", "", f"{dt.datetime.now():%Y-%m-%d %H:%M} · "
              + ("applied" if a.apply else "dry run"), "", "## Done", ""] + [f"- {l}" for l in plan.lines]
    if plan.notes:
        report += ["", "## Check these", ""] + [f"- {n}" for n in plan.notes]
    report += ["", "## Next", "",
               "- Open your agent here (Claude Code, Codex CLI, or Gemini CLI). Session start runs the new brief.",
               "- Run `/marty-thread-review <project>` on each project: it turns the old **Open:** markers "
               "in workstreams/ into tasks and tidies the knowledge map.",
               "- Your old persistent decisions and threads are in me/. Move anything specific to one "
               "workspace into that workspace's decisions.md / open-threads.md (`/marty-thread-review me`).",
               "- Back up me/ in a private repository of its own, so your data is saved with history: "
               "`python3 tools/repo.py setup --me <url of an empty private repository> --apply`, then "
               "`python3 tools/repo.py sync` (README, Your data and backups)."]
    if a.apply:
        out = backup / "MIGRATION.md"
        if out.exists():  # the first report stays; later runs get their own
            out = backup / f"MIGRATION-{dt.datetime.now():%Y%m%d-%H%M%S}.md"
        write_text(out, "\n".join(report) + "\n")
        marker = backup / "MIGRATION.partial"
        if marker.exists():
            marker.unlink()
        print(f"\nReport: {out.relative_to(repo)}")
    if plan.notes:
        print("\nCheck these:")
        for n in plan.notes:
            print(f"  - {n}")
    return 0


def self_test() -> int:
    import contextlib
    import io
    import os
    import tempfile
    here = Path(__file__).resolve().parent.parent
    tmp = Path(tempfile.mkdtemp(prefix="marty-migrate-test-")).resolve()
    passed = failed = 0
    os.environ["MARTY_TODAY"] = "2026-12-14"

    def check(name, got, want):
        nonlocal passed, failed
        ok = got == want
        passed += ok
        failed += not ok
        print(f"{'PASS' if ok else 'FAIL'}  {name}" + ("" if ok else f"\n      got  {got!r}\n      want {want!r}"))

    def run(*argv):
        buf = io.StringIO()
        code = 0
        with contextlib.redirect_stdout(buf), contextlib.redirect_stderr(buf):
            try:
                code = main(list(argv))
            except SystemExit as e:
                code = e.code if isinstance(e.code, int) else 1
                buf.write(str(e.code))
        return code, buf.getvalue()

    def w(p: Path, text, raw=False):
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(text if raw else text.encode("utf-8"))

    def new_repo(name: str) -> Path:
        r = tmp / name
        shutil.copytree(str(here / "tools" / "templates"), str(r / "tools" / "templates"))
        for f in ("tasks.py", "scaffold.py", "migrate.py"):
            w(r / "tools" / f, (here / "tools" / f).read_bytes(), raw=True)
        w(r / "core" / "tasks.md", "# Tasks\n")
        w(r / "CLAUDE.md", "# Marty\n")
        w(r / "memory" / "me.md", "# Me\n\n## 2026-12-01\nShips fast.\n")
        w(r / "memory" / "decisions.md", "# Decisions\n\n## Active\n\n### Go with vendor B (2026-12-02)\n")
        w(r / "people" / "index.md", "# People\n\n- [Sam Ortiz](sam-ortiz.md): manager\n")
        w(r / "people" / "sam-ortiz.md", "# Sam Ortiz\n\nSee missions/website/memory/decisions.md\n")
        w(r / "ideas" / "side.md", "# Idea\n")
        m = r / "missions" / "website"
        w(m / "mission.md", "# Mission: Website Refresh\n\n## Goal\n\nRelaunch the site.\n")
        w(m / "memory" / "open-threads.md", "# Threads\n\n## Active\n\n### 1. Pricing page (2026-12-01)\nDraft done.\n"
          "- **Open:** send deck\n\n## Closed\n\n| Thread | Resolution |\n|---|---|\n| Kickoff | done |\n")
        w(m / "memory" / "decisions.md", "# Website — Decisions\n\n## Active\n")
        w(m / "_archive" / "open-threads.md", "OLDER ARCHIVED THREADS - irreplaceable\n")
        w(m / "outreach" / "1on1.md", "# 1on1\n")
        w(m / "notes.md", b"# Notes\n\nCaf\xe9 meeting, see outreach/1on1.md\n", raw=True)
        w(r / "missions" / "_archive" / "old-thing" / "mission.md", "# Mission: Old Thing\n")
        w(r / "core" / "active-config.md", "# Active Configuration\n\n## Active Missions\n\n- `missions/website/` — Defining\n\n"
          "## Settings\n\n- memory_mode: auto          # auto = background pass\n- greeting: Morning boss, ready?\n"
          "- calendar_at_session_start: off\n\n## Skills Enabled\n\nAll.\n")
        w(r / "core" / "values.md", "# Values\n\n## Ship it\nMy real value.\n")
        w(r / "sources.md", "# Sources — Persistent\n\n- channel-id: D0123, name: Sam DM, priority: high\n")
        return r

    try:
        r = new_repo("a")
        rc, out = run("--repo", str(r), "--workspace", "Acme")
        check("a dry run changes nothing", (rc, (r / "me").exists(), (r / "memory" / "me.md").exists()), (0, False, True))
        rc, out = run("--repo", str(r), "--workspace", "Acme", "--apply")
        p = r / "workspaces" / "acme" / "projects" / "website"
        check("apply rc", rc, 0)
        check("memory, ideas and people moved", ((r / "me" / "me.md").exists(), (r / "me" / "ideas" / "side.md").exists(),
                                                 (r / "workspaces" / "acme" / "people" / "sam-ortiz.md").exists()), (True, True, True))
        check("the mission became a project", "# Project: Website Refresh" in (p / "project.md").read_text(encoding="utf-8"), True)
        check("an older _archive/open-threads.md survives",
              ((p / "_archive" / "open-threads.md").read_text(encoding="utf-8"), (p / "_archive" / "open-threads-2.md").exists()),
              ("OLDER ARCHIVED THREADS - irreplaceable\n", True))
        check("a non-UTF-8 note neither stops it nor changes its bytes",
              (p / "notes.md").read_bytes(), b"# Notes\n\nCaf\xe9 meeting, see meetings/1on1.md\n")
        settings = (r / "me" / "settings.md").read_text(encoding="utf-8")
        check("multi-word settings carry over whole", re.search(r"^- greeting: Morning boss, ready\?", settings, re.M) is not None, True)
        check("settings keep their comments", re.search(r"^- memory_mode: auto +# ", settings, re.M) is not None, True)
        check("the user's sources.md becomes the workspace's", "D0123" in (r / "workspaces" / "acme" / "sources.md").read_text(encoding="utf-8"), True)
        check("links repointed", "workspaces/acme/projects/website/decisions.md" in
              (r / "workspaces" / "acme" / "people" / "sam-ortiz.md").read_text(encoding="utf-8"), True)
        check("a report, and no half-done marker", ((r / BACKUP / "MIGRATION.md").exists(), (r / BACKUP / "MIGRATION.partial").exists()),
              (True, False))

        sp = r / "me" / "settings.md"
        sp.write_text(re.sub(r"^- memory_mode: auto", "- memory_mode: manual", settings, flags=re.M), encoding="utf-8")
        wsrc = r / "workspaces" / "acme" / "sources.md"
        wsrc.write_text(wsrc.read_text(encoding="utf-8") + "- type: folder, path: /tmp/x, name: brand assets, what: a, use-when: b\n",
                        encoding="utf-8")
        rc, out = run("--repo", str(r), "--workspace", "Acme", "--apply")
        check("a second run is a no-op", (rc, "already migrated" in out), (0, True))
        w(r / "missions" / "later" / "mission.md", "# Mission: Later\n")
        w(r / "sources.md", "# Sources — Persistent\n\n- channel-id: D0999, name: stale copy\n")
        rc, out = run("--repo", str(r), "--workspace", "Acme", "--apply")
        check("a later run with new old-layout data migrates it", (rc, (r / "workspaces" / "acme" / "projects" / "later" / "project.md").exists()),
              (0, True))
        check("...without reverting settings changed since", "- memory_mode: manual" in sp.read_text(encoding="utf-8"), True)
        check("...or replacing the workspace's sources.md", ("brand assets" in wsrc.read_text(encoding="utf-8"),
                                                             "D0999" in wsrc.read_text(encoding="utf-8")), (True, False))
        check("...and the first report stays", (len(list((r / BACKUP).glob("MIGRATION*.md"))), (r / BACKUP / "MIGRATION.md").exists()), (2, True))
        check("...and a stale top-level sources.md is parked next to the first, not dropped",
              ((r / "sources.md").exists(), "D0999" in (r / BACKUP / "sources-2.md").read_text(encoding="utf-8"),
               "D0123" in (r / BACKUP / "sources.md").read_text(encoding="utf-8")), (False, True, True))
        rc, out = run("--repo", str(r), "--workspace", "Acme", "--apply")
        check("then it's a no-op again", (rc, "already migrated" in out), (0, True))

        r2 = new_repo("b")
        (r2 / "workspaces" / "acme" / "people").mkdir(parents=True)
        rc, out = run("--repo", str(r2), "--workspace", "Acme", "--apply")
        check("a workspaces/<ws>/ that isn't a workspace stops it before anything moves",
              (rc, "isn't a workspace" in out, (r2 / "memory" / "me.md").exists(), (r2 / "me").exists()), (1, True, True, False))
        rc, out = run("--repo", str(r2), "--apply")
        check("no --workspace: stops before anything moves", (rc, "Give a workspace" in out, (r2 / "me").exists()), (1, True, False))

        v = tmp / "versions"  # templates in core/ (the first workspaces release) or tools/, mirrored or named by kind
        w(v / "core" / "tasks.md", "# Tasks\n")
        w(v / "core" / "templates" / "workspaces" / "{workspace}" / "sources.md", "core copy\n")
        cands = ("workspace/sources.md", "workspaces/{workspace}/sources.md")
        before_move = (on_new_version(v), read_text(template(v, *cands)))
        w(v / "tools" / "templates" / "workspaces" / "{workspace}" / "sources.md", "tools mirrored copy\n")
        mirrored = read_text(template(v, *cands))
        w(v / "tools" / "templates" / "workspace" / "sources.md", "tools copy\n")
        check("the new version is found with templates in core/ (first release) or tools/ (now)",
              (before_move[0], on_new_version(v), on_new_version(tmp)), (True, True, False))
        check("templates come from tools/templates/ in either layout, or core/templates/ before the move",
              (before_move[1], mirrored, read_text(template(v, *cands))),
              ("core copy\n", "tools mirrored copy\n", "tools copy\n"))

        if shutil.which("git"):
            g = tmp / "g"
            g.mkdir()

            def sh(*args, cwd=g):
                return subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@t", "-c", "init.defaultBranch=main",
                                       *args], cwd=str(cwd), capture_output=True, text=True)
            sh("init", "-q")
            w(g / "café.md", "one\n")
            w(g / "core" / "values.md", "# Values\n\n[Value 1 Name]\n")
            sh("add", "-A")
            sh("commit", "-qm", "old version")
            w(g / "café.md", "two\n")
            check("changed files with non-ASCII names come back as-is (status -z)", changed_tracked(g), ["café.md"])
            origin = tmp / "origin.git"
            sh("clone", "-q", "--bare", str(g), str(origin), cwd=tmp)
            user = tmp / "user"
            sh("clone", "-q", str(origin), str(user), cwd=tmp)
            w(user / "CLAUDE.md", "# Marty\n")
            w(user / "memory" / "me.md", "# Me\n")
            sh("add", "CLAUDE.md", cwd=user)
            sh("commit", "-qm", "my local commit", cwd=user)
            w(user / "core" / "values.md", "# Values\n\n1. Mine\n")
            rc, out = run("--repo", str(user), "--workspace", "Acme", "--apply")
            check("local commits stop it before your edits are touched",
                  (rc, "local commit" in out, (user / "core" / "values.md").read_text(encoding="utf-8"), (user / BACKUP).exists()),
                  (1, True, "# Values\n\n1. Mine\n", False))

            # The public history is replaced: a new root commit with the new version, force-pushed.
            plain = tmp / "plain"
            sh("clone", "-q", str(origin), str(plain), cwd=tmp)  # no commits of its own
            w(plain / "core" / "values.md", "# Values\n\n1. Mine\n")
            w(plain / "memory" / "me.md", "# Me\n")
            fresh = tmp / "fresh"
            sh("clone", "-q", str(origin), str(fresh), cwd=tmp)
            sh("checkout", "-q", "--orphan", "new", cwd=fresh)
            sh("rm", "-rq", "--cached", ".", cwd=fresh)
            (fresh / "café.md").unlink()
            (fresh / "core" / "values.md").unlink()
            w(fresh / "core" / "tasks.md", "# Tasks\n")
            w(fresh / "tools" / "templates" / "README.md", "# Templates\n")
            w(fresh / "tools" / "tasks.py", "# the task engine\n")
            sh("add", "-A", cwd=fresh)
            sh("commit", "-qm", "new history", cwd=fresh)
            sh("push", "-q", "--force", "origin", "new:main", cwd=fresh)
            for c in (plain, user):
                sh("fetch", "-q", "origin", cwd=c)
            after = tmp / "after"
            sh("clone", "-q", str(origin), str(after), cwd=tmp)
            check("a replaced upstream is detected", (upstream_replaced(plain), upstream_replaced(after)), (True, False))
            check("...and a checkout with no commits of its own is on the old history",
                  (on_old_upstream(plain), on_old_upstream(user)), (True, False))
            rc, out = run("--repo", str(user), "--workspace", "Acme", "--apply")
            check("replaced history + local commits: stops, nothing changed",
                  (rc, "commits of its own" in out, (user / "core" / "values.md").read_text(encoding="utf-8"),
                   (user / BACKUP).exists()), (1, True, "# Values\n\n1. Mine\n", False))
            buf = io.StringIO()
            with contextlib.redirect_stdout(buf):
                ok = pre_pull(plain, Plan(plain, True), True)
            check("replaced history, no local commits: backs up your edits, then moves onto the new history",
                  (ok, (plain / BACKUP / "core" / "values.md").read_text(encoding="utf-8"),
                   (plain / "core" / "tasks.md").exists(), (plain / "café.md").exists(),
                   (plain / "memory" / "me.md").exists(), "replaced on 2026-12-12" in buf.getvalue()),
                  (True, "# Values\n\n1. Mine\n", True, False, True, True))
        else:
            check("git checks (skipped: no git)", True, True)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
        os.environ.pop("MARTY_TODAY", None)
    print(f"\n{passed} passed, {failed} failed")
    return 1 if failed else 0


if __name__ == "__main__":
    if "--self-test" in sys.argv:
        sys.exit(self_test())
    sys.exit(main())
