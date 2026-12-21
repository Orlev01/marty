#!/usr/bin/env python3
"""Marty task tool: deterministic add / update / query over tasks.md files.

Tasks live in markdown, one line each, and only the title is required:

    - [ ] WEB-12 Send pricing deck to Dana due:2026-12-15 pri:P1 for:Dana added:2026-12-11

Omitted fields take the defaults in core/tasks.md (owner me, priority from
me/settings.md, status todo, no due date). Indented lines under a task are its
notes and move with it. Files:

    workspaces/<ws>/tasks.md                  tasks with no project
    workspaces/<ws>/projects/<p>/tasks.md     project tasks

A team workspace (one with a team.md, shared by several people's Martys through git) has one file
per person instead, tasks/<handle>.md, in the workspace and in each project. New tasks go in your
own file, and any member may change any task where it stands (git records who changed what); lint
--fix and archive touch only your own files. Each person is known by the slug of their name in
team.md (dana-reyes), and a task with no owner belongs to the person whose file it's in. IDs are
plain (DAT-16); if two people take the same number before syncing, team.py sync renumbers the one
that wasn't shared yet.

Commands (run `python3 tools/tasks.py <command> -h` for options):

    brief                  session-start digest: overdue, due soon, waiting, stale, signals.
                           First it gives an ID to every task line that has none (a hand
                           edit, or a task the memory pass added): the only write brief does.
    list                   filtered task list (--to or --workspace, --owner, --status, --due-within ...)
    add TITLE...           add one task (--to, --due fri, --owner, --pri, --for, --ws, --ms ...)
    add-batch              add many tasks from JSON (--file workspaces/.batch.json, --json, or stdin)
    done ID...             complete tasks (moved to ## Done)
    drop ID                close a task without doing it (--reason)
    reopen ID              move a closed task back to ## Open
    set ID key=value...    change fields (value none clears; a due date moved LATER counts as "moved")
    note ID TEXT           add a dated note under a task
    move ID --to TARGET    move an open task to another list (new ID; the old one is retired)
    show ID                print one task and where it lives (an old, moved ID still finds it)
    person NAME            open tasks they own and tasks you owe them (--workspace WS)
    week                   done / added / re-dated / changed in a window (--since, default 7 days)
    milestones             milestones from project.md with task counts and late flags
    projects               workspaces and projects: goal, status, health, counts, next milestone
    key NAME               suggest a free task-ID key for a new project or workspace
    date EXPR              resolve a date expression (fri, +3d, eow, next-mon, 12-20)
    lint                   report malformed lines (--fix assigns IDs, normalizes, re-files)
    archive                move done tasks older than --days (default 30) to _archive/

TARGET is ws/project, a project slug, a workspace slug, or ws/ for the
workspace's own list. With a single workspace, TARGET may be omitted.

IDs never repeat. A new ID is one past the highest number its key has ever had
in any list or archive (archived projects and workspaces included), and `move`
leaves `- moved OLD → NEW (date)` under the old list's ## Done, so the old number
stays retired. Writes are atomic, locked per folder (.tasks.lock), and touch only
the lines they change, plus giving an ID to any task line in that file that has
none. Python 3.8+, no dependencies. Self-test: python3 tools/tasks.py --self-test
"""
from __future__ import annotations

import argparse
import contextlib
import datetime as dt
import json
import os
import re
import stat
import sys
import tempfile
from collections import Counter
from pathlib import Path

try:
    import fcntl
except ImportError:  # no POSIX locks (Windows): writes stay atomic, just unlocked
    fcntl = None

REPO = Path(__file__).resolve().parent.parent

DEFAULT_SETTINGS = {
    "task_default_priority": "P2",
    "due_soon_days": "7",
    "stale_days": "14",
    "waiting_nudge_days": "5",
}

FIELD_ORDER = ["owner", "status", "pri", "due", "for", "ws", "ms", "link", "src",
               "added", "touched", "moved", "done"]
FIELD_RE = re.compile(r"^(?P<k>" + "|".join(FIELD_ORDER) + r"):(?P<v>\S+)$")
LOOSE_FIELD_RE = re.compile(r"^(?P<k>" + "|".join(FIELD_ORDER) + r"):(?P<v>\S*)$")
STATUSES = ("todo", "doing", "waiting", "blocked", "dropped")
DATE_FIELDS = {"due", "added", "touched", "done"}
TASK_RE = re.compile(r"^(?P<indent>[ \t]*)[-*] \[(?P<box>[ xX])\] (?P<body>.*\S)\s*$")
# hand-typed lines that look like tasks but don't parse: "- [] x", "- [ ]x", "-[ ] x", "1. [ ] x", "+ [x] x"
NEAR_TASK_RE = re.compile(r"^(?P<indent>[ \t]*)(?:[-*+]|\d+[.)])[ \t]*\[(?P<box>[ xXvV*/-]{0,2})\](?!\()[ \t]*(?P<body>.*?)\s*$")
ID_PAT = r"[A-Z][A-Z0-9]{0,9}-[A-Z]?\d+"  # KEY-12 (KEY-J12: a team workspace's ID from before v4)
ID_RE = re.compile(r"^(?P<id>" + ID_PAT + r")(?:\s+|$)")
LETTERED_ID_RE = re.compile(r"[A-Z][A-Z0-9]{0,9}-[A-Z]\d+")
KEY_RE = re.compile(r"[A-Z][A-Z0-9]{0,9}")
META_RE = re.compile(r"^[-*]\s+([a-z_]+):\s*(.*?)\s*(?:\s#.*)?$")
TOMBSTONE_RE = re.compile(r"^[ \t]*[-*][ \t]+moved[ \t]+(?P<old>" + ID_PAT + r")[ \t]+(?:→|->)[ \t]+"
                          r"(?P<new>" + ID_PAT + r")(?:[ \t]+\((?P<date>\d{4}-\d{2}-\d{2})\))?")
MOVED_FROM_RE = re.compile(r"\bmoved from (?P<old>" + ID_PAT + r")\b")
TEAM_MEMBER_RE = re.compile(r"^[-*]\s+(?:(?P<handle>[a-z][a-z0-9-]{0,30}):\s+)?(?P<name>[^():\n]*?[^\s():])\s*"
                            r"(?:\((?P<letter>[A-Z])\))?\s*$")  # `- Dana Reyes`; older files: `- dana: Dana Reyes (D)`
HANDLE_RE = re.compile(r"[a-z][a-z0-9-]{0,30}")
CONFLICT_RE = re.compile(r"^(<<<<<<<|>>>>>>>)( |$)")  # a git merge left both versions in the file
WEEKDAYS = ["mon", "tue", "wed", "thu", "fri", "sat", "sun"]
DAY_NAMES = {n: i for i, names in enumerate([
    ("mon", "monday"), ("tue", "tues", "tuesday"), ("wed", "weds", "wednesday"),
    ("thu", "thur", "thurs", "thursday"), ("fri", "friday"), ("sat", "saturday"), ("sun", "sunday"),
]) for n in names}
DUE_GRACE_DAYS = 7  # a bare MM-DD due date may land at most this far in the past
CHANGED_MSG = ("a tasks.md kept changing on disk while this ran (another session or an editor?): "
               "run the command again")


class UserError(Exception):
    pass


class Changed(Exception):
    """The file changed on disk between our read and our write (a writer that doesn't lock)."""


WARNED = set()
ASSIGNED = []  # (id, title, label): IDs given this run to task lines that had none


def warn(msg: str):
    if msg not in WARNED:
        WARNED.add(msg)
        print(f"tasks.py: warning: {msg}", file=sys.stderr)


def relpath(p) -> str:
    try:
        return str(Path(p).relative_to(REPO))
    except ValueError:
        return str(p)


# ── settings and dates ──────────────────────────────────────────────────────

_SETTINGS_CACHE = {}


def settings() -> dict:
    path = REPO / "me" / "settings.md"
    try:
        st = path.stat()
        sig = (str(path), st.st_mtime_ns, st.st_size)
    except OSError:
        return dict(DEFAULT_SETTINGS)
    hit = _SETTINGS_CACHE.get("v")
    if hit and hit[0] == sig:
        return dict(hit[1])
    out = dict(DEFAULT_SETTINGS)
    try:
        text = path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return out
    for line in text.splitlines():
        m = META_RE.match(line.strip())
        if m and m.group(2):
            out[m.group(1)] = m.group(2)
    _SETTINGS_CACHE["v"] = (sig, out)
    return dict(out)


def int_setting(name: str) -> int:
    try:
        return int(settings().get(name, DEFAULT_SETTINGS[name]))
    except (TypeError, ValueError):
        return int(DEFAULT_SETTINGS[name])


def default_pri() -> str:
    p = settings().get("task_default_priority", "P2").upper()
    return p if re.fullmatch(r"P[0-3]", p) else "P2"


def person_key(s) -> str:
    """'Dana Reyes', 'dana-reyes', 'Dana_Reyes' -> 'dana-reyes'."""
    return re.sub(r"[\s_]+", "-", str(s or "").strip().lower()).strip("-")


def me_aliases() -> set:
    """Owner values that mean [client]: 'me', and their full name from me/settings.md. A bare first
    name doesn't count: it could be a colleague."""
    out = {"me"}
    k = person_key(settings().get("name", ""))
    if "-" in k and "[" not in k:
        out.add(k)
    return out


class Team:
    """A team workspace's people, from workspaces/<ws>/team.md: one line per person, `- Dana Reyes`,
    under `## Members`, and under `## Former members` for people who've left. Each person is known by
    the slug of their name (dana-reyes), which names their task files and fills owner: fields. (An
    older team.md wrote `- dana: Dana Reyes (D)`: a handle and an ID letter. The handle still counts;
    the letter no longer does anything.) `## Settings` holds the team's own: `- workspace: acme` (the
    folder name a teammate joins as) and `- transcripts: local | shared`. A line that doesn't read is a problem, and nobody writes
    until it's fixed: a member silently missing would make their tasks look like nobody's."""

    def __init__(self, path: Path, text: str):
        self.path, self.members, self.former, self.problems, self.settings = path, {}, {}, [], {}
        section = None
        for n, line in enumerate(text.lstrip("\ufeff").splitlines(), 1):
            st = line.strip()
            if st.startswith("## "):
                head = st[3:].strip().lower()
                section = ("former" if head.startswith("former") else "members" if head.startswith("member")
                           else "settings" if head.startswith("setting") else "other")
                continue
            if section == "other":
                continue
            if section == "settings":  # `- workspace: acme`, `- transcripts: shared`
                m = re.match(r"[-*]\s+([a-z][a-z-]*):\s*(\S[^#]*?)\s*(?:#.*)?$", st)
                if m:
                    self.settings[m.group(1)] = m.group(2).strip()
                continue
            if not re.match(r"[-*]\s+\S", st):
                continue
            m = TEAM_MEMBER_RE.match(st)
            name = " ".join(m.group("name").split()) if m else ""
            h = (m.group("handle") or person_key(name)) if m else ""
            if not m or not HANDLE_RE.fullmatch(h):
                self.problems.append(f"line {n} doesn't read as a person: write `- Full Name` (letters, spaces "
                                     "and hyphens)")
                continue
            people = {**self.members, **self.former}
            if h == "me":
                self.problems.append(f"line {n}: 'me' can't be a name here")
            elif h in people:
                self.problems.append(f"{h} is listed twice")
            else:
                (self.former if section == "former" else self.members)[h] = (name, m.group("letter") or "")
        for h in self.members:
            for o, (name, _) in self.members.items():
                if o != h and person_key(name).split("-")[0] == h:
                    self.problems.append(f"handle {h} is also {name}'s first name: rename one, or "
                                         f"'{h}' will always mean {self.members[h][0]}")

    def _people(self) -> dict:
        return {**self.members, **self.former}

    def canon(self, raw) -> str | None:
        """A person's handle from their handle, their full name, or a first name only one of them has."""
        k = person_key(raw)
        people = self._people()
        if not k:
            return None
        if k in people:
            return k
        hits = [h for h, (name, _) in people.items() if person_key(name) == k]
        if not hits and "-" not in k:
            hits = [h for h, (name, _) in people.items() if person_key(name).split("-")[0] == k]
        return hits[0] if len(hits) == 1 else None

    @property
    def me(self) -> str | None:
        """Who this Marty works for: `- handle:` in me/settings.md, else the settings name."""
        s = settings()
        h = person_key(s.get("handle", ""))
        if h in self.members:
            return h
        name = s.get("name", "")
        h = None if "[" in name else self.canon(name)
        return h if h in self.members else None

    def name(self, handle) -> str:
        return self._people().get(handle, (handle or "?", ""))[0]

    def letter(self, handle) -> str:
        return self._people().get(handle, ("", ""))[1]


_TEAM_CACHE = {}


def team_of(wsdir: Path) -> Team | None:
    """The workspace's Team when it has a team.md, else None (a workspace one person keeps)."""
    path = wsdir / "team.md"
    sig = file_sig(path)
    if sig is None:
        return None
    hit = _TEAM_CACHE.get(str(path))
    if hit and hit[0] == sig:
        return hit[1]
    try:
        text = path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return None
    team = Team(path, text)
    _TEAM_CACHE[str(path)] = (sig, team)
    return team


def today() -> dt.date:
    v = os.environ.get("MARTY_TODAY")
    return (iso(v) if v else None) or dt.date.today()


def iso(s) -> dt.date | None:
    """Strict YYYY-MM-DD only (Python 3.11+ fromisoformat also takes 20261215 and 2026-W53-1; 3.8 doesn't)."""
    if not isinstance(s, str) or not re.fullmatch(r"\d{4}-\d{2}-\d{2}", s):
        return None
    try:
        return dt.date.fromisoformat(s)
    except ValueError:
        return None


def parse_date(expr, base: dt.date | None = None, prefer: str = "nearest") -> dt.date | None:
    """ISO dates plus: today, tomorrow, yesterday, mon..sun / monday..sunday (the next one after
    today), next-mon..next-sun (that day next week), +3d, +2w, eow (Friday), next-week (Monday),
    eom, and MM-DD. MM-DD picks the nearest year; with prefer="future" (due dates) the next one,
    at most DUE_GRACE_DAYS back. Anything else (next-month, monkey) is None."""
    try:
        return _parse_date(expr, base, prefer)
    except (OverflowError, ValueError):
        return None


def _parse_date(expr, base, prefer):
    base = base or today()
    if not isinstance(expr, str):
        return None
    s = expr.strip().lower().replace(" ", "-")
    if not s:
        return None
    d = iso(s)
    if d:
        return d
    if s == "today":
        return base
    if s in ("tomorrow", "tmr", "tom"):
        return base + dt.timedelta(days=1)
    if s in ("yesterday", "yday"):
        return base - dt.timedelta(days=1)
    m = re.fullmatch(r"\+?(\d+)([dw])", s)
    if m:
        n = int(m.group(1)) * (7 if m.group(2) == "w" else 1)
        return base + dt.timedelta(days=n)
    if s in ("eow", "end-of-week"):
        ahead = (4 - base.weekday()) % 7
        return base + dt.timedelta(days=ahead)
    if s in ("next-week", "nextweek", "nw"):
        return base + dt.timedelta(days=7 - base.weekday())
    if s in ("eom", "end-of-month"):
        nxt = (base.replace(day=28) + dt.timedelta(days=4)).replace(day=1)
        return nxt - dt.timedelta(days=1)
    m = re.fullmatch(r"(next-)?([a-z]+)", s)
    if m and m.group(2) in DAY_NAMES:
        wd = DAY_NAMES[m.group(2)]
        if m.group(1):
            monday_next = base + dt.timedelta(days=7 - base.weekday())
            return monday_next + dt.timedelta(days=wd)
        ahead = (wd - base.weekday()) % 7 or 7
        return base + dt.timedelta(days=ahead)
    m = re.fullmatch(r"(\d{1,2})-(\d{1,2})", s)
    if m:
        years = range(base.year - 1, base.year + (5 if prefer == "future" else 2))
        cands = []
        for y in years:
            try:
                cands.append(dt.date(y, int(m.group(1)), int(m.group(2))))
            except ValueError:
                pass
        if prefer == "future":
            fut = [c for c in cands if c >= base - dt.timedelta(days=DUE_GRACE_DAYS)]
            return min(fut) if fut else None
        return min(cands, key=lambda c: abs((c - base).days)) if cands else None
    return None


def short(d: dt.date | None) -> str:
    return d.strftime("%a %m-%d") if d else ""


# ── containers (workspaces and projects) ────────────────────────────────────

def read_meta(path: Path) -> tuple[dict, str | None]:
    meta, name = {}, None
    try:
        text = path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return meta, name
    for line in text.splitlines():
        if line.startswith("# ") and name is None:
            title = line[2:].strip()
            name = title.split(":", 1)[1].strip() if ":" in title else title
            continue
        if line.startswith("## "):
            break
        m = META_RE.match(line.strip())
        if m:
            meta[m.group(1)] = m.group(2)
    return meta, name


def project_goal(c) -> str | None:
    """The first line of project.md's ## Goal, or None while it's still the template placeholder."""
    try:
        text = (c.dir / "project.md").read_text(encoding="utf-8", errors="replace")
    except OSError:
        return None
    m = re.search(r"^## Goal[ \t]*$(.*?)(?=^## |\Z)", text, re.M | re.S)
    if not m:
        return None
    for line in m.group(1).splitlines():
        line = line.strip()
        if not line:
            continue
        if line.startswith("{") and line.endswith("}"):
            return None
        return line
    return None


def derive_key(name: str) -> str:
    """A key for a list with no `key:` line. Unchanged for every name that already gave a usable
    key; a name that would give an unusable one (2027-roadmap -> 2R) drops its leading digits."""
    words = [w for w in re.split(r"[^A-Za-z0-9]+", name) if w]
    if words:
        first = re.sub(r"^[0-9]+", "", words[0]).upper() or "T" + words[0]
        old = first[:4] if len(words) == 1 else "".join(w[0] for w in words[:4]).upper()
        if KEY_RE.fullmatch(old):
            return old
    words = [re.sub(r"^[0-9]+", "", w) for w in words]
    words = [w for w in words if w] or ["T"]
    return (words[0][:4] if len(words) == 1 else "".join(w[0] for w in words[:4])).upper()


class Container:
    def __init__(self, kind: str, ws: str, slug: str, path: Path, archived: bool = False,
                 wsdir: Path | None = None):
        self.kind, self.ws, self.slug, self.dir, self.archived = kind, ws, slug, path, archived
        meta_file = path / ("project.md" if kind == "project" else "workspace.md")
        self.meta, name = read_meta(meta_file)
        self.name = name or slug
        key = (self.meta.get("key") or "").upper()
        self.key = key if KEY_RE.fullmatch(key) else derive_key(slug)
        self.team = team_of(wsdir or (path if kind == "workspace" else path.parent.parent))

    @property
    def tasks_path(self) -> Path:
        """The list's one file. In a team workspace each person has their own (person_path), and a
        tasks.md there is an old shared list."""
        return self.dir / "tasks.md"

    def person_path(self, person: str | None) -> Path:
        return self.dir / "tasks" / f"{person}.md" if person else self.tasks_path

    def list_people(self) -> list:
        """Whose files make up this list: [None] (the one tasks.md) outside a team. In a team, None for
        an old shared tasks.md if one is left, then every tasks/<handle>.md, then your own even
        before it exists."""
        if not self.team:
            return [None]
        out = [None] if self.tasks_path.exists() else []
        try:
            names = sorted(p.stem for p in (self.dir / "tasks").iterdir()
                           if p.suffix == ".md" and HANDLE_RE.fullmatch(p.stem) and p.is_file())
        except OSError:
            names = []
        me = self.team.me
        return out + names + ([me] if me and me not in names else [])

    def write_person(self) -> str | None:
        """Whose file a new task goes in: None outside a team, else this Marty's own person."""
        if not self.team:
            return None
        if self.team.problems:
            raise UserError(f"{relpath(self.team.path)} needs fixing before anyone writes here: "
                            + "; ".join(self.team.problems))
        me = self.team.me
        if not me:
            raise UserError(f"{self.ws} is a team workspace, and {relpath(self.team.path)} doesn't list you "
                            "(it's matched against the name in me/settings.md): add yourself there, or "
                            "add `- handle: <your handle>` to me/settings.md")
        return me

    def is_me(self, raw) -> bool:
        """Does an owner or for: value name the person this Marty works for?"""
        if self.team:
            me = self.team.me
            return bool(me) and self.team.canon(raw) == me
        return person_key(raw) in me_aliases()

    @property
    def label(self) -> str:
        return f"{self.ws}/{self.slug}" if self.kind == "project" else f"{self.ws}/"

    @property
    def status(self) -> str:
        if self.archived:
            return "archived"
        return (self.meta.get("status") or "active").lower()

    @property
    def active(self) -> bool:
        return self.status not in ("paused", "done", "archived", "closed")


def workspaces_root() -> Path:
    return REPO / "workspaces"


def _dirs(p: Path) -> list:
    try:
        return sorted(x for x in p.iterdir() if x.is_dir() and not x.name.startswith("."))
    except OSError:
        return []


def _workspace_tree(wsdir: Path, archived: bool, include_archived: bool):
    yield Container("workspace", wsdir.name, wsdir.name, wsdir, archived=archived, wsdir=wsdir)
    for p in _dirs(wsdir / "projects"):
        if p.name == "_archive":
            if include_archived:
                for a in _dirs(p):
                    if not a.name.startswith("_"):
                        yield Container("project", wsdir.name, a.name, a, archived=True, wsdir=wsdir)
            continue
        if p.name.startswith("_"):
            continue
        if (p / "project.md").exists() or (p / "tasks.md").exists() or (p / "tasks").is_dir():
            yield Container("project", wsdir.name, p.name, p, archived=archived, wsdir=wsdir)


def containers(include_archived: bool = False):
    """Live workspaces and their projects. include_archived adds projects/_archive/<p>/ and whole
    archived workspaces under workspaces/_archive/<ws>/ (their keys and IDs stay taken)."""
    root = workspaces_root()
    if not root.is_dir():
        return
    for wsdir in _dirs(root):
        if wsdir.name.startswith("_"):
            if wsdir.name == "_archive" and include_archived:
                for a in _dirs(wsdir):
                    if not a.name.startswith("_"):
                        yield from _workspace_tree(a, True, True)
            continue
        yield from _workspace_tree(wsdir, False, include_archived)


def resolve_target(target: str | None) -> Container:
    all_c = list(containers())
    wss = [c for c in all_c if c.kind == "workspace"]
    if not wss:
        raise UserError("no workspaces yet: create one with /marty-new-workspace (or /marty-onboard)")
    t = (target or "").strip()
    if not t:
        if len(wss) == 1:
            return wss[0]
        raise UserError("several workspaces: say which with --to ws/ or --to ws/project")
    if "/" in t:
        ws, _, proj = t.partition("/")
        if not proj:
            hit = [c for c in wss if c.slug == ws]
        else:
            hit = [c for c in all_c if c.kind == "project" and c.ws == ws and c.slug == proj]
        if not hit:
            raise UserError(f"no such target: {t}")
        return hit[0]
    projs = [c for c in all_c if c.kind == "project" and c.slug == t]
    if len(projs) == 1:
        return projs[0]
    if len(projs) > 1:
        raise UserError(f"project '{t}' exists in several workspaces: use ws/{t}")
    hit = [c for c in wss if c.slug == t]
    if hit:
        return hit[0]
    raise UserError(f"no project or workspace named '{t}' (see: python3 tools/tasks.py projects)")


# ── task files ──────────────────────────────────────────────────────────────

class Task:
    def __init__(self, tf: "TaskFile", start: int, end: int, indent: str, checked: bool,
                 tid: str | None, title: str, fields: dict, section: str):
        self.tf, self.start, self.end = tf, start, end
        self.indent, self.checked, self.id, self.title = indent, checked, tid, title
        self.fields, self.section = fields, section

    # derived values, defaults applied
    @property
    def display_id(self) -> str:
        return self.id or "(no id)"

    @property
    def owner(self) -> str:
        o = self.fields.get("owner")
        if not o or (o.lower() == "me" and self.tf.container.team):
            return self.tf.default_owner
        return o

    @property
    def mine(self) -> bool:
        return self.tf.container.is_me(self.owner)

    @property
    def status(self) -> str:
        if self.checked:
            return "dropped" if self.fields.get("status") == "dropped" else "done"
        return self.fields.get("status") or "todo"

    @property
    def is_open(self) -> bool:
        return not self.checked and self.status != "dropped"

    @property
    def pri(self) -> str:
        return (self.fields.get("pri") or default_pri()).upper()

    @property
    def due(self) -> dt.date | None:
        return iso(self.fields.get("due", ""))

    @property
    def last_activity(self) -> dt.date | None:
        return iso(self.fields.get("touched", "")) or iso(self.fields.get("added", ""))

    @property
    def moved(self) -> int:
        try:
            return int(self.fields.get("moved", "0"))
        except ValueError:
            return 0

    @property
    def notes(self) -> list:
        return self.tf.lines[self.start + 1:self.end]

    @property
    def where(self) -> str:
        return self.tf.container.label

    def render(self) -> str:
        parts = [f"{self.indent}- [{'x' if self.checked else ' '}]"]
        if self.id:
            parts.append(self.id)
        parts.append(self.title)
        for k in FIELD_ORDER:
            v = self.fields.get(k)
            if v:
                parts.append(f"{k}:{v}")
        return " ".join(parts)

    def summary(self, with_where: bool = False) -> str:
        bits = []
        if self.pri != default_pri():
            bits.append(self.pri)
        if self.due:
            bits.append(f"due {short(self.due)}")
        if not self.mine:
            bits.append(f"owner {self.owner}")
        if self.fields.get("for"):
            bits.append(f"for {self.fields['for']}")
        if self.status not in ("todo", "done"):
            bits.append(self.status)
        if self.moved >= 2:
            bits.append(f"re-dated {self.moved}x")
        s = f"{self.display_id} {self.title}"
        if bits:
            s += f" ({', '.join(bits)})"
        if with_where:
            s += f"  · {self.where}"
        return s


def valid_field(k: str, v: str) -> bool:
    if k in DATE_FIELDS:
        return iso(v) is not None
    if k == "status":
        return v in STATUSES
    if k == "pri":
        return re.fullmatch(r"[Pp][0-3]", v) is not None
    if k == "moved":
        return v.isdigit()
    return bool(v)


def split_body(body: str):
    tid = None
    m = ID_RE.match(body)
    if m:
        tid, body = m.group("id"), body[m.end():]
    toks = body.split()
    fields = {}
    i = len(toks)
    while i > 0:
        fm = FIELD_RE.match(toks[i - 1])
        if not fm or fm.group("k") in fields or not valid_field(fm.group("k"), fm.group("v")):
            break
        v = fm.group("v")
        fields[fm.group("k")] = v.upper() if fm.group("k") == "pri" else v
        i -= 1
    ordered = {k: fields[k] for k in reversed(list(fields))}
    return tid, " ".join(toks[:i]), ordered


def split_text(text: str):
    """(lines, newline, bom): how a tasks.md is read. A leading BOM is set aside and CRLF remembered,
    so a write gives both back."""
    bom = text.startswith("﻿")
    if bom:
        text = text[1:]
    crlf = text.count("\r\n") * 2 > text.count("\n")
    lines = text.split("\n")
    if lines and lines[-1] == "":
        lines.pop()
    if crlf:
        lines = [l[:-1] if l.endswith("\r") else l for l in lines]
    return lines, ("\r\n" if crlf else "\n"), bom


def scan_lines(lines: list):
    """Yield (start, end, indent, checked, id, title, fields, section) for every task in lines."""
    section = ""
    i, n = 0, len(lines)
    while i < n:
        line = lines[i]
        if line.startswith("## "):
            section = line[3:].strip().lower()
            i += 1
            continue
        m = TASK_RE.match(line)
        if not m:
            i += 1
            continue
        indent = m.group("indent")
        j = i + 1
        while j < n and lines[j].strip() and \
                len(lines[j]) - len(lines[j].lstrip()) > len(indent) and \
                not lines[j].startswith("#"):
            j += 1
        tid, title, fields = split_body(m.group("body"))
        yield i, j, indent, m.group("box") != " ", tid, title, fields, section
        i = j


def parse_text(text: str) -> list:
    """Every task in a tasks.md text, as dicts with its exact line, notes, and section (the memory
    gate compares these before and after a write)."""
    lines = split_text(text)[0]
    return [{"line": lines[s], "notes": tuple(lines[s + 1:e]), "section": sec, "checked": chk,
             "id": tid, "title": title, "fields": fields}
            for s, e, _ind, chk, tid, title, fields, sec in scan_lines(lines)]


def file_sig(path: Path):
    try:
        st = os.stat(str(path))
        return st.st_mtime_ns, st.st_size, st.st_ino
    except OSError:
        return None


def _umask() -> int:
    m = os.umask(0)
    os.umask(m)
    return m


def atomic_write(path: Path, data: bytes):
    """Temp file + fsync + os.replace, keeping the file's mode, and writing through a symlink
    rather than replacing it."""
    target = Path(os.path.realpath(str(path)))
    target.parent.mkdir(parents=True, exist_ok=True)
    try:
        mode = stat.S_IMODE(os.stat(str(target)).st_mode)
    except OSError:
        mode = 0o666 & ~_umask()
    fd, tmp = tempfile.mkstemp(dir=str(target.parent), prefix=".tasks-", suffix=".tmp")
    try:
        with os.fdopen(fd, "wb") as fh:
            fh.write(data)
            fh.flush()
            os.fsync(fh.fileno())
        os.chmod(tmp, mode)
        os.replace(tmp, str(target))
    except BaseException:
        with contextlib.suppress(OSError):
            os.unlink(tmp)
        raise


_HELD = {}


@contextlib.contextmanager
def locked(c: Container):
    """Exclusive lock on the container's folder (.tasks.lock) for load -> modify -> save.
    Re-entrant within a process; a no-op without fcntl."""
    key = str(c.dir)
    if fcntl is None or key in _HELD:
        yield
        return
    try:
        fd = os.open(str(c.dir / ".tasks.lock"), os.O_RDWR | os.O_CREAT, 0o644)
    except OSError as e:
        raise UserError(f"can't write in {relpath(c.dir)}: {e.strerror or e}")
    try:
        fcntl.flock(fd, fcntl.LOCK_EX)
        _HELD[key] = fd
        yield
    finally:
        _HELD.pop(key, None)
        try:
            fcntl.flock(fd, fcntl.LOCK_UN)
        finally:
            os.close(fd)


def retry(fn):
    """Run a load -> modify -> save step again when an unlocked writer changed the file meanwhile."""
    for _ in range(3):
        try:
            return fn()
        except Changed:
            continue
    raise UserError(CHANGED_MSG)


class TaskFile:
    def __init__(self, container: Container, person: str | None = None):
        self.container, self.person = container, person
        self.path = container.person_path(person)
        self.newline, self.bom, self._hw = "\n", False, None
        self.sig = file_sig(self.path)
        try:
            raw = self.path.read_bytes()
        except FileNotFoundError:
            raw = None
        except OSError as e:
            warn(f"can't read {relpath(self.path)}: {e.strerror or e}")
            raw = None
        if raw is None:
            self.lines = []
        else:
            try:
                text = raw.decode("utf-8")
            except UnicodeDecodeError as e:
                # Keep the bytes exactly (a write puts them back); show them as � meanwhile.
                text = raw.decode("utf-8", errors="surrogateescape")
                line_no = raw[:e.start].count(b"\n") + 1
                warn(f"{relpath(self.path)} line {line_no} has bytes that aren't UTF-8 (shown as �); "
                     "re-save the file as UTF-8")
            self.lines, self.newline, self.bom = split_text(text)
        if self.conflicted:
            warn(f"{relpath(self.path)} has an unsettled conflict (<<<<<<< and >>>>>>> lines), so some tasks may "
                 "show twice: keep what's right, delete the marker lines, then run python3 tools/repo.py sync "
                 "(python3 tools/team.py sync in a team workspace)")
        self.parse()

    @property
    def conflicted(self) -> bool:
        return any(CONFLICT_RE.match(l) for l in self.lines)

    def parse(self):
        team = self.container.team
        self.tasks = []
        for s, e, ind, chk, tid, title, fields, sec in scan_lines(self.lines):
            if tid and not team and LETTERED_ID_RE.fullmatch(tid):  # outside a team, "US-A1 visa" is a title
                tid, title = None, f"{tid} {title}".strip()
            self.tasks.append(Task(self, s, e, ind, chk, tid, title, fields, sec))

    @property
    def writable(self) -> bool:
        """This Marty may re-file, number, and tidy lines here: a list outside a team, or its own
        person's file. In a teammate's file it changes tasks only where they stand, one line at a time."""
        c = self.container
        return not c.team or (self.person is not None and self.person == c.team.me and not c.team.problems)

    @property
    def orphaned(self) -> bool:
        """A file of someone under team.md's `## Former members`: the team keeps it, so any member may
        change its tasks (reassign them, tick them off, move them into their own list)."""
        c = self.container
        return bool(c.team and self.person and self.person in c.team.former and not c.team.problems
                    and c.team.me)

    @property
    def old_shared(self) -> bool:
        """A tasks.md left in a team workspace from before it was shared."""
        return bool(self.container.team and self.person is None)

    @property
    def default_owner(self) -> str:
        """Who a task with no owner belongs to: you outside a team; in a team, the person whose file
        it's in (an old shared list's tasks count as its project's lead's)."""
        c = self.container
        if not c.team:
            return "me"
        if self.person:
            return self.person
        return c.team.canon(c.meta.get("lead") or "") or "unassigned"

    def whose(self) -> str:
        c = self.container
        if not c.team:
            return relpath(self.path)
        return f"{c.team.name(self.person)}'s list" if self.person else f"the old shared list {relpath(self.path)}"

    def heading(self, name: str) -> int | None:
        for i, line in enumerate(self.lines):
            if line.startswith("## ") and line[3:].strip().lower() == name:
                return i
        return None

    def ensure_skeleton(self):
        if not self.lines:
            c = self.container
            who = f" ({c.team.name(self.person)})" if c.team and self.person else ""
            self.lines = [f"# {c.name} — Tasks{who}", "",
                          "One line per task; only the title is required. See core/tasks.md.",
                          "", "## Open", "", "## Done", ""]
        if self.heading("open") is None:
            done = self.heading("done")
            at = done if done is not None else len(self.lines)
            self.lines[at:at] = ["## Open", ""]
        if self.heading("done") is None:
            if self.lines and self.lines[-1].strip():
                self.lines.append("")
            self.lines += ["## Done", ""]

    def open_insert_at(self) -> int:
        h = self.heading("open")
        end = len(self.lines)
        for i in range(h + 1, len(self.lines)):
            if self.lines[i].startswith("## "):
                end = i
                break
        last = h
        for i in range(h + 1, end):
            if self.lines[i].strip():
                last = i
        return last + 1

    def done_insert_at(self) -> int:
        h = self.heading("done")
        i = h + 1
        if i < len(self.lines) and not self.lines[i].strip():
            i += 1
        return i

    def insert_block(self, at: int, block: list, pad_before: bool = False):
        if pad_before and at > 0 and self.lines[at - 1].startswith("## "):
            block = [""] + block
        self.lines[at:at] = block
        nxt = at + len(block)
        if nxt < len(self.lines) and self.lines[nxt].startswith("## "):
            self.lines.insert(nxt, "")

    def next_id(self) -> str:
        """One past the highest number this list's key has ever had, anywhere. In a team, numbers
        also continue past older IDs that carried a writer's letter (DAT-D16). Two people who add a
        task before syncing can pick the same number: team.py sync renumbers the one not yet shared."""
        c = self.container
        lettered = bool(c.team)
        if self._hw is None:
            self._hw = id_high_water(f"{c.key}-", exclude=self.path, lettered=lettered)
        text = "\n".join(self.lines)
        pat = rf"\b{re.escape(c.key)}-{'[A-Z]?' if lettered else ''}(\d+)\b"
        n = max([self._hw] + [int(x) for x in re.findall(pat, text)]) + 1
        self._hw = n
        return f"{c.key}-{n}"

    def assign_missing_ids(self) -> list:
        self.parse()
        if not self.writable:  # someone else's file: their Marty numbers its new lines
            return []
        given = []
        for t in self.tasks:
            if not t.id:
                t.id = self.next_id()
                self.lines[t.start] = t.render()
                given.append(t)
        return given

    def save(self):
        if self.conflicted:
            raise UserError(f"{relpath(self.path)} has an unsettled conflict (<<<<<<< and >>>>>>> lines): settle "
                            "it first (keep what's right, delete the marker lines)")
        with locked(self.container):
            for t in self.assign_missing_ids():
                ASSIGNED.append((t.id, t.title, self.container.label))
            if file_sig(self.path) != self.sig:
                raise Changed(str(self.path))
            text = self.newline.join(self.lines).rstrip("\r\n") + self.newline
            atomic_write(self.path, (("﻿" if self.bom else "") + text).encode("utf-8", "surrogateescape"))
            self.sig = file_sig(self.path)
        self.parse()


def list_files(c: Container) -> list:
    """A list's task files that have anything in them: one, or one per person in a team."""
    return [tf for tf in (TaskFile(c, p) for p in c.list_people()) if tf.lines]


def list_tasks(c: Container) -> list:
    return [t for tf in list_files(c) for t in tf.tasks]


def all_files(include_archived: bool = False):
    for c in containers(include_archived):
        yield from list_files(c)


def list_paths(c: Container) -> list:
    """Every file of a list that can hold a task ID: its task files and its _archive/tasks*.md."""
    out = [c.person_path(p) for p in c.list_people()]
    arch = c.dir / "_archive"
    if arch.is_dir():
        out += sorted(arch.glob("tasks*.md"))
    return out


def id_files() -> list:
    """Every file that can hold a task ID, in every list (archived ones too)."""
    return [p for c in containers(include_archived=True) for p in list_paths(c)]


def id_high_water(prefix: str, exclude: Path | None = None, lettered: bool = False) -> int:
    """The highest number after `prefix` (DAT-) in any file that can hold an ID; with lettered, also
    after an older team ID's letter (DAT-D16)."""
    pat = re.compile(rf"\b{re.escape(prefix)}{'[A-Z]?' if lettered else ''}(\d+)\b")
    n = 0
    for p in id_files():
        if exclude is not None and p == exclude:
            continue
        try:
            text = p.read_text(encoding="utf-8", errors="replace")
        except OSError:
            continue
        for m in pat.finditer(text):
            n = max(n, int(m.group(1)))
    return n


def next_id(c: Container, tf: TaskFile) -> str:
    return tf.next_id()


def tombstones() -> dict:
    """{old ID: (new ID, date)} from `- moved OLD → NEW (date)` lines, and from older moves'
    `moved from OLD` notes."""
    out = {}
    for c in containers():
        for p in list_paths(c):
            try:
                text = p.read_text(encoding="utf-8", errors="replace")
            except OSError:
                continue
            for line in text.splitlines():
                m = TOMBSTONE_RE.match(line)
                if m:
                    out[m.group("old")] = (m.group("new"), m.group("date") or "")
    for tf in all_files():
        for t in tf.tasks:
            for note in t.notes:
                m = MOVED_FROM_RE.search(note)
                if m and t.id and m.group("old") not in out:
                    out[m.group("old")] = (t.id, "")
    return out


def find(tid: str, include_closed: bool = True) -> Task:
    tid = tid.strip().upper()
    hits = [t for tf in all_files() for t in tf.tasks if (t.id or "").upper() == tid]
    if not include_closed:
        hits = [t for t in hits if t.is_open]
    if not hits:
        stones, seen, cur, when = tombstones(), {tid}, tid, ""
        while cur in stones and stones[cur][0] not in seen:
            cur, when = stones[cur]
            seen.add(cur)
        if cur != tid:
            print(f"note: {tid} was moved; it's {cur} now" + (f" (moved {when})" if when else ""), file=sys.stderr)
            return find(cur, include_closed)
        raise UserError(f"no task {tid}")
    if len(hits) > 1:
        raise UserError(f"{tid} is ambiguous: " + ", ".join(t.where for t in hits)
                        + " (run lint --fix: it renumbers duplicate IDs)")
    return hits[0]


def with_task(tid: str, fn):
    """Find a task, then lock its list, re-read it, and run fn on the fresh copy. In a team, any
    member may change any task, in whichever person's file it is (git records who changed what)."""
    t = find(tid)
    c, person = t.tf.container, t.tf.person
    if c.team and c.team.problems:
        raise UserError(f"{relpath(c.team.path)} needs fixing first: " + "; ".join(c.team.problems))

    def attempt():
        tf = TaskFile(c, person)
        fresh = [x for x in tf.tasks if (x.id or "").upper() == t.id.upper()]
        if len(fresh) != 1:
            raise UserError(f"{t.id} changed while this ran (another session?): run the command again")
        return fn(fresh[0])
    with locked(c):
        return retry(attempt)


# ── mutations ───────────────────────────────────────────────────────────────

def clean_text(s) -> str:
    """One line: newlines and runs of whitespace become single spaces (a note can't break the file)."""
    return " ".join(str(s or "").split())


def clean_fields(fields: dict) -> dict:
    out = {}
    for k, v in fields.items():
        if v is None or v == "":
            continue
        if not isinstance(v, (str, int)) or isinstance(v, bool):
            raise UserError(f"invalid {k}: {v!r}")
        v = re.sub(r"\s+", "-", str(v).strip())
        if not v:
            continue
        if k == "owner" and v.lower() == "me":
            continue
        if k == "status" and v == "todo":
            continue
        if k == "pri":
            v = v.upper()
            if v == default_pri():
                continue
        if k == "due" and not iso(v):
            d = parse_date(v, prefer="future")
            if not d:
                raise UserError(f"can't read due date '{v}' (try 2026-12-18, fri, +3d, eow, eom, 12-20)")
            v = d.isoformat()
        if not valid_field(k, v):
            raise UserError(f"invalid {k}: '{v}'")
        out[k] = v
    return out


def team_names(c: Container, fields: dict, person: str | None) -> dict:
    """In a team, owner: and for: name a member by handle (Jo, Jo Lee -> jo; me -> yours),
    and an owner who is the file's own person is left out: a task with no owner is theirs."""
    if not c.team:
        return fields
    out, me = dict(fields), c.team.me
    for k in ("owner", "for"):
        v = out.get(k)
        if isinstance(v, str) and v.strip():
            h = me if v.strip().lower() == "me" else c.team.canon(v)
            if h:
                out[k] = h
    if person and out.get("owner") == person:
        out["owner"] = None
    return out


def check_title(title: str, where: str = ""):
    """A title that ends in a valid field token would read back as that field: refuse it."""
    tail = split_body(title)[2]
    if tail:
        raise UserError(f"{where}the title ends with " + " ".join(f"{k}:{v}" for k, v in tail.items())
                        + ", which would read back as a field: pass it as an option or reword the title")


def add_task(c: Container, title: str, fields: dict, note: str | None = None,
             dry_run: bool = False) -> str:
    title = clean_text(title)
    if not title:
        raise UserError("a task needs a title")
    check_title(title)
    person = c.write_person()
    f = clean_fields(team_names(c, fields, person))
    f.setdefault("added", today().isoformat())
    note = clean_text(note)

    def attempt():
        tf = TaskFile(c, person)
        tf.ensure_skeleton()
        t = Task(tf, 0, 0, "", False, tf.next_id(), title, dict(f), "open")
        block = [t.render()] + ([f"  - {note}"] if note else [])
        if not dry_run:
            tf.insert_block(tf.open_insert_at(), block, pad_before=True)
            tf.save()
        return f"{block[0].strip()}  · {c.label}" + ("  (dry run)" if dry_run else "")
    if dry_run:
        return attempt()
    with locked(c):
        return retry(attempt)


def rewrite(t: Task, new_line: str | None = None, extra: list | None = None):
    tf = t.tf
    block = [new_line if new_line is not None else t.render()] + tf.lines[t.start + 1:t.end]
    if extra:
        block += extra
    tf.lines[t.start:t.end] = block
    tf.save()


def close_task(t: Task, dropped: bool, when: dt.date, reason: str | None = None) -> str:
    tf = t.tf
    t.checked = True
    if dropped:
        t.fields["status"] = "dropped"
    elif t.fields.get("status") in ("doing", "waiting", "blocked"):
        t.fields.pop("status")
    t.fields["done"] = when.isoformat()
    block = [t.render()] + tf.lines[t.start + 1:t.end]
    reason = clean_text(reason)
    if reason:
        block.append(f"{t.indent}  - dropped: {reason}")
    if not tf.writable:  # someone else's file: ticked where it stands, so the change stays one line
        tf.lines[t.start:t.end] = block
        tf.save()
        return f"{block[0].strip()}  · {tf.container.label} (in {tf.whose()})"
    del tf.lines[t.start:t.end]
    tf.ensure_skeleton()
    tf.insert_block(tf.done_insert_at(), block, pad_before=True)
    tf.save()
    return f"{block[0].strip()}  · {tf.container.label}"


def reopen_task(t: Task) -> str:
    tf = t.tf
    t.checked = False
    t.fields.pop("done", None)
    if t.fields.get("status") == "dropped":
        t.fields.pop("status")
    t.fields["touched"] = today().isoformat()
    block = [t.render()] + tf.lines[t.start + 1:t.end]
    if not tf.writable:
        tf.lines[t.start:t.end] = block
        tf.save()
        return f"{block[0].strip()}  · {tf.container.label} (in {tf.whose()})"
    del tf.lines[t.start:t.end]
    tf.ensure_skeleton()
    tf.insert_block(tf.open_insert_at(), block, pad_before=True)
    tf.save()
    return f"{block[0].strip()}  · {tf.container.label}"


def set_fields(t: Task, pairs: dict):
    """Returns (the changed line, a due-date message or None). A due date moved LATER counts as a
    re-date ("moved"); earlier, cleared, or first set doesn't. A changed due date gets a dated note."""
    now = today().isoformat()
    due_msg, due_note = None, None
    for k, v in pairs.items():
        if k == "title":
            title = clean_text(v)
            if not title:
                raise UserError("a task needs a title")
            check_title(title)
            t.title = title
            continue
        if k not in FIELD_ORDER or k in ("added", "touched", "moved", "done"):
            raise UserError(f"can't set '{k}' (settable: title, owner, status, pri, due, for, "
                            f"ws, ms, link, src)")
        if k == "status" and v in ("done", "dropped"):
            raise UserError(f"use `tasks.py {'done' if v == 'done' else 'drop'} {t.id}` to close a task")
        if k in ("owner", "for") and t.tf.container.team and v.lower() not in ("none", "-", ""):
            v = team_names(t.tf.container, {k: v}, t.tf.person).get(k) or "none"
        if v.lower() in ("none", "-", ""):
            if k == "due" and t.fields.get("due"):
                due_msg = f"due {t.fields['due']} → none (cleared)"
                due_note = f"due {t.fields['due']} → none"
            t.fields.pop(k, None)
            continue
        new = clean_fields({k: v})
        if k == "due":
            old, nd = iso(t.fields.get("due", "")), iso(new.get("due", ""))
            if old and nd and nd != old:
                if nd > old:
                    t.fields["moved"] = str(t.moved + 1)
                    due_msg = f"due {old} → {nd} (later; re-dated {t.moved}x)"
                    due_note = f"due {old} → {nd}"
                else:
                    due_msg = f"due {old} → {nd} (earlier; not a slip, so not counted as re-dated)"
                    due_note = f"due {old} → {nd} (earlier)"
            elif not old and nd:
                due_msg = f"due set to {nd}"
        if not new:
            t.fields.pop(k, None)
        else:
            t.fields[k] = new[k]
    t.fields["touched"] = now
    t.fields = {k: t.fields[k] for k in FIELD_ORDER if t.fields.get(k)}
    rewrite(t, extra=[f"{t.indent}  - {now}: {due_note}"] if due_note else None)
    return f"{t.render().strip()}  · {t.where}", due_msg


# ── people ──────────────────────────────────────────────────────────────────

def profile_slugs(ws_slugs, include_me: bool) -> set:
    out = set()
    dirs = [workspaces_root() / ws / "people" for ws in ws_slugs]
    if include_me:
        dirs.append(REPO / "me" / "people")
    for d in dirs:
        for p in (sorted(d.glob("*.md")) if d.is_dir() else []):
            if p.stem != "index" and not p.stem.startswith(("_", ".")):
                out.add(person_key(p.stem))
    return out


def people_canon(names, slugs=()):
    """(canon, full_by_first): canon(raw) is a person's key; a bare first name maps to the one full
    firstname-lastname that shares it, when exactly one does."""
    keys = {person_key(n) for n in names if n} | set(slugs)
    keys -= me_aliases()
    full_by_first = {}
    for k in keys:
        if "-" in k:
            full_by_first.setdefault(k.split("-")[0], set()).add(k)

    def canon(raw) -> str:
        k = person_key(raw)
        fulls = full_by_first.get(k, ())
        return next(iter(fulls)) if "-" not in k and len(fulls) == 1 else k
    return canon, full_by_first


def resolve_person(query: str, tasks: list, ws_slugs, include_me: bool):
    """(match(raw) -> bool, canonical key). A full firstname-lastname wins; a first name is fine
    when only one person has it; otherwise the candidates are listed."""
    q = person_key(query)
    if not q:
        raise UserError("give a name")
    names = [t.owner for t in tasks] + [t.fields.get("for") for t in tasks]
    canon, full_by_first = people_canon(names, profile_slugs(ws_slugs, include_me))
    target = q
    if "-" not in q:
        fulls = sorted(full_by_first.get(q, ()))
        if len(fulls) > 1:
            scope = f" in {ws_slugs[0]}" if len(ws_slugs) == 1 else ""
            raise UserError(f"'{query}' could be several people{scope}: {', '.join(fulls)}. "
                            f"Say which, e.g. tasks.py person {fulls[0]}"
                            + (f" --workspace {ws_slugs[0]}" if len(ws_slugs) == 1 else ""))
        if fulls:
            target = fulls[0]
    return (lambda raw: bool(raw) and canon(raw) == target), target


def name_matches(a: str, b: str) -> bool:  # kept for older callers
    a, b = person_key(a), person_key(b)
    return a == b or a.startswith(b + "-") or b.startswith(a + "-")


# ── reports ─────────────────────────────────────────────────────────────────

def milestones(c: Container) -> list:
    rows = []
    try:
        text = (c.dir / "project.md").read_text(encoding="utf-8", errors="replace")
    except OSError:
        return rows
    in_ms = False
    for line in text.splitlines():
        if line.startswith("## "):
            in_ms = line[3:].strip().lower().startswith("milestones")
            continue
        if not in_ms or not line.strip().startswith("|"):
            continue
        cells = [x.strip() for x in line.strip().strip("|").split("|")]
        if len(cells) < 4 or not re.fullmatch(r"M\d+", cells[0]):
            continue
        rows.append({"id": cells[0], "name": cells[1], "target": iso(cells[2]),
                     "target_raw": cells[2], "status": cells[3].lower() or "planned"})
    return rows


def next_milestone(c: Container):
    open_ms = [m for m in milestones(c) if m["status"] not in ("done", "dropped")]
    open_ms.sort(key=lambda m: (m["target"] is None, m["target"] or dt.date.max))
    return open_ms[0] if open_ms else None


LEGACY_MARKER_RE = re.compile(r"\*\*(?:Open|Pending|Still open|Program task)[^*\n]{0,40}:\*\*")
STRUCK_RE = re.compile(r"~~.*?~~")


def live_markers(line: str) -> list:
    """Bold action markers on a line that aren't themselves inside ~~strikethrough~~."""
    return LEGACY_MARKER_RE.findall(STRUCK_RE.sub("", line))


def legacy_markers(c: Container) -> int:
    """Pre-v3 bold action markers still sitting in workstream narrative (not struck)."""
    wdir = c.dir / "workstreams"
    n = 0
    for f in sorted(wdir.glob("*.md")) if wdir.is_dir() else []:
        try:
            lines = f.read_text(encoding="utf-8", errors="replace").splitlines()
        except OSError:
            continue
        n += sum(len(live_markers(l)) for l in lines)
    return n


def deferred_decisions(c: Container) -> list:
    """[(title, n)] for Active decisions in decisions.md with two or more **Deferred lines."""
    try:
        text = (c.dir / "decisions.md").read_text(encoding="utf-8", errors="replace")
    except OSError:
        return []
    out, section, title, n = [], "", None, 0
    for line in text.splitlines() + ["## (end)"]:
        if line.startswith("## ") or line.startswith("### "):
            if title is not None and section == "active" and n >= 2:
                out.append((re.sub(r"\s*\(\d{4}-\d{2}-\d{2}[^)]*\)\s*$", "", title), n))
            title, n = None, 0
            if line.startswith("## "):
                section = line[3:].strip().lower()
            else:
                title = line[4:].strip()
        elif title is not None and re.search(r"\*\*deferred", line, re.I):
            n += 1
    return out


def cap(items: list, n: int = 5, keep: int = 0, sep: str = " · ") -> str:
    """The first `keep` items always, then at most n more, then '+N more'."""
    shown = items[:keep] + items[keep:keep + n]
    more = len(items) - len(shown)
    return sep.join(shown) + (f" · +{more} more" if more > 0 else "")


def bucket(tasks: list, now: dt.date):
    soon, stale = int_setting("due_soon_days"), int_setting("stale_days")
    b = {k: [] for k in ("overdue", "today", "soon", "blocked", "doing", "waiting", "stale")}
    for t in tasks:
        d = t.due
        if d and d < now:
            b["overdue"].append(t)
        elif d and d == now:
            b["today"].append(t)
        elif d and d <= now + dt.timedelta(days=soon):
            b["soon"].append(t)
        elif t.status == "blocked":
            b["blocked"].append(t)
        elif t.status == "doing":
            b["doing"].append(t)
        elif t.status == "waiting" or not t.mine:
            b["waiting"].append(t)
        elif t.last_activity and (now - t.last_activity).days > stale:
            b["stale"].append(t)
    b["overdue"].sort(key=lambda t: (t.pri, t.due))
    for k in ("today", "soon"):
        b[k].sort(key=lambda t: (t.due, t.pri))
    return b


def days_since(d: dt.date | None, now: dt.date) -> str:
    return f"{(now - d).days}d" if d else "?"


def brief_rows(open_t: list, now: dt.date) -> list:
    b = bucket(open_t, now)
    dp = default_pri()

    def overdue(t):
        return (f"{t.display_id} {t.title} (due {short(t.due)}{', ' + t.pri if t.pri != dp else ''}"
                f"{', for ' + t.fields['for'] if t.fields.get('for') else ''}"
                f"{', owner ' + t.owner if not t.mine else ''})")
    pinned = sum(1 for t in b["overdue"] if t.pri in ("P0", "P1"))  # always shown; the cap is for the rest
    rows = [
        ("overdue", cap([overdue(t) for t in b["overdue"]], 5, keep=pinned)),
        ("today", cap([f"{t.display_id} {t.title}" + (f" (owner {t.owner})" if not t.mine else "")
                       for t in b["today"]])),
        ("due soon", cap([f"{t.display_id} {t.title} ({short(t.due)}{', owner ' + t.owner if not t.mine else ''})"
                          for t in b["soon"]])),
        ("blocked", cap([f"{t.display_id} {t.title} ({days_since(t.last_activity, now)})" for t in b["blocked"]])),
        ("doing", cap([f"{t.display_id} {t.title}" for t in b["doing"]])),
        ("waiting", cap([f"{t.owner if not t.mine else '?'}: {t.display_id} {t.title} "
                         f"({days_since(t.last_activity, now)})" for t in b["waiting"]])),
        ("stale", cap([f"{t.display_id} {t.title} ({days_since(t.last_activity, now)} untouched)"
                       for t in b["stale"]])),
    ]
    return [(label, text) for label, text in rows if text]


def in_view(t: Task) -> bool:
    """Outside a team, every task. In a team, the ones that are yours to track: you own it, it's in
    your own file (someone else's task there is one you're waiting on), or it's for you. Teammates'
    own work shows as one line each in the brief, and in full with list --owner."""
    c = t.tf.container
    return not c.team or t.mine or t.tf.writable or c.is_me(t.fields.get("for", ""))


def teammates(ws: Container, lists: list, now: dt.date) -> list:
    """One line per teammate in a team workspace: their open tasks, what they're doing, and the last
    date anything in their files changed (as of your last pull)."""
    team, out = ws.team, []
    me = team.me
    if not me:
        out.append(f"(you're not in {relpath(team.path)}: add yourself, or `- handle:` in me/settings.md)")
    every = [t for c in lists for t in list_tasks(c)]
    for h, (name, _) in team.members.items():
        if h == me:
            continue
        theirs_ = [t for t in every if t.is_open and team.canon(t.owner) == h]
        dates = [d for t in every if t.tf.person == h
                 for d in (iso(t.fields.get(k, "")) for k in ("touched", "added", "done")) if d]
        over = sum(1 for t in theirs_ if t.due and t.due < now)
        bits = [f"{len(theirs_)} open" + (f" ({over} overdue)" if over else "")]
        doing = [f"{t.display_id} {t.title[:50]}" for t in theirs_ if t.status == "doing"]
        if doing:
            bits.append("doing " + cap(doing, 2))
        if dates:
            bits.append(f"last update {short(max(dates))}")
        elif not theirs_:
            bits.append("nothing filed yet")
        out.append(f"{name}: " + " · ".join(bits))
    return out


def assign_ids_everywhere() -> list:
    """Give an ID to every task line that has none, in every live list. [(id, title, label)]."""
    start = len(ASSIGNED)
    for c in list(containers()):
        for person in c.list_people():
            first = TaskFile(c, person)
            if not first.writable or not first.path.exists() or all(t.id for t in first.tasks):
                continue

            def attempt(c=c, person=person):
                tf = TaskFile(c, person)
                if any(not t.id for t in tf.tasks):
                    tf.save()
            try:
                with locked(c):
                    retry(attempt)
            except (UserError, OSError) as e:
                warn(f"couldn't give IDs to the new tasks in {relpath(first.path)}: {e}")
    new = ASSIGNED[start:]
    del ASSIGNED[start:]
    return new


def cmd_brief(args) -> int:
    """Session-start digest. Before printing, it gives an ID to every task line that has none (in
    every live list, under each list's lock) and says which: the only write brief ever does. That's
    how tasks the background memory pass added (always without an ID) get theirs."""
    now = today()
    stale_days, nudge = int_setting("stale_days"), int_setting("waiting_nudge_days")
    week_ago = now - dt.timedelta(days=7)
    cs = list(containers())
    if args.workspace and not any(c.kind == "workspace" and c.slug == args.workspace for c in cs):
        raise UserError(f"no workspace '{args.workspace}'")
    print(f"Marty brief · {now:%a %Y-%m-%d}")
    if not any(c.kind == "workspace" for c in cs):
        print("No workspaces yet: run /marty-onboard (or /marty-new-workspace).")
        return 0
    new_ids = assign_ids_everywhere()
    if new_ids:
        print("New task IDs: " + " · ".join(f"{tid} {title[:60]} ({label})" for tid, title, label in new_ids))
    task_sig, proj_sig, all_open, added7, done7 = [], [], [], 0, 0
    owed = Counter()
    oldest_added = dt.date.max
    for ws in [c for c in cs if c.kind == "workspace"]:
        if args.workspace and ws.slug != args.workspace:
            continue
        print(f"\n== {ws.name} ==")
        projects = [c for c in cs if c.kind == "project" and c.ws == ws.slug]
        paused = [p for p in projects if not p.active]
        ws_open, quiet = [], []
        for c in [p for p in projects if p.active] + [ws]:
            files = list_files(c)
            tasks_ = [t for tf in files for t in tf.tasks if in_view(t)]
            open_t = [t for t in tasks_ if t.is_open]
            all_open += open_t
            ws_open += open_t
            added7 += sum(1 for t in tasks_ if (iso(t.fields.get("added", "")) or dt.date.min) > week_ago)
            oldest_added = min([oldest_added] + [d for d in (iso(t.fields.get("added", "")) for t in tasks_) if d])
            done7 += sum(1 for t in tasks_ if t.status == "done"
                         and (iso(t.fields.get("done", "")) or dt.date.min) > week_ago)
            rows = brief_rows(open_t, now)
            if c.team and c.kind == "project" and not open_t and c.team.canon(c.meta.get("lead", "")) != c.team.me:
                lead = c.team.canon(c.meta.get("lead", ""))
                quiet.append(f"{c.name} [{c.key}]" + (f" ({c.team.name(lead)})" if lead else ""))
                continue  # a teammate's project with nothing of yours in it: one line below, not a block
            if c.kind == "project":
                head = f"{c.name} [{c.key}] · {c.meta.get('health', 'on track')}"
                tgt = iso(c.meta.get("target", ""))
                if tgt:
                    head += f" · target {tgt.isoformat()}"
                ms = next_milestone(c)
                if ms:
                    late = " LATE" if ms["target"] and ms["target"] < now else ""
                    when = ms["target"].isoformat() if ms["target"] else ms["target_raw"] or "no date"
                    head += f" · next {ms['id']} {ms['name']} ({when}){late}"
                    done14 = [t for t in tasks_ if t.status == "done"
                              and (iso(t.fields.get("done", "")) or dt.date.min) >= now - dt.timedelta(days=14)]
                    if ms["target"] and ms["target"] <= now + dt.timedelta(days=14) and len(done14) >= 3 \
                            and not any(t.fields.get("ms") == ms["id"] for t in done14):
                        proj_sig.append(f"{c.slug}: {len(done14)} done in 14d, none for {ms['id']} "
                                        f"({'was ' if late else ''}due {short(ms['target'])})")
                if not files:
                    head += " · no tasks yet" if c.team else " · no tasks.md yet"
                elif c.team and c.meta.get("lead"):
                    head += f" · lead {c.team.name(c.team.canon(c.meta['lead']) or c.meta['lead'])}"
            else:
                if not open_t:
                    continue
                head = f"Workspace list [{c.key}]" + ("" if rows else f" · {len(open_t)} open")
            print(f"  {head}")
            for label, text in rows:
                print(f"    {label:<9} {text}")
            if c.kind == "project":
                print(f"    {len(open_t)} open")
                old = legacy_markers(c)
                if old:
                    print(f"    {old} old action markers in workstreams/: `/marty-thread-review {c.slug}` "
                          f"turns them into tasks")
            for title, n in deferred_decisions(c):
                proj_sig.append(f"{c.slug if c.kind == 'project' else c.ws + '/'}: decision "
                                f"'{title[:50]}' deferred {n}x")
            for t in open_t:
                if t.moved >= 2 and (not c.team or t.mine):
                    task_sig.append((0, -t.moved, f"{t.display_id} re-dated {t.moved}x"))
                if (t.status == "waiting" or not t.mine) and t.last_activity and \
                        (now - t.last_activity).days > nudge:
                    days = (now - t.last_activity).days
                    task_sig.append((1, -days, f"{t.display_id} waiting on {t.owner if not t.mine else 'someone'} "
                                               f"{days}d (nudge?)"))
                if t.fields.get("for") and t.last_activity and \
                        (now - t.last_activity).days > stale_days and t.mine:
                    days = (now - t.last_activity).days
                    task_sig.append((2, -days, f"{t.display_id} for {t.fields['for']} untouched {days}d"))
        if quiet:
            print(f"  Teammates' projects, nothing of yours in them: {', '.join(quiet)}")
        if ws.team:
            if (ws.dir / ".git" / "MERGE_HEAD").exists():
                print("  ! an unfinished sync: a conflict is waiting in this workspace (python3 tools/team.py sync)")
            for problem in ws.team.problems:
                print(f"  ! team.md: {problem} (nobody can write here until it's fixed)")
            print("  Team (one person's open tasks: tasks.py list --owner NAME --workspace "
                  f"{ws.slug})")
            for line in teammates(ws, [p for p in projects if p.active] + [ws], now):
                print(f"    {line}")
        if paused:
            bits = []
            for p in paused:
                ot = [t for t in list_tasks(p) if t.is_open and (not p.team or t.mine)]
                extra = []
                over = sum(1 for t in ot if t.due and t.due < now)
                if over:
                    extra.append(f"{over} overdue")
                fors = sorted({t.fields["for"] for t in ot if t.mine and t.fields.get("for")
                               and not p.is_me(t.fields["for"])})
                if fors:
                    extra.append("owed to " + ", ".join(fors))
                bits.append(p.slug + (f" ({'; '.join(extra)})" if extra else ""))
            print(f"  paused: {', '.join(bits)}")
        canon, _ = people_canon([t.owner for t in ws_open] + [t.fields.get("for") for t in ws_open],
                                profile_slugs([ws.slug], False))
        forms = {}  # one person, possibly written two ways (Dana, dana-reyes): count them together
        for t in ws_open:
            to = t.fields.get("for")
            if t.mine and not to and ws.team and not t.tf.writable and t.tf.person:
                to = ws.team.name(t.tf.person)  # a task of yours in their file: they're waiting on it
            if t.mine and to and not t.tf.container.is_me(to):  # for: your own handle is no one else's
                forms.setdefault(canon(to), Counter())[to] += 1
        for k, raw in forms.items():
            one_way = len({person_key(x) for x in raw}) == 1
            owed[raw.most_common(1)[0][0] if one_way else k] += sum(raw.values())
    agg = []
    p0 = sum(1 for t in all_open if t.pri == "P0")
    if p0 >= 3:
        agg.append(f"{p0} P0s open")
    if added7 >= 5 and added7 >= 2 * max(done7, 1) and oldest_added <= week_ago:
        agg.append(f"{added7} added vs {done7} done in 7 days")  # only once there's a week of history
    signals = agg + proj_sig + [s for _, _, s in sorted(task_sig)]
    print(f"\nTotals: {len(all_open)} open · {added7} added / {done7} done in 7 days")
    if owed:
        merged = Counter()
        for k, v in owed.items():  # one person written two ways in two lists
            merged[next((x for x in merged if person_key(x) == person_key(k)), k)] += v
        print("You owe: " + ", ".join(f"{k} ({v})" for k, v in sorted(merged.items(), key=lambda x: -x[1])))
    if signals:
        print("Signals: " + cap(signals, 8))
    return 0


def matches_filters(t: Task, args, now: dt.date, owner_match=None, for_match=None) -> bool:
    st = args.status
    if st == "open" and not t.is_open:
        return False
    if st == "closed" and t.is_open:
        return False
    if st not in ("open", "closed", "all") and t.status not in st.split(","):
        return False
    team = t.tf.container.team
    if args.owner:
        if args.owner == "me" and not t.mine:
            return False
        if args.owner == "others" and (t.mine or not in_view(t)):  # in a team: what you're waiting on
            return False
        if args.owner not in ("me", "others"):
            if team and team.canon(args.owner):
                if team.canon(t.owner) != team.canon(args.owner):
                    return False
            elif not (owner_match or (lambda r: name_matches(r, args.owner)))(t.owner):
                return False
    if args.for_:
        f = t.fields.get("for")
        if team and team.canon(args.for_):
            if not f or team.canon(f) != team.canon(args.for_):
                return False
        elif not (f and (for_match or (lambda r: name_matches(r, args.for_)))(f)):
            return False
    if args.ws and t.fields.get("ws") != args.ws:
        return False
    if args.ms and t.fields.get("ms") != args.ms:
        return False
    if args.overdue and not (t.due and t.due < now):
        return False
    if args.due_within is not None and not (t.due and t.due <= now + dt.timedelta(days=args.due_within)):
        return False
    if args.pri and t.pri not in [p.upper() for p in args.pri.split(",")]:
        return False
    if args.stale and not (t.last_activity and (now - t.last_activity).days > int_setting("stale_days")):
        return False
    return True


def selected_files(to: str | None, include_inactive: bool = False, workspace: str | None = None):
    if to:
        c = resolve_target(to)
        return list_files(c) or [TaskFile(c, (c.list_people() or [None])[0])]
    if workspace and not any(c.kind == "workspace" and c.slug == workspace for c in containers()):
        raise UserError(f"no workspace '{workspace}'")
    return [tf for tf in all_files() if (include_inactive or tf.container.active)
            and (not workspace or tf.container.ws == workspace)]


def scope_workspaces(files: list, workspace: str | None) -> list:
    return [workspace] if workspace else sorted({tf.container.ws for tf in files})


def cmd_list(args) -> int:
    now = today()
    files = selected_files(args.to, args.include_paused, args.workspace)
    pool = [t for tf in files for t in tf.tasks]
    wss = scope_workspaces(files, args.workspace)
    owner_match = for_match = None
    teams = [tf.container.team for tf in files if tf.container.team]
    if args.owner and args.owner not in ("me", "others") and not any(tm.canon(args.owner) for tm in teams):
        owner_match = resolve_person(args.owner, pool, wss, not args.workspace)[0]
    if args.for_ and not any(tm.canon(args.for_) for tm in teams):
        for_match = resolve_person(args.for_, pool, wss, not args.workspace)[0]
    tasks = [t for t in pool if matches_filters(t, args, now, owner_match, for_match)]
    tasks.sort(key=lambda t: (t.due is None, t.due or dt.date.max, t.pri, t.where))
    if args.json:
        # due_day and idle_days are computed here so the model never works out weekdays or ages itself
        print(json.dumps([{"id": t.id, "title": t.title, "status": t.status, "owner": t.owner,
                           "pri": t.pri, "where": t.where, **t.fields,
                           **({"due_day": short(t.due)} if t.due else {}),
                           "idle_days": (now - t.last_activity).days if t.last_activity else None}
                          for t in tasks], indent=1))
        return 0
    for t in tasks:
        print(t.summary(with_where=True))
    if not tasks:
        print("(no matching tasks)")
    return 0


TARGET_HELP = "ws/project, a project slug, a workspace slug, or ws/ for the workspace list"


def cmd_add(args) -> int:
    c = resolve_target(args.to)
    fields = {"owner": args.owner, "status": args.status, "pri": args.pri, "due": args.due,
              "for": args.for_, "ws": args.ws, "ms": args.ms, "src": args.src, "link": args.link}
    print(add_task(c, " ".join(args.title), fields, args.note, args.dry_run))
    return 0


BATCH_FIELDS = ("owner", "status", "pri", "due", "for", "ws", "ms", "src", "link")


def cmd_add_batch(args) -> int:
    batch_file = Path(args.file) if args.file else None
    if batch_file is not None:
        try:
            raw = batch_file.read_text(encoding="utf-8")
        except (OSError, ValueError) as e:
            raise UserError(f"can't read {args.file}: {e}")
    else:
        raw = args.json if args.json is not None else sys.stdin.read()
    raw = raw.strip()
    if not raw:
        raise UserError("no JSON given (stdin or --json)")
    try:
        items = json.loads(raw) if raw.startswith("[") else [json.loads(l) for l in raw.splitlines() if l.strip()]
    except json.JSONDecodeError as e:
        raise UserError(f"bad JSON: {e}")
    plan = []
    for i, it in enumerate(items, 1):  # validate everything before writing anything
        if not isinstance(it, dict) or not isinstance(it.get("title"), str) or not it["title"].strip():
            raise UserError(f"item {i}: needs a title")
        for k in ("note", "to"):
            if it.get(k) is not None and not isinstance(it.get(k), str):
                raise UserError(f"item {i}: '{k}' must be text")
        check_title(clean_text(it["title"]), f"item {i}: ")
        c = resolve_target(it.get("to") or args.to)
        fields = {k: it.get(k) for k in BATCH_FIELDS}
        try:
            clean_fields(dict(fields))
        except UserError as e:
            raise UserError(f"item {i}: {e}")
        plan.append((c, it["title"], fields, it.get("note")))
    for c, title, fields, note in plan:
        print(add_task(c, title, fields, note, args.dry_run))
    if batch_file is not None and batch_file.name.startswith(".batch") and not args.dry_run:
        batch_file.unlink()  # scratch batch files are consumed once applied
    return 0


def cmd_done(args) -> int:
    when = parse_date(args.date) if args.date else today()
    if when is None:
        raise UserError(f"can't read --date '{args.date}' (try 2026-12-18, yesterday, mon)")
    for tid in args.ids:
        def fn(t):
            if not t.is_open:
                return f"{t.id} is already closed ({t.status})"
            return close_task(t, False, when)
        print(with_task(tid, fn))
    return 0


def cmd_drop(args) -> int:
    def fn(t):
        if not t.is_open:
            return f"{t.id} is already closed ({t.status})"
        return close_task(t, True, today(), args.reason)
    print(with_task(args.id, fn))
    return 0


def cmd_reopen(args) -> int:
    def fn(t):
        if t.is_open:
            return f"{t.id} is already open"
        return reopen_task(t)
    print(with_task(args.id, fn))
    return 0


def cmd_set(args) -> int:
    pairs = {}
    for p in args.pairs:
        if "=" not in p:
            raise UserError(f"expected key=value, got '{p}'")
        k, v = p.split("=", 1)
        pairs[k.strip().lower()] = v.strip()
    line, due_msg = with_task(args.id, lambda t: set_fields(t, pairs))
    print(line)
    if due_msg:
        print(f"  {due_msg}")
    return 0


def cmd_note(args) -> int:
    text = clean_text(" ".join(args.text))
    if not text:
        raise UserError("the note is empty")

    def fn(t):
        t.fields["touched"] = today().isoformat()
        rewrite(t, extra=[f"{t.indent}  - {today().isoformat()}: {text}"])
        return f"noted on {t.id}  · {t.where}"
    print(with_task(args.id, fn))
    return 0


def cmd_move(args) -> int:
    t = find(args.id)
    if not t.is_open:
        raise UserError(f"{t.id} is closed ({t.status}): reopen it first (tasks.py reopen {t.id}), "
                        "or leave it where it closed")
    if t.tf.container.team and t.tf.container.team.problems:
        raise UserError(f"{relpath(t.tf.container.team.path)} needs fixing first: "
                        + "; ".join(t.tf.container.team.problems))
    dest = resolve_target(args.to)
    dest_person = dest.write_person()
    src_c, src_person = t.tf.container, t.tf.person
    if dest.dir == src_c.dir and dest_person == src_person:
        print(f"{t.id} is already in {dest.label}")
        return 0
    old_id = t.id
    notes = [l.strip()[2:] if l.strip().startswith("- ") else l.strip() for l in t.notes]
    fields = {k: v for k, v in t.fields.items() if k not in ("added", "touched", "moved", "done")}
    if t.mine:  # yours stays yours, whatever "no owner" means where it lands
        fields.pop("owner", None)
    elif not fields.get("owner"):
        fields["owner"] = t.owner
    f = clean_fields(team_names(dest, fields, dest_person))
    f["added"] = t.fields.get("added") or today().isoformat()
    f["touched"] = today().isoformat()
    if t.fields.get("moved"):
        f["moved"] = t.fields["moved"]

    def write_copy():  # 1. the copy exists before the original goes: a failure leaves a duplicate, never a loss
        tf = TaskFile(dest, dest_person)
        tf.ensure_skeleton()
        nt = Task(tf, 0, 0, "", False, tf.next_id(), t.title, dict(f), "open")
        block = [nt.render()] + [f"  - {n}" for n in notes] + [f"  - {today().isoformat()}: moved from {old_id}"]
        tf.insert_block(tf.open_insert_at(), block, pad_before=True)
        tf.save()
        return nt.id, block[0].strip()
    with locked(dest):
        new_id, line = retry(write_copy)

    def retire():  # 2. drop the original and leave a tombstone, so old_id is never handed out again
        src = TaskFile(src_c, src_person)
        for s_t in src.tasks:
            if s_t.id == old_id:
                del src.lines[s_t.start:s_t.end]
                break
        src.ensure_skeleton()
        src.insert_block(src.done_insert_at(), [f"- moved {old_id} → {new_id} ({today().isoformat()})"],
                         pad_before=True)
        src.save()
    try:
        with locked(src_c):
            retry(retire)
    except (UserError, OSError) as e:
        print(f"{old_id} -> {line}  · {dest.label}")
        raise UserError(f"copied to {new_id}, but couldn't remove {old_id} from {relpath(t.tf.path)} "
                        f"({e}): drop {old_id} by hand")
    print(f"{old_id} -> {line}  · {dest.label}")
    return 0


def cmd_show(args) -> int:
    t = find(args.id)
    print(f"{t.where}  ({relpath(t.tf.path)})")
    print(t.tf.lines[t.start])
    for n in t.notes:
        print(n)
    return 0


def cmd_person(args) -> int:
    now = today()
    files = selected_files(None, include_inactive=True, workspace=args.workspace)
    pool = [t for tf in files for t in tf.tasks]
    wss = scope_workspaces(files, args.workspace) if args.workspace else \
        sorted(c.slug for c in containers() if c.kind == "workspace")
    teams = {str(tf.container.team.path): tf.container.team for tf in files if tf.container.team}
    known = [tm for tm in teams.values() if tm.canon(args.name)]
    if known:  # a teammate: their handle, full name, or first name
        tm = known[0]
        h = tm.canon(args.name)
        match, who = (lambda raw: bool(raw) and tm.canon(raw) == h), tm.name(h)
    else:
        match, who = resolve_person(args.name, pool, wss, include_me=not args.workspace)
    owns = [t for t in pool if t.is_open and not t.mine and match(t.owner)]
    owed = [t for t in pool if t.is_open and t.mine and match(t.fields.get("for"))]
    others = [t for t in pool if t.is_open and not t.mine and not match(t.owner) and match(t.fields.get("for"))]
    recent = [t for t in pool if t.status == "done" and (match(t.owner) or match(t.fields.get("for")))
              and (iso(t.fields.get("done", "")) or dt.date.min) >= now - dt.timedelta(days=30)]
    print(f"{who}{' (' + args.workspace + ')' if args.workspace else ''}: what's open between you")
    print(f"\nThey own ({len(owns)}):")
    for t in owns:
        print(f"  {t.summary(with_where=True)}  [{days_since(t.last_activity, now)} since last touch]")
    print(f"\nYou owe them ({len(owed)}):")
    for t in sorted(owed, key=lambda t: (t.due is None, t.due or dt.date.max)):
        late = f"  OVERDUE {(now - t.due).days}d" if t.due and t.due < now else ""
        print(f"  {t.summary(with_where=True)}{late}")
    if others:
        print(f"\nOthers owe them ({len(others)}):")
        for t in others:
            print(f"  {t.summary(with_where=True)}")
    if recent:
        print(f"\nClosed together in the last 30 days ({len(recent)}):")
        for t in recent[:10]:
            print(f"  {t.display_id} {t.title} (done {t.fields.get('done')})")
    first = who.split("-")[0]
    loose = sorted({x for t in pool for x in (t.owner, t.fields.get("for") or "")
                    if "-" in who and person_key(x) == first})
    if loose and not match(loose[0]):
        print(f"\nNot counted: tasks that name just '{loose[0]}', which could be someone else with that first name.")
    return 0


def cmd_week(args) -> int:
    now = today()
    since = parse_date(args.since, now) if args.since else now - dt.timedelta(days=6)
    if args.since and re.fullmatch(r"-\d+d", args.since.strip()):
        since = now - dt.timedelta(days=int(args.since.strip()[1:-1]))
    if since is None:
        raise UserError(f"can't read --since '{args.since}' (try today, mon, -7d, 2026-12-07)")
    if since > now:
        since -= dt.timedelta(days=7)
    print(f"Window {since.isoformat()} → {now.isoformat()}")
    shown = False

    def within(field, t):
        return since <= (iso(t.fields.get(field, "")) or dt.date.min) <= now
    lists = {}  # one entry per list, however many files it has (a team list has one per person)
    for tf in selected_files(args.to, workspace=args.workspace):
        lists.setdefault(str(tf.container.dir), (tf.container, []))[1].extend(t for t in tf.tasks if in_view(t))
    for c, tasks_ in lists.values():
        done = [t for t in tasks_ if t.status == "done" and within("done", t)]
        dropped = [t for t in tasks_ if t.status == "dropped" and within("done", t)]
        added = [t for t in tasks_ if within("added", t)]
        slipped = [t for t in tasks_ if t.is_open and t.due and t.due < now]
        redated = [t for t in tasks_ if t.is_open and t.moved >= 1 and
                   since <= (iso(t.fields.get("touched", "")) or dt.date.min)]
        counted = {id(t) for t in done + dropped + added + redated}
        changed = [t for t in tasks_ if within("touched", t) and id(t) not in counted]
        upcoming = [t for t in tasks_ if t.is_open and t.due and now <= t.due <= now + dt.timedelta(days=7)]
        if not any((done, dropped, added, slipped, redated, changed, upcoming)):
            continue
        shown = True
        head = f"{c.name} [{c.key}]" if c.kind == "project" else f"{c.name} workspace list [{c.key}]"
        if c.kind == "project":
            head += f" · {c.meta.get('health', 'on track')}"
        print(f"\n{head}  ({c.label})")
        for label, items, fmt in (
            ("done", done, lambda t: f"{t.display_id} {t.title} ({t.fields.get('done')})"),
            ("dropped", dropped, lambda t: f"{t.display_id} {t.title}"),
            ("added", added, lambda t: f"{t.display_id} {t.title}"),
            ("overdue", slipped, lambda t: f"{t.display_id} {t.title} (due {t.due.isoformat()}"
                                           f"{', re-dated ' + str(t.moved) + 'x' if t.moved else ''})"),
            ("re-dated", [t for t in redated if t not in slipped],
             lambda t: f"{t.display_id} {t.title} ({t.moved}x, now {t.due.isoformat() if t.due else 'no date'})"),
            ("changed", changed, lambda t: t.summary()),
            ("next 7d", upcoming, lambda t: f"{t.display_id} {t.title} ({short(t.due)})"),
        ):
            if items:
                print(f"  {label} ({len(items)}): " + cap([fmt(t) for t in items], 12))
    if not shown:
        print("(no task activity in this window)")
    return 0


def cmd_milestones(args) -> int:
    now = today()
    if args.workspace and not any(c.kind == "workspace" and c.slug == args.workspace for c in containers()):
        raise UserError(f"no workspace '{args.workspace}'")
    projs = [resolve_target(args.to)] if args.to else [
        c for c in containers() if c.kind == "project" and c.active
        and (not args.workspace or c.ws == args.workspace)]
    for c in projs:
        if c.kind != "project":
            continue
        ms = milestones(c)
        tasks = list_tasks(c)
        print(f"{c.name} [{c.key}]  ({c.label})")
        if not ms:
            print("  (no milestones in project.md)")
            continue
        for m in ms:
            mt = [t for t in tasks if t.fields.get("ms") == m["id"]]
            open_n = sum(1 for t in mt if t.is_open)
            over = sum(1 for t in mt if t.is_open and t.due and t.due < now)
            late = m["target"] and m["target"] < now and m["status"] not in ("done", "dropped")
            bits = [m["target_raw"] or "no date", m["status"]]
            if mt:
                bits.append(f"{open_n} open / {len(mt) - open_n} closed" + (f", {over} overdue" if over else ""))
            if late:
                bits.append(f"LATE {(now - m['target']).days}d")
            print(f"  {m['id']} {m['name']} · " + " · ".join(bits))
    return 0


def cmd_projects(args) -> int:
    now = today()
    for c in containers(include_archived=args.all):
        open_t = [t for t in list_tasks(c) if t.is_open]
        over = sum(1 for t in open_t if t.due and t.due < now)
        if c.kind == "workspace":
            print(f"{c.name}  [{c.key}]  workspace {c.slug}/{' (archived)' if c.archived else ''}"
                  f" · {len(open_t)} open on its own list")
            continue
        bits = [c.status, c.meta.get("health", "on track")]
        if c.team and c.meta.get("lead"):
            bits.append(f"lead {c.team.name(c.team.canon(c.meta['lead']) or c.meta['lead'])}")
        tgt = c.meta.get("target")
        if tgt and tgt != "none":
            bits.append(f"target {tgt}")
        bits.append(f"{len(open_t)} open" + (f" ({over} overdue)" if over else ""))
        ms = next_milestone(c)
        if ms:
            late = " LATE" if ms["target"] and ms["target"] < now else ""
            bits.append(f"next {ms['id']} {ms['name']} {ms['target_raw']}{late}")
        print(f"  {c.label}  [{c.key}] {c.name} · " + " · ".join(bits))
        goal = project_goal(c)
        print(f"      goal: {goal[:200] if goal else '(not set yet)'}")
    return 0


def cmd_key(args) -> int:
    taken = {c.key for c in containers(include_archived=True)}
    name = " ".join(args.name)
    words = [w for w in re.split(r"[^A-Za-z0-9]+", name) if w]
    first = (words[0] if words else "T").upper()
    cands = [first[:3], derive_key(name), first[:4], first[:2]]
    for cand in cands:
        if cand and KEY_RE.fullmatch(cand) and cand not in taken:
            print(cand)
            return 0
    base = cands[0] if re.fullmatch(r"[A-Z][A-Z0-9]{0,6}", cands[0] or "") else "T"
    n = 2
    while f"{base}{n}" in taken:
        n += 1
    print(f"{base}{n}")
    return 0


def cmd_date(args) -> int:
    d = parse_date(" ".join(args.expr), prefer="future")
    if not d:
        raise UserError(f"can't read date '{' '.join(args.expr)}'")
    print(d.isoformat(), d.strftime("%A"))
    return 0


def near_miss_lines(tf: TaskFile) -> list:
    """Line numbers of hand-typed lines that look like tasks but don't parse, outside any task's notes."""
    in_task = set()
    for t in tf.tasks:
        in_task.update(range(t.start, t.end))
    return [i for i, line in enumerate(tf.lines)
            if i not in in_task and not TASK_RE.match(line) and NEAR_TASK_RE.match(line)]


def lint_report(tf: TaskFile, seen: dict, problems: list, fixing: bool):
    c, rel = tf.container, relpath(tf.path)
    if not tf.writable:  # someone else's file in a team: only its IDs count here (a clash with yours)
        for t in tf.tasks:
            if t.id:
                if t.id in seen and not fixing:
                    problems.append(f"{rel}:{t.start + 1}: duplicate ID {t.id} (also {seen[t.id]})")
                seen.setdefault(t.id, f"{rel}:{t.start + 1}")
        return
    for t in tf.tasks:
        where = f"{rel}:{t.start + 1}"
        for tok in t.title.split():
            fm = LOOSE_FIELD_RE.match(tok)
            if fm and not valid_field(fm.group("k"), fm.group("v")):
                problems.append(f"{where}: '{tok}' looks like a field but isn't valid (stays in the title)")
        if t.id:
            if t.id in seen and not fixing:
                problems.append(f"{where}: duplicate ID {t.id} (also {seen[t.id]}): lint --fix renumbers it")
            seen.setdefault(t.id, where)
            if not t.id.startswith(c.key + "-"):
                problems.append(f"{where}: {t.id} doesn't use this list's key {c.key} (fine if moved by hand)")
        if not t.checked and t.fields.get("status") == "dropped":
            problems.append(f"{where}: '- [ ]' with status:dropped is hidden from every view: "
                            f"close it (tasks.py drop {t.display_id}) or remove the field")
    if fixing:
        return
    for t in tf.tasks:
        if not t.id:
            problems.append(f"{rel}:{t.start + 1}: task without an ID")
        if t.checked and t.section != "done":
            problems.append(f"{rel}:{t.start + 1}: closed task outside ## Done")
        if not t.checked and t.section == "done":
            problems.append(f"{rel}:{t.start + 1}: open task under ## Done")
    for i in near_miss_lines(tf):
        problems.append(f"{rel}:{i + 1}: looks like a task but won't parse (write it as '- [ ] Title'): "
                        f"{tf.lines[i].strip()[:60]}")


def lint_fix(c: Container, person: str | None, keepers: dict, kept: set, fixed: list, problems: list):
    tf = TaskFile(c, person)
    rel = relpath(tf.path)
    tf.ensure_skeleton()
    tf.parse()  # ensure_skeleton can insert lines above tasks: refresh their line numbers
    # duplicate IDs: the keeper keeps it; every other copy gets a new ID and a note
    for t in sorted(tf.tasks, key=lambda t: -t.start):
        if t.id in keepers:
            if keepers[t.id] == (str(tf.path), tf.lines[t.start]) and t.id not in kept:
                kept.add(t.id)
                continue
            old = t.id
            t.id = tf.next_id()
            tf.lines[t.start] = t.render()
            tf.lines.insert(t.end, f"{t.indent}  - {today().isoformat()}: renumbered: was a second {old}")
            fixed.append(f"{rel}: duplicate {old} renumbered {t.id} ('{t.title[:40]}')")
    tf.parse()
    for i in near_miss_lines(tf):
        m = NEAR_TASK_RE.match(tf.lines[i])
        box, body = m.group("box").strip(), m.group("body")
        if not body or box not in ("", "x", "X"):
            problems.append(f"{rel}:{i + 1}: looks like a task but won't parse; fix it by hand: "
                            f"{tf.lines[i].strip()[:60]}")
            continue
        tf.lines[i] = f"{m.group('indent')}- [{'x' if box else ' '}] {body}"
        fixed.append(f"{rel}:{i + 1}: rewrote as a task line: {tf.lines[i].strip()[:60]}")
    tf.parse()
    if c.team:  # owner: and for: name members by handle; your own name as owner is left out
        for t in tf.tasks:
            new = team_names(c, {k: t.fields.get(k) for k in ("owner", "for")}, person)
            if any((new.get(k) or None) != (t.fields.get(k) or None) for k in ("owner", "for")):
                for k in ("owner", "for"):
                    if new.get(k):
                        t.fields[k] = new[k]
                    else:
                        t.fields.pop(k, None)
                t.fields = {k: t.fields[k] for k in FIELD_ORDER if t.fields.get(k)}
                tf.lines[t.start] = t.render()
                fixed.append(f"{t.display_id}: owner/for written as handles")
        tf.parse()
    for t in tf.tasks:
        toks = t.title.split()
        keep_toks = []
        for tok in toks:
            fm = LOOSE_FIELD_RE.match(tok)
            if fm and fm.group("k") == "due" and not iso(fm.group("v")) and parse_date(fm.group("v"), prefer="future"):
                t.fields["due"] = parse_date(fm.group("v"), prefer="future").isoformat()
                fixed.append(f"{t.display_id if t.id else t.title[:30]}: due:{fm.group('v')} -> {t.fields['due']}")
                continue
            keep_toks.append(tok)
        if len(keep_toks) != len(toks):
            t.title = " ".join(keep_toks)
            t.fields = {k: t.fields[k] for k in FIELD_ORDER if t.fields.get(k)}
            tf.lines[t.start] = t.render()
    start = len(ASSIGNED)
    tf.save()  # also gives IDs to the lines that have none
    for tid, title, _ in ASSIGNED[start:]:
        fixed.append(f"{rel}: assigned {tid} to '{title[:50]}'")
    del ASSIGNED[start:]
    limit = len(tf.tasks) + 1
    for _ in range(limit):  # an unchecked status:dropped line is reported above, never reopened
        bad = next((t for t in tf.tasks if (t.checked and t.section != "done")
                    or (not t.checked and t.section == "done" and t.fields.get("status") != "dropped")), None)
        if not bad:
            return
        label = bad.id or bad.title[:30]
        if bad.checked:
            bad.fields.setdefault("done", today().isoformat())
            close_task(bad, bad.fields.get("status") == "dropped", iso(bad.fields["done"]) or today())
            fixed.append(f"{label}: moved to ## Done")
        else:
            reopen_task(bad)
            fixed.append(f"{label}: moved to ## Open")
        tf = TaskFile(c, person)
    problems.append(f"{rel}: stopped re-filing after {limit} moves: run lint --fix again")


def cmd_lint(args) -> int:
    problems, fixed, seen = [], [], {}
    files = list(all_files(include_archived=False))
    by_id = {}
    for tf in files:
        for t in tf.tasks:
            if t.id:
                by_id.setdefault(t.id, []).append(t)
    keepers = {}  # duplicate ID -> the copy that keeps it: its own list's key first, then the oldest
    for tid, ts in by_id.items():
        if len(ts) > 1:
            k = min(ts, key=lambda t: (not tid.startswith(t.tf.container.key + "-"),
                                       iso(t.fields.get("added", "")) or dt.date.max, str(t.tf.path), t.start))
            keepers[tid] = (str(k.tf.path), k.tf.lines[k.start])
    users = {}
    for c in containers():
        users.setdefault(c.key, []).append(c.label)
        if c.team and c.kind == "workspace":
            problems += [f"{relpath(c.team.path)}: {p}" for p in c.team.problems]
            if not c.team.me:
                problems.append(f"{relpath(c.team.path)} doesn't list you (matched against the name in "
                                "me/settings.md): add yourself, or `- handle:` in me/settings.md")
        if c.team and c.tasks_path.exists():
            problems.append(f"{relpath(c.tasks_path)}: a shared list in a team workspace, where its tasks "
                            f"count as {c.team.name(TaskFile(c).default_owner)}'s: move each task into its "
                            "owner's tasks/<handle>.md")
    for k, labels in sorted(users.items()):
        if len(labels) > 1:
            problems.append(f"key {k} is used by {', '.join(labels)}: give each its own `- key:` line "
                            f"(python3 tools/tasks.py key NAME suggests a free one)")
    kept = set()
    for tf in files:
        lint_report(tf, seen, problems, args.fix)
        if args.fix and tf.writable:
            c, person = tf.container, tf.person
            with locked(c):
                retry(lambda: lint_fix(c, person, keepers, kept, fixed, problems))
    for p in problems:
        print(f"problem: {p}")
    for f in fixed:
        print(f"fixed: {f}")
    if not problems and not fixed:
        print("ok: every task line parses")
    return 1 if problems and not args.fix else 0


def archive_path(tf: TaskFile) -> Path:
    return tf.container.dir / "_archive" / (f"tasks-done-{tf.person}.md" if tf.person else "tasks-done.md")


def archive_file(c: Container, person: str | None, cutoff: dt.date) -> int:
    tf = TaskFile(c, person)
    old = [t for t in tf.tasks if t.checked and (iso(t.fields.get("done", "")) or today()) < cutoff]
    spans = [(t.start, t.end) for t in old]
    for i, line in enumerate(tf.lines):
        m = TOMBSTONE_RE.match(line)
        if m and iso(m.group("date") or "") and iso(m.group("date")) < cutoff:
            spans.append((i, i + 1))
    if not spans:
        return 0
    dest = archive_path(tf)
    try:
        existing = dest.read_bytes().decode("utf-8", "surrogateescape")
    except FileNotFoundError:
        existing = (f"# {c.name} — Archived Tasks\n\nClosed tasks moved out of tasks.md "
                    "by `tasks.py archive`.\n")
    blocks = []
    for s, e in sorted(spans, reverse=True):
        block = "\n".join(tf.lines[s:e])
        if block not in existing:  # a retry after a crash between the two writes doesn't add it twice
            blocks.insert(0, block)
        del tf.lines[s:e]
    if file_sig(tf.path) != tf.sig:
        raise Changed(str(tf.path))
    if blocks:
        atomic_write(dest, (existing.rstrip("\n") + "\n\n" + "\n".join(blocks) + "\n").encode("utf-8", "surrogateescape"))
    tf.save()
    return len(old)


def cmd_archive(args) -> int:
    cutoff = today() - dt.timedelta(days=args.days)
    total = 0
    for tf in [f for f in all_files() if f.writable]:  # in a team, only your own file
        c, person = tf.container, tf.person
        with locked(c):
            n = retry(lambda: archive_file(c, person, cutoff))
        if n:
            total += n
            print(f"{c.label}: archived {n} closed tasks -> {relpath(archive_path(tf))}")
    if not total:
        print(f"nothing closed before {cutoff.isoformat()}")
    return 0


# ── CLI ─────────────────────────────────────────────────────────────────────

def build_parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(prog="tasks.py", description="Marty task tool (see module docstring)")
    sub = ap.add_subparsers(dest="cmd")

    p = sub.add_parser("brief", help="session-start digest (first gives IDs to task lines that have none)")
    p.add_argument("--workspace")
    p.set_defaults(fn=cmd_brief)

    p = sub.add_parser("list", help="filtered task list")
    p.add_argument("--to", help=TARGET_HELP + " (one list)")
    p.add_argument("--workspace", help="every list in this workspace: its projects and its own")
    p.add_argument("--status", default="open", help="open (default), closed, all, or e.g. waiting,blocked")
    p.add_argument("--owner", help="me, others, or a name")
    p.add_argument("--for", dest="for_", help="who the task is for")
    p.add_argument("--ws", help="workstream slug")
    p.add_argument("--ms", help="milestone id")
    p.add_argument("--pri", help="e.g. P0,P1")
    p.add_argument("--overdue", action="store_true")
    p.add_argument("--due-within", type=int, help="due within N days (includes overdue)")
    p.add_argument("--stale", action="store_true")
    p.add_argument("--include-paused", action="store_true")
    p.add_argument("--json", action="store_true")
    p.set_defaults(fn=cmd_list)

    def task_opts(p):
        p.add_argument("--to", help=TARGET_HELP)
        p.add_argument("--owner")
        p.add_argument("--status", choices=["todo", "doing", "waiting", "blocked"])
        p.add_argument("--pri")
        p.add_argument("--due", help="2026-12-18, fri, next-mon, +3d, eow, eom, 12-20")
        p.add_argument("--for", dest="for_")
        p.add_argument("--ws")
        p.add_argument("--ms")
        p.add_argument("--src")
        p.add_argument("--link")
        p.add_argument("--dry-run", action="store_true")

    p = sub.add_parser("add", help="add one task")
    p.add_argument("title", nargs="+")
    task_opts(p)
    p.add_argument("--note")
    p.set_defaults(fn=cmd_add)

    p = sub.add_parser("add-batch", help="add tasks from JSON: [{title, to, due, owner, ...}]")
    p.add_argument("--to", help="default target for items without 'to'")
    p.add_argument("--file", help="JSON file (a file named .batch*.json is deleted once applied)")
    p.add_argument("--json", help="JSON text (otherwise read stdin)")
    p.add_argument("--dry-run", action="store_true")
    p.set_defaults(fn=cmd_add_batch)

    p = sub.add_parser("done", help="complete tasks")
    p.add_argument("ids", nargs="+")
    p.add_argument("--date")
    p.set_defaults(fn=cmd_done)

    p = sub.add_parser("drop", help="close a task without doing it")
    p.add_argument("id")
    p.add_argument("--reason")
    p.set_defaults(fn=cmd_drop)

    p = sub.add_parser("reopen", help="reopen a closed task")
    p.add_argument("id")
    p.set_defaults(fn=cmd_reopen)

    p = sub.add_parser("set", help="change fields: due=fri owner=Sam status=waiting title='...'")
    p.add_argument("id")
    p.add_argument("pairs", nargs="+")
    p.set_defaults(fn=cmd_set)

    p = sub.add_parser("note", help="add a dated note under a task")
    p.add_argument("id")
    p.add_argument("text", nargs="+")
    p.set_defaults(fn=cmd_note)

    p = sub.add_parser("move", help="move an open task to another list")
    p.add_argument("id")
    p.add_argument("--to", required=True, help=TARGET_HELP)
    p.set_defaults(fn=cmd_move)

    p = sub.add_parser("show", help="print one task")
    p.add_argument("id")
    p.set_defaults(fn=cmd_show)

    p = sub.add_parser("person", help="open tasks between you and someone")
    p.add_argument("name", help="firstname-lastname (best), or a first name only one person has")
    p.add_argument("--workspace", help="only this workspace's lists (prep never mixes workspaces)")
    p.set_defaults(fn=cmd_person)

    p = sub.add_parser("week", help="done / added / re-dated / changed in a window")
    p.add_argument("--since", help="date or expression (today, mon, -7d, 2026-12-07); default 7 days")
    p.add_argument("--to", help=TARGET_HELP)
    p.add_argument("--workspace", help="every list in this workspace")
    p.set_defaults(fn=cmd_week)

    p = sub.add_parser("milestones", help="milestones with task counts")
    p.add_argument("--to", help="a project")
    p.add_argument("--workspace", help="active projects in this workspace")
    p.set_defaults(fn=cmd_milestones)

    p = sub.add_parser("projects", help="workspaces and projects, each project with its goal")
    p.add_argument("--all", action="store_true", help="include archived projects and workspaces")
    p.set_defaults(fn=cmd_projects)

    p = sub.add_parser("key", help="suggest a free task-ID key")
    p.add_argument("name", nargs="+")
    p.set_defaults(fn=cmd_key)

    p = sub.add_parser("date", help="resolve a date expression (as --due would)")
    p.add_argument("expr", nargs="+")
    p.set_defaults(fn=cmd_date)

    p = sub.add_parser("lint", help="check every task line")
    p.add_argument("--fix", action="store_true")
    p.set_defaults(fn=cmd_lint)

    p = sub.add_parser("archive", help="move old closed tasks to _archive/")
    p.add_argument("--days", type=int, default=30)
    p.set_defaults(fn=cmd_archive)
    return ap


def main(argv=None) -> int:
    for stream in (sys.stdout, sys.stderr):  # a stray non-UTF-8 byte never crashes a print
        with contextlib.suppress(Exception):
            stream.reconfigure(errors="replace")
    ap = build_parser()
    args = ap.parse_args(argv)
    if not getattr(args, "fn", None):
        ap.print_help()
        return 0
    del ASSIGNED[:]
    try:
        rc = args.fn(args)
    except UserError as e:
        print(f"tasks.py: {e}", file=sys.stderr)
        rc = 2
    except OSError as e:
        print(f"tasks.py: {e.strerror or e}" + (f": {e.filename}" if e.filename else ""), file=sys.stderr)
        rc = 2
    except Exception as e:  # never a bare traceback in the middle of a session
        print(f"tasks.py: internal error: {e!r}", file=sys.stderr)
        rc = 1
    for tid, title, label in ASSIGNED:
        print(f"assigned {tid} to a task that had no ID: {title[:60]}  · {label}")
    del ASSIGNED[:]
    return rc


# ── self-test ───────────────────────────────────────────────────────────────

def self_test() -> int:
    import io
    import shutil
    import subprocess
    global REPO
    real = REPO
    REPO = Path(tempfile.mkdtemp(prefix="marty-tasks-test-")).resolve()
    os.environ["MARTY_TODAY"] = "2026-12-14"  # a Monday
    _SETTINGS_CACHE.clear()
    passed = failed = 0

    def check(name, got, want):
        nonlocal passed, failed
        ok = got == want
        passed += ok
        failed += not ok
        print(f"{'PASS' if ok else 'FAIL'}  {name}" + ("" if ok else f"\n      got  {got!r}\n      want {want!r}"))

    def run(*argv):
        buf, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(buf), contextlib.redirect_stderr(err):
            rc = main(list(argv))
        return rc, buf.getvalue() + err.getvalue()

    def read(p):
        return Path(p).read_text(encoding="utf-8")

    try:
        ws = REPO / "workspaces" / "acme"
        proj = ws / "projects" / "website-refresh"
        proj.mkdir(parents=True)
        (REPO / "me").mkdir()
        (REPO / "me" / "settings.md").write_text("- name: Kim Park\n- task_default_priority: P2\n- stale_days: 14\n",
                                                 encoding="utf-8")
        (ws / "workspace.md").write_text("# Workspace: Acme\n\n- key: ACME\n", encoding="utf-8")
        (proj / "project.md").write_text(
            "# Project: Website Refresh\n\n- status: active   # active | paused | done\n"
            "- health: at risk\n- key: WEB\n\n## Goal\n\nRelaunch the site before the January campaign.\n\n"
            "## Milestones\n\n| ID | Milestone | Target | Status |\n"
            "|----|-----------|--------|--------|\n| M1 | Design signed off | 2026-12-10 | in progress |\n"
            "| M2 | Beta | 2027-01-15 | planned |\n", encoding="utf-8")

        # ── dates
        check("date fri from Monday", parse_date("fri").isoformat(), "2026-12-18")
        check("date mon from Monday is next week", parse_date("monday").isoformat(), "2026-12-21")
        check("date next-wed", parse_date("next-wed").isoformat(), "2026-12-23")
        check("date thursday / thurs", (parse_date("thursday").isoformat(), parse_date("thurs").isoformat()),
              ("2026-12-17", "2026-12-17"))
        check("date eow", parse_date("eow").isoformat(), "2026-12-18")
        check("date +2w", parse_date("+2w").isoformat(), "2026-12-28")
        check("date 01-05 rolls to next year", parse_date("01-05").isoformat(), "2027-01-05")
        check("date 12-10 stays this year", parse_date("12-10").isoformat(), "2026-12-10")
        check("date eom", parse_date("eom").isoformat(), "2026-12-31")
        check("date yesterday", parse_date("yesterday").isoformat(), "2026-12-13")
        check("date garbage", parse_date("someday"), None)
        check("weekday look-alikes are not weekdays",
              [parse_date(x) for x in ("monkey", "monthly", "next-month", "sunset", "fritz", "month")], [None] * 6)
        check("huge offsets don't crash", (parse_date("+99999999w"), parse_date("3000000d")), (None, None))
        check("due MM-DD never lands months back",
              parse_date("01-05", dt.date(2026, 7, 1), prefer="future").isoformat(), "2027-01-05")
        check("due MM-DD a few days back is kept",
              parse_date("12-30", dt.date(2026, 12, 31), prefer="future").isoformat(), "2026-12-30")
        check("due 02-29 looks ahead to a leap year", parse_date("02-29", prefer="future").isoformat(), "2028-02-29")
        check("only YYYY-MM-DD is a date on every Python", (iso("20261215"), iso("2026-W53-1"),
              split_body("Fix X due:20261215")[2]), (None, None, {}))
        check("derive_key: digit-first slug gets a usable key", derive_key("2027-roadmap"), "ROAD")
        check("derive_key: usable keys unchanged", [derive_key(x) for x in ("web-app", "website", "q4-plan", "web-2027")],
              ["WA", "WEBS", "QP", "W2"])

        # ── add, batch, validation
        rc, out = run("add", "--to", "website-refresh", "Send", "pricing", "deck", "to", "Dana",
                      "--due", "fri", "--pri", "p1", "--for", "Dana")
        check("add rc", rc, 0)
        check("add line", out.split("  ·")[0],
              "- [ ] WEB-1 Send pricing deck to Dana pri:P1 due:2026-12-18 for:Dana added:2026-12-14")
        rc, out = run("add", "--to", "acme/", "Book", "offsite", "--owner", "me", "--pri", "P2")
        check("workspace add drops defaults", out.split("  ·")[0], "- [ ] ACME-1 Book offsite added:2026-12-14")
        rc, out = run("add", "Expense report")  # single workspace: target optional
        check("single workspace default target", out.split("  ·")[0], "- [ ] ACME-2 Expense report added:2026-12-14")
        rc, out = run("add", "--to", "nowhere", "x")
        check("unknown target fails", rc, 2)
        rc, out = run("add", "--to", "website-refresh", "Bad", "date", "--due", "someday")
        check("bad due fails", rc, 2)
        rc, out = run("add", "--to", "website-refresh", "Escalate", "to", "owner:Sam")
        check("a title ending in a field token is refused", (rc, "would read back as a field" in out), (2, True))
        rc, out = run("add", "--to", "website-refresh", "Fix", "status:500", "error", "--dry-run")
        check("an invalid field token stays in the title", "Fix status:500 error added:" in out, True)

        batch = json.dumps([
            {"to": "website-refresh", "title": "Approve logo", "owner": "Sam", "status": "waiting"},
            {"to": "website-refresh", "title": "Dana's homepage copy", "due": "2026-12-01", "note": "EU numbers split out"},
        ])
        rc, out = run("add-batch", "--json", batch)
        check("batch rc", rc, 0)
        check("batch ids", [l.split()[3] for l in out.strip().splitlines()], ["WEB-2", "WEB-3"])
        bf = REPO / "workspaces" / ".batch.json"
        bf.write_text(json.dumps([{"to": "acme/", "title": "Batch from file"}]), encoding="utf-8")
        rc, out = run("add-batch", "--file", str(bf))
        check("batch --file adds and consumes .batch file", ("ACME-" in out, bf.exists()), (True, False))
        rc, out = run("add-batch", "--json", json.dumps([{"to": "website-refresh", "title": "ok"},
                                                         {"to": "website-refresh", "title": "bad", "due": "never"}]))
        check("batch validates before writing", (rc, "WEB-4" in read(proj / "tasks.md")), (2, False))
        before = read(proj / "tasks.md")
        rc, out = run("add-batch", "--json", json.dumps([{"to": "website-refresh", "title": "Batch A"},
                                                         {"to": "website-refresh", "title": "   "}]))
        check("batch: a blank title later in the batch writes nothing", (rc, read(proj / "tasks.md") == before), (2, True))
        rc, out = run("add-batch", "--json", json.dumps([{"to": "website-refresh", "title": 42}]))
        check("batch: a non-text title is refused cleanly", (rc, "needs a title" in out), (2, True))
        rc, out = run("add-batch", "--json", json.dumps([{"to": "website-refresh", "title": "x", "note": ["a"]}]))
        check("batch: a non-text note is refused cleanly", (rc, "must be text" in out), (2, True))

        # ── set: re-dating counts only when the date moves later
        rc, out = run("set", "WEB-1", "due=mon")
        check("re-date later counts moved", ("moved:1" in out, "due:2026-12-21" in out,
                                             "(later; re-dated 1x)" in out), (True, True, True))
        rc, out = run("set", "WEB-1", "due=next-tue")
        check("second later re-date", "moved:2" in out, True)
        rc, out = run("set", "WEB-1", "due=2026-12-16")
        check("re-date earlier doesn't count", ("moved:2" in out, "earlier; not a slip" in out), (True, True))
        check("a due change leaves a dated note", "- 2026-12-14: due 2026-12-22 → 2026-12-16 (earlier)"
              in read(proj / "tasks.md"), True)
        rc, out = run("set", "WEB-1", "pri=none", "status=doing")
        check("clear pri + status", ("pri:" not in out, "status:doing" in out), (True, True))
        rc, out = run("set", "WEB-1", "added=2020-01-01")
        check("system fields not settable", rc, 2)
        rc, out = run("set", "WEB-1", "for=Dana\n## Done\n- [ ] EVIL-1 injected")
        check("a newline in a field value can't break the file",
              ("EVIL-1" not in [t.id for t in TaskFile(resolve_target("website-refresh")).tasks],
               "\n## Done\n- [ ] EVIL" not in read(proj / "tasks.md")), (True, True))
        run("set", "WEB-1", "for=Dana")
        rc, out = run("set", "WEB-1", "title=Send deck owner:Sam")
        check("set title= refuses a trailing field token", rc, 2)

        # ── done / drop / reopen / note
        rc, out = run("done", "web-3")
        check("done lowercase id", "- [x] WEB-3" in out and "done:2026-12-14" in out, True)
        text = read(proj / "tasks.md")
        check("done moved under ## Done with its note",
              text.index("## Done") < text.index("WEB-3") < text.index("EU numbers"), True)
        check("blank line after ## Done", "## Done\n\n- [x] WEB-3" in text, True)
        rc, out = run("done", "WEB-2", "--date", "someday")
        check("done --date garbage is a clean error", (rc, "can't read --date" in out), (2, True))
        rc, out = run("drop", "ACME-2", "--reason", "not needed\n## Done\n- [ ] FAKE-1 injected")
        check("drop", "status:dropped" in out, True)
        check("a newline in a drop reason stays on one line", "FAKE-1" in [t.id for t in TaskFile(resolve_target("acme/")).tasks], False)
        rc, out = run("reopen", "ACME-2")
        check("reopen", out.startswith("- [ ] ACME-2"), True)
        rc, out = run("note", "WEB-2", "chased", "Sam", "in", "Slack")
        check("note", "noted on WEB-2" in out, True)
        rc, out = run("note", "WEB-2", "line one\n## Done\n- [ ] FAKE-2 injected task")
        tf = TaskFile(resolve_target("website-refresh"))
        check("a multi-line note becomes one note line", ("FAKE-2" in [t.id for t in tf.tasks],
              any(l.strip() == "- 2026-12-14: line one ## Done - [ ] FAKE-2 injected task" for l in tf.lines)), (False, True))

        # ── move: copy first, retire the old ID with a tombstone
        rc, out = run("move", "ACME-1", "--to", "website-refresh")
        check("move renumbers", out.startswith("ACME-1 -> - [ ] WEB-4 Book offsite"), True)
        check("move notes origin", "moved from ACME-1" in read(proj / "tasks.md"), True)
        wtext = read(ws / "tasks.md")
        check("move leaves a tombstone under ## Done", wtext.index("## Done") < wtext.index("- moved ACME-1 → WEB-4 (2026-12-14)"), True)
        run("add", "--to", "acme/", "Newest", "task")  # ACME-4, the highest number on the list
        rc, out = run("move", "ACME-4", "--to", "website-refresh")
        check("moving the newest task", out.startswith("ACME-4 -> - [ ] WEB-5 Newest task"), True)
        rc, out = run("add", "--to", "acme/", "Brand", "new", "task")
        check("a moved-out ID is never handed out again", out.split()[3], "ACME-5")
        rc, out = run("show", "ACME-1")
        check("show follows a moved ID", (rc, "WEB-4 Book offsite" in out, "it's WEB-4 now" in out), (0, True, True))
        run("done", "ACME-5")
        rc, out = run("move", "ACME-5", "--to", "website-refresh")
        check("moving a closed task is refused", (rc, "is closed" in out), (2, True))
        run("add", "--to", "acme/", "Precious", "task", "--note", "context that matters")  # ACME-6
        pdir = REPO / "workspaces" / "beta" / "projects" / "p"
        pdir.mkdir(parents=True)
        (REPO / "workspaces" / "beta" / "workspace.md").write_text("# Workspace: Beta\n\n- key: BET\n", encoding="utf-8")
        (pdir / "project.md").write_text("# Project: P\n\n- key: PP\n", encoding="utf-8")
        if os.name == "posix" and os.geteuid() != 0:
            os.chmod(str(pdir), 0o555)
            try:
                rc, out = run("move", "ACME-6", "--to", "beta/p")
            finally:
                os.chmod(str(pdir), 0o755)
            check("move to an unwritable list keeps the task where it was",
                  (rc, "ACME-6 Precious task" in read(ws / "tasks.md"), "context that matters" in read(ws / "tasks.md")),
                  (2, True, True))
        else:
            check("move to an unwritable list keeps the task where it was (skipped as root)", True, True)

        # ── people
        (proj / "workstreams").mkdir()
        (proj / "workstreams" / "pricing.md").write_text(
            "# Pricing\n- **Open:** send deck — Dana\n- ~~**Open:** old~~ done\n- **Pending (Sam):** sign-off\n"
            "- ~~Kickoff held~~ — **Open (Dana):** book the venue\n",
            encoding="utf-8")
        rc, out = run("person", "dana")
        check("person owed", "WEB-1 Send pricing deck to Dana" in out, True)
        rc, out = run("person", "sam")
        check("person owns", "They own (1)" in out, True)
        rc, out = run("list", "--owner", "others")
        check("list others", [l.split()[0] for l in out.strip().splitlines()], ["WEB-2"])
        rc, out = run("list", "--json")
        rows = {r["id"]: r for r in json.loads(out)}
        check("json gives the due day label", rows["WEB-1"].get("due_day"), short(iso(rows["WEB-1"]["due"])))
        check("json gives idle days", all(isinstance(r["idle_days"], int) for r in rows.values()), True)
        undated = [r for r in rows.values() if "due" not in r]
        check("json undated has no due_day", bool(undated) and all("due_day" not in r for r in undated), True)
        rc, out = run("list", "--workspace", "acme")
        check("list --workspace spans projects and its own list",
              {l.split()[0].split("-")[0] for l in out.strip().splitlines()}, {"WEB", "ACME"})
        rc, out = run("list", "--workspace", "nope")
        check("unknown workspace fails", rc, 2)

        # ── brief
        rc, out = run("brief")
        check("brief rc", rc, 0)
        check("brief counts live markers, even on partly struck lines", "3 old action markers in workstreams/" in out, True)
        check("brief names project + health", "Website Refresh [WEB] · at risk" in out, True)
        check("brief late milestone", "next M1 Design signed off (2026-12-10) LATE" in out, True)
        check("brief waiting on Sam", "Sam: WEB-2 Approve logo" in out, True)
        check("brief signals re-dated", "WEB-1 re-dated 2x" in out, True)
        check("brief you owe", "You owe: Dana (1)" in out, True)

        # ── D2(b): a task line with no ID gets one from the brief (and from any other write)
        tfile = proj / "tasks.md"
        tfile.write_text(read(tfile).replace("## Open\n", "## Open\n\n- [ ] Call the vendor added:2026-12-14 src:memory-pass\n", 1),
                         encoding="utf-8")
        rc, out = run("brief")
        check("brief gives an ID to a task line that had none",
              ("New task IDs: WEB-6 Call the vendor (acme/website-refresh)" in out, "- [ ] WEB-6 Call the vendor" in read(tfile)),
              (True, True))
        check("brief prints no 'None' for an id", " None " in out, False)
        wsf = ws / "tasks.md"
        wsf.write_text(read(wsf).replace("## Open\n", "## Open\n\n- [ ] Renew the lease\n", 1), encoding="utf-8")
        rc, out = run("note", "ACME-3", "asked")
        check("any other write gives IDs too", ("assigned ACME-7 to a task that had no ID: Renew the lease" in out,
                                                "- [ ] ACME-7 Renew the lease" in read(wsf)), (True, True))
        check("a task without an ID shows as (no id)",
              Task(TaskFile(resolve_target("acme/")), 0, 0, "", False, None, "x", {}, "open").summary(), "(no id) x")

        # ── week, milestones, key, projects
        rc, out = run("week")
        check("week shows done", "done (1): WEB-3" in out, True)
        rc, out = run("milestones")
        check("milestones late", "M1 Design signed off · 2026-12-10 · in progress · LATE 4d" in out, True)
        rc, out = run("key", "Website", "Refresh")
        check("key avoids taken WEB", out.strip(), "WR")
        rc, out = run("projects")
        check("projects lists", "acme/website-refresh  [WEB]" in out, True)
        check("projects prints the goal", "goal: Relaunch the site before the January campaign." in out, True)
        check("projects flags a late next milestone", "next M1 Design signed off 2026-12-10 LATE" in out, True)

        # ── lint: hand-written lines, near misses, BOM, duplicates, missing ## Open
        tf_text = read(tfile)
        tfile.write_text(tf_text.replace("## Open\n", "## Open\n\n- [ ] Write case study due:fri\n- [x] WEB-9 Old thing\n"
                                         "- [] Call Sam about contract\n-[ ] Book flights\n1. [ ] Numbered one\n", 1),
                         encoding="utf-8")
        rc, out = run("lint")
        check("lint finds problems", (rc, "task without an ID" in out, "closed task outside ## Done" in out), (1, True, True))
        check("lint reports near-miss task lines", out.count("looks like a task but won't parse"), 3)
        rc, out = run("lint", "--fix")
        check("lint --fix", ("assigned WEB-10" in out, "due:fri -> 2026-12-18" in out, "WEB-9: moved to ## Done" in out),
              (True, True, True))
        titles = [t.title for t in TaskFile(resolve_target("website-refresh")).tasks]
        check("lint --fix rewrites near-miss lines as tasks",
              all(x in titles for x in ("Call Sam about contract", "Book flights", "Numbered one")), True)
        rc, out = run("lint")
        check("lint clean after fix", (rc, out.strip()), (0, "ok: every task line parses"))

        solo = REPO / "workspaces" / "solo"
        solo.mkdir()
        (solo / "workspace.md").write_text("# Workspace: Solo\n\n- key: SOL\n", encoding="utf-8")
        (solo / "tasks.md").write_text("# Solo — Tasks\n\n## To do\n\n- [ ] SOL-1 Keep me added:2026-12-01\n\n## Done\n\n"
                                       "- [x] Hand-closed thing done:2026-12-10\n- [x] SOL-2 Old done:2026-12-09\n",
                                       encoding="utf-8")
        rc, out = run("lint", "--fix")
        stext = read(solo / "tasks.md")
        check("lint --fix without ## Open keeps ## Done and doesn't duplicate",
              (stext.count("Hand-closed thing"), "## Done" in stext, "## Open" in stext, "None" in out), (1, True, True, False))
        rc, out = run("lint", "--fix")
        check("lint --fix is a no-op the second time", "Hand-closed" in out, False)
        (solo / "tasks.md").write_text(read(solo / "tasks.md") + "- [ ] SOL-1 A second copy added:2026-12-12\n"
                                       "- [ ] Dropped by hand status:dropped\n", encoding="utf-8")
        rc, out = run("lint")
        check("lint flags duplicate IDs and an open task with status:dropped",
              ("duplicate ID SOL-1" in out, "status:dropped is hidden" in out), (True, True))
        rc, out = run("lint", "--fix")
        ids = [t.id for t in TaskFile(resolve_target("solo/")).tasks]
        check("lint --fix renumbers the later duplicate", (ids.count("SOL-1"), "renumbered: was a second SOL-1" in read(solo / "tasks.md")),
              (1, True))
        (solo / "tasks.md").write_text("﻿- [ ] SOL-70 BOM on first line added:2026-12-01\n## Open\n", encoding="utf-8")
        check("a BOM doesn't hide the first task", [t.id for t in TaskFile(resolve_target("solo/")).tasks], ["SOL-70"])

        # ── file hygiene: encoding, mode, CRLF, symlink, concurrent writers
        raw = (solo / "tasks.md")
        raw.write_bytes(b"# Solo\n\n## Open\n\n- [ ] SOL-71 Caf\xe9 meeting added:2026-12-01\n- [ ] SOL-72 Other added:2026-12-01\n\n## Done\n")
        rc, out = run("list", "--to", "solo/")
        check("a non-UTF-8 byte is a warning naming the file, not a crash",
              (rc, "workspaces/solo/tasks.md line 5" in out, "SOL-72 Other" in out), (0, True, True))
        rc, out = run("done", "SOL-72")
        check("a write keeps the non-UTF-8 bytes exactly", (rc, b"Caf\xe9 meeting" in raw.read_bytes()), (0, True))
        raw.write_text("# Solo\r\n\r\n## Open\r\n\r\n- [ ] SOL-73 Windows line added:2026-12-01\r\n\r\n## Done\r\n", encoding="utf-8")
        os.chmod(str(raw), 0o644)
        run("add", "--to", "solo/", "Another")
        check("CRLF and the file mode survive a write",
              (raw.read_bytes().count(b"\r\n") == raw.read_bytes().count(b"\n"), oct(stat.S_IMODE(raw.stat().st_mode))),
              (True, "0o644"))
        real_file = REPO / "elsewhere-tasks.md"
        real_file.write_text("## Open\n\n## Done\n", encoding="utf-8")
        raw.unlink()
        raw.symlink_to(real_file)
        run("add", "--to", "solo/", "Through", "a", "link")
        check("a symlinked tasks.md stays a symlink", (raw.is_symlink(), "Through a link" in read(real_file)), (True, True))
        tfx = TaskFile(resolve_target("solo/"))
        real_file.write_text(read(real_file) + "- [ ] SOL-99 Written meanwhile\n", encoding="utf-8")
        tfx.lines.append("- [ ] stale write")
        try:
            tfx.save()
            got = "saved"
        except Changed:
            got = "Changed"
        check("a write notices a file changed since it was read", got, "Changed")

        tools = REPO / "tools"
        tools.mkdir()
        shutil.copy(__file__, str(tools / "tasks.py"))
        env = dict(os.environ, MARTY_TODAY="2026-12-14")
        procs = [subprocess.Popen([sys.executable, str(tools / "tasks.py"), "add", "--to", "acme/", f"Parallel {i}"],
                                  stdout=subprocess.PIPE, stderr=subprocess.PIPE, env=env) for i in range(8)]
        outs = [p.communicate()[0].decode() for p in procs]
        ids = [t.id for t in TaskFile(resolve_target("acme/")).tasks if t.title.startswith("Parallel")]
        check("8 parallel adds: 8 tasks, 8 different IDs (locked writes)",
              (len(ids), len(set(ids)), sorted(o.split()[3] for o in outs) == sorted(ids)), (8, 8, True))

        # ── keys and IDs across archives
        arch = REPO / "workspaces" / "_archive"
        arch.mkdir()
        old = arch / "northwind"
        (old / "projects" / "ops").mkdir(parents=True)
        (old / "workspace.md").write_text("# Workspace: Northwind\n\n- key: NOR\n", encoding="utf-8")
        (old / "projects" / "ops" / "project.md").write_text("# Project: Ops\n\n- key: OPS\n", encoding="utf-8")
        (old / "projects" / "ops" / "tasks.md").write_text("## Open\n\n- [ ] WEB-40 Cited elsewhere\n", encoding="utf-8")
        rc, out = run("key", "Northwind")
        check("an archived workspace's key stays taken", out.strip() != "NOR", True)
        rc, out = run("add", "--to", "website-refresh", "After", "an", "archived", "mention")
        check("IDs continue past numbers in archived workspaces", out.split()[3], "WEB-41")
        rc, out = run("projects", "--all")
        check("projects --all shows an archived workspace", "workspace northwind/ (archived)" in out, True)

        # ── brief caps and signals
        beta = REPO / "workspaces" / "beta"
        bp = beta / "projects" / "p"
        lines = ["## Open", ""] + [f"- [ ] PP-{i} Late P3 thing {i} pri:P3 due:2026-11-0{i} added:2026-11-01" for i in range(1, 8)] \
            + ["- [ ] PP-8 Late P1 thing pri:P1 due:2026-12-11 added:2026-11-01",
               "- [ ] PP-9 Late P0 thing pri:P0 due:2026-12-12 added:2026-11-01",
               "- [ ] PP-10 Another P0 pri:P0 added:2026-11-01", "- [ ] PP-11 Third P0 pri:P0 added:2026-11-01",
               "- [ ] PP-12 Bob's call due:2026-12-16 owner:Bob added:2026-12-01",
               "- [ ] PP-13 Slipping one due:2026-12-30 moved:3 added:2026-11-01", "", "## Done", ""]
        (bp / "tasks.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
        (bp / "decisions.md").write_text("# D\n\n## Active\n\n### Pricing model (2026-11-01)\n**Deferred (2026-11-15):** x\n"
                                         "**Deferred (2026-12-01):** y\n\n### Fine one (2026-11-02)\n**Deferred:** once\n\n"
                                         "## Resolved\n", encoding="utf-8")
        rc, out = run("brief", "--workspace", "beta")
        over = next(l for l in out.splitlines() if l.strip().startswith("overdue"))
        check("brief shows every overdue P0/P1 first, then caps the rest",
              (over.index("PP-9") < over.index("PP-8") < over.index("PP-1 "), "+2 more" in over), (True, True))
        sig = next(l for l in out.splitlines() if l.startswith("Signals:"))
        check("aggregate signals come before per-task ones", sig.index("3 P0s open") < sig.index("re-dated"), True)
        check("brief flags a decision deferred twice", "p: decision 'Pricing model' deferred 2x" in sig
              and "Fine one" not in sig, True)
        check("due-soon rows name the owner when it isn't you", "PP-12 Bob's call (Wed 12-16, owner Bob)" in out, True)
        (bp / "project.md").write_text("# Project: P\n\n- key: PP\n- status: paused\n", encoding="utf-8")
        rc, out = run("brief", "--workspace", "beta")
        check("a paused project still shows what's overdue", "paused: p (9 overdue)" in out, True)
        (bp / "project.md").write_text("# Project: P\n\n- key: PP\n\n## Milestones\n\n| ID | Milestone | Target | Status |\n"
                                       "|---|---|---|---|\n| M1 | Ship | 2026-12-20 | planned |\n", encoding="utf-8")
        done_lines = "\n".join(f"- [x] PP-{20 + i} Busy {i} done:2026-12-1{i}" for i in range(3))
        (bp / "tasks.md").write_text(read(bp / "tasks.md").replace("## Done\n", "## Done\n\n" + done_lines + "\n"), encoding="utf-8")
        rc, out = run("brief", "--workspace", "beta")
        check("brief flags busywork while the next milestone doesn't move", "p: 3 done in 14d, none for M1 (due Sun 12-20)" in out, True)

        # ── person scoping (D8)
        for w, k in (("north", "NO"), ("south", "SO")):
            (REPO / "workspaces" / w / "people").mkdir(parents=True)
            (REPO / "workspaces" / w / "workspace.md").write_text(f"# Workspace: {w}\n\n- key: {k}\n", encoding="utf-8")
        (REPO / "workspaces" / "north" / "people" / "dana-reyes.md").write_text("# Dana Reyes\n", encoding="utf-8")
        (REPO / "workspaces" / "north" / "people" / "dana-smith.md").write_text("# Dana Smith\n", encoding="utf-8")
        (REPO / "workspaces" / "north" / "tasks.md").write_text(
            "## Open\n\n- [ ] NO-1 Send Dana R the deck for:dana-reyes\n- [ ] NO-2 Dana S review owner:dana-smith\n\n## Done\n",
            encoding="utf-8")
        (REPO / "workspaces" / "south" / "tasks.md").write_text(
            "## Open\n\n- [ ] SO-1 Confidential layoffs memo for:Dana\n\n## Done\n", encoding="utf-8")
        rc, out = run("person", "dana", "--workspace", "north")
        check("person: a first name two people share lists them", (rc, "dana-reyes, dana-smith" in out), (2, True))
        rc, out = run("person", "dana-reyes", "--workspace", "north")
        check("person --workspace never mixes workspaces", ("NO-1" in out, "SO-1" in out, "NO-2" in out), (True, False, False))
        rc, out = run("person", "Dana", "--workspace", "south")
        check("person: a unique first name works within its workspace", ("SO-1" in out, "NO-1" in out), (True, False))
        (REPO / "workspaces" / "south" / "people" / "dana-cruz.md").write_text("# Dana Cruz\n", encoding="utf-8")
        (REPO / "workspaces" / "south" / "tasks.md").write_text(read(REPO / "workspaces" / "south" / "tasks.md").replace(
            "## Done", "- [ ] SO-2 Second note for:dana-cruz\n\n## Done"), encoding="utf-8")
        rc, out = run("brief", "--workspace", "south")
        check("brief: one person written two ways is owed once", "You owe: dana-cruz (2)" in out, True)
        rc, out = run("brief", "--workspace", "north")
        check("brief: one spelling stays as written", "You owe: dana-reyes (1)" in out, True)
        check("owner set to your own full name counts as yours",
              Task(TaskFile(resolve_target("solo/")), 0, 0, "", False, "X-1", "x", {"owner": "Kim-Park"}, "open").mine, True)
        (REPO / "workspaces" / "north" / "projects" / "web").mkdir(parents=True)
        (REPO / "workspaces" / "south" / "projects" / "web").mkdir(parents=True)
        for w in ("north", "south"):
            (REPO / "workspaces" / w / "projects" / "web" / "project.md").write_text("# Project: Web\n", encoding="utf-8")
        rc, out = run("add", "--to", "web", "Ambiguous")
        check("same-slug projects in two workspaces: use ws/web", (rc, "use ws/web" in out), (2, True))

        # ── archive
        fresh = REPO / "workspaces" / "fresh"
        fresh.mkdir()
        (fresh / "workspace.md").write_text("# Workspace: Fresh\n\n- key: FR\n", encoding="utf-8")
        run("add", "--to", "fresh/", "Only", "task")
        run("move", "FR-1", "--to", "acme/")
        os.environ["MARTY_TODAY"] = "2027-02-01"
        rc, out = run("archive", "--days", "30")
        check("archive", "archived" in out and (proj / "_archive" / "tasks-done.md").exists(), True)
        check("archive takes old tombstones along", ("moved ACME-1" in read(ws / "_archive" / "tasks-done.md"),
                                                     "moved ACME-1" in read(ws / "tasks.md"),
                                                     "moved FR-1" in read(fresh / "_archive" / "tasks-done.md")),
              (True, False, True))
        rc, out = run("archive", "--days", "30")
        check("archive twice is a no-op", out.strip(), "nothing closed before 2027-01-02")
        rc, out = run("add", "--to", "website-refresh", "After", "archive")
        check("ids continue past archive", out.split()[3], "WEB-42")
        rc, out = run("add", "--to", "fresh/", "After", "the", "tombstone", "was", "archived")
        check("an archived tombstone still retires its ID", out.split()[3], "FR-2")
        run("set", "WEB-2", "status=blocked")
        rc, out = run("week", "--since", "today")
        check("week --since today: a status change is in the changed bucket",
              ("Window 2027-02-01 → 2027-02-01" in out, "changed (1): WEB-2 Approve logo (owner Sam, blocked)" in out),
              (True, True))

        # ── team workspaces: a file per person, plain IDs, and anyone changes anything (an older team.md here)
        os.environ["MARTY_TODAY"] = "2026-12-14"
        crew = REPO / "workspaces" / "crew"
        pil = crew / "projects" / "pilot"
        (pil / "tasks").mkdir(parents=True)
        (pil / "_archive").mkdir()
        (crew / "workspace.md").write_text("# Workspace: Crew\n\n- key: CRW\n", encoding="utf-8")
        (crew / "team.md").write_text("# Team\n\n## Members\n\n- kim: Kim Park (K)\n- jo: Jo Lee (J)\n"
                                      "- al: Al Diaz (A)\n", encoding="utf-8")
        (pil / "project.md").write_text("# Project: Pilot\n\n- status: active\n- lead: kim\n- key: PIL\n\n"
                                        "## Goal\n\nShip it.\n", encoding="utf-8")
        (pil / "_archive" / "tasks-done.md").write_text("- [x] PIL-7 From before the team done:2026-11-01\n",
                                                        encoding="utf-8")
        jo_md = pil / "tasks" / "jo.md"
        jo_md.write_text("# Pilot — Tasks (Jo Lee)\n\n## Open\n\n"
                         "- [ ] PIL-J1 Draft the price due:2026-12-16 added:2026-12-10\n"
                         "- [ ] PIL-J2 Send the contract for:kim added:2026-12-10\n"
                         "- [ ] PIL-J3 Check the numbers owner:Kim status:doing added:2026-12-10\n"
                         "- [ ] Jo's line with no ID yet added:2026-12-12\n\n## Done\n", encoding="utf-8")
        jo_before = read(jo_md)
        rc, out = run("add", "--to", "pilot", "Kim's", "first")
        check("team: a new task goes in your own file, numbered past every older ID (plain or lettered)",
              (rc, out.split()[3], "PIL-8" in read(pil / "tasks" / "kim.md")), (0, "PIL-8", True))
        rc, out = run("add", "--to", "pilot", "Review", "Jo's", "draft", "--owner", "Jo", "--for", "Al Diaz")
        check("team: owner and for name a member by handle", "owner:jo for:al" in out, True)
        rc, out = run("add", "--to", "pilot", "Mine", "again", "--owner", "Kim Park")
        check("team: you as owner in your own file is left blank", ("PIL-10" in out, "owner:" in out), (True, False))
        rc, out = run("add", "--to", "crew/", "Workspace", "one")
        check("team: the workspace's own list is per person too",
              (out.split()[3], (crew / "tasks" / "kim.md").exists(), (crew / "tasks.md").exists()),
              ("CRW-1", True, False))
        rc, out = run("list", "--owner", "me", "--workspace", "crew")
        check("team: your tasks, wherever they sit",
              [x in out for x in ("PIL-J3", "PIL-8", "PIL-10", "CRW-1", "PIL-J1", "PIL-J2")],
              [True, True, True, True, False, False])
        rc, out = run("list", "--owner", "jo", "--workspace", "crew")
        check("team: a teammate's tasks, including ones you captured for them",
              [x in out for x in ("PIL-J1", "PIL-J2", "PIL-9", "PIL-J3")], [True, True, True, False])
        rc, out = run("brief", "--workspace", "crew")
        check("team brief: your view, then one line per teammate, and Jo's ID-less line left for Jo",
              ("doing     PIL-J3" in out, "jo: PIL-9" in out, "jo: PIL-J2" in out, "PIL-J1" in out,
               "Jo Lee: 4 open · last update" in out, "Al Diaz: 0 open · nothing filed yet" in out,
               read(jo_md) == jo_before),
              (True, True, True, False, True, True, True))
        rc, out = run("done", "PIL-J3")
        lines = read(jo_md).splitlines()
        tick = next(i for i, l in enumerate(lines) if "PIL-J3" in l)
        check("team: you can tick your own task in a teammate's file, in place (one changed line)",
              (rc, lines[tick].startswith("- [x] PIL-J3"), tick < lines.index("## Done"),
               len(lines) == len(jo_before.splitlines())), (0, True, True, True))
        rc, out = run("set", "PIL-J1", "due=2026-12-31")
        check("team: anyone may change a teammate's own task, in place",
              (rc, any(l.startswith("- [ ] PIL-J1") and "due:2026-12-31" in l for l in read(jo_md).splitlines())),
              (0, True))
        rc, out = run("note", "PIL-J2", "chasing")
        check("team: and note one that's for you", (rc, "chasing" in read(jo_md)), (0, True))
        before = read(jo_md).splitlines()
        rc, out = run("reopen", "PIL-J3")
        lines = read(jo_md).splitlines()
        check("team: reopening in a teammate's file stays in place too",
              (rc, any(l.startswith("- [ ] PIL-J3") for l in lines), len(lines) == len(before)),
              (0, True, True))
        rc, out = run("move", "PIL-8", "--to", "crew/")
        check("team: moving within your own files", (rc, "CRW-2" in out,
                                                     "moved PIL-8 → CRW-2" in read(pil / "tasks" / "kim.md")),
              (0, True, True))
        jo_md.write_text(read(jo_md).replace("## Open\n", "## Open\n\n- [ ] PIL-J4 Book the venue added:2026-12-10\n", 1),
                         encoding="utf-8")
        rc, out = run("move", "PIL-J4", "--to", "crew/")
        crew_kim = read(crew / "tasks" / "kim.md")
        check("team: moving a teammate's task: it lands in your list with its owner, their file keeps a tombstone",
              (rc, "CRW-3" in out, "owner:jo" in next((l for l in crew_kim.splitlines() if "CRW-3" in l), ""),
               "moved PIL-J4 → CRW-3" in read(jo_md)), (0, True, True, True))
        rc, out = run("show", "PIL-9")
        check("team: show finds a task in your file", (rc, "tasks/kim.md" in out), (0, True))
        rc, out = run("lint")
        check("team: lint leaves a teammate's file to them", ("jo.md" in out, "crew" in out), (False, False))
        run("lint", "--fix")
        check("team: lint --fix never rewrites a teammate's file", read(jo_md).count("PIL-J"), 4)
        run("done", "PIL-10")
        os.environ["MARTY_TODAY"] = "2027-02-01"
        before_jo = read(jo_md)
        run("archive", "--days", "30")
        check("team: archive moves only your closed tasks, to your own archive file",
              ((pil / "_archive" / "tasks-done-kim.md").exists(), read(jo_md) == before_jo), (True, True))
        os.environ["MARTY_TODAY"] = "2026-12-14"
        (REPO / "me" / "settings.md").write_text("- name: Pat Doe\n", encoding="utf-8")
        rc, out = run("add", "--to", "pilot", "Who am I")
        check("team: a Marty whose person isn't in team.md can't write there", (rc, "doesn't list you" in out),
              (2, True))
        (REPO / "me" / "settings.md").write_text("- name: Pat Doe\n- handle: kim\n", encoding="utf-8")
        rc, out = run("add", "--to", "pilot", "Handle", "set")
        check("team: `- handle:` in settings says who you are", (rc, "Handle set" in read(pil / "tasks" / "kim.md")),
              (0, True))
        (REPO / "me" / "settings.md").write_text("- name: Kim Park\n- task_default_priority: P2\n- stale_days: 14\n",
                                                 encoding="utf-8")
        (pil / "tasks.md").write_text("# Pilot\n\n## Open\n\n- [ ] PIL-3 Old shared one\n\n## Done\n", encoding="utf-8")
        (crew / "team.md").write_text("- kim: Kim Park (K)\n- Jo Lee\n- jo-lee: Jo Lee\n", encoding="utf-8")
        rc, out = run("lint")
        check("team: lint flags a shared tasks.md and a person listed twice",
              ("a shared list in a team workspace" in out, "jo-lee is listed twice" in out), (True, True))
        rc, out = run("list", "--owner", "me", "--to", "pilot")
        check("team: an old shared list's tasks count as the lead's", "PIL-3" in out, True)
        check("a lettered ID parses", split_body("PIL-12 Title")[0], "PIL-12")
        rc, out = run("add", "--to", "pilot", "Blocked", "while", "team.md", "is", "wrong")
        check("team: a team.md problem stops every write until it's fixed", (rc, "needs fixing" in out), (2, True))
        rc, out = run("move", "PIL-3", "--to", "pilot")
        check("team: the lead moves their tasks out of an old shared list (once team.md is fixed)", rc, 2)
        (crew / "team.md").write_text("## Members\n\n- kim: Kim Park (K)\n- jo: Jo Lee (J)\n\n## Former members\n\n"
                                      "- zed: Zed Hart (Z)\n", encoding="utf-8")
        rc, out = run("move", "PIL-3", "--to", "pilot")
        check("team: the lead moves their tasks out of an old shared list",
              (rc, "moved from PIL-3" in read(pil / "tasks" / "kim.md")), (0, True))
        (pil / "tasks" / "zed.md").write_text("# Pilot — Tasks\n\n## Open\n\n- [ ] PIL-Z1 Left behind\n"
                                              "- [ ] PIL-Z2 Also left\n\n## Done\n", encoding="utf-8")
        (pil / "tasks" / "unk.md").write_text("# Pilot — Tasks\n\n## Open\n\n- [ ] PIL-U1 Unknown person's\n\n"
                                              "## Done\n", encoding="utf-8")
        rc1, _ = run("set", "PIL-Z1", "owner=jo")
        rc2, out = run("move", "PIL-Z2", "--to", "pilot")
        rc3, _ = run("done", "PIL-U1")
        check("team: a former member's files are the team's to tidy, and so is anyone else's",
              (rc1, "owner:jo" in read(pil / "tasks" / "zed.md"), rc2, "moved PIL-Z2" in read(pil / "tasks" / "zed.md"),
               rc3), (0, True, 0, True, 0))
        for bad_line, why in (("- jo: Jo Lee (j)", "doesn't read"), ("- me: Mel Ede (M)", "can't be a name"),
                              ("- al: Al Diaz (A)\n- bo: Al Moss (B)", "first name")):
            (crew / "team.md").write_text(f"## Members\n\n- kim: Kim Park (K)\n{bad_line}\n", encoding="utf-8")
            rc, out = run("lint")
            check(f"team: lint reports a team.md line that {why}", why in out, True)
        (crew / "team.md").write_text("## Members\n\n- kim: Kim Park (K)\n- jo: Jo Lee (J)\n", encoding="utf-8")
        rc, out = run("list", "--owner", "Jo Lee", "--workspace", "crew")
        rc2, out2 = run("person", "Jo Lee", "--workspace", "crew")
        check("team: a teammate is found by full name too", ("PIL-J1" in out, "They own" in out2, "PIL-J1" in out2),
              (True, True, True))
        rc, out = run("list", "--owner", "others", "--workspace", "crew")
        check("team: --owner others is what you're waiting on, not a teammate's whole list",
              ("PIL-9" in out, "PIL-J2" in out, "PIL-J1" in out), (True, True, False))
        rc, out = run("projects")
        check("team: projects shows each project's lead", "lead Kim Park" in out, True)
        run("add", "--to", "pilot", "Ours", "--owner", "Jo")
        (pil / "tasks" / "kim.md").write_text(read(pil / "tasks" / "kim.md").replace("owner:jo", "owner:Jo-Lee", 1),
                                              encoding="utf-8")
        rc, out = run("lint", "--fix")
        check("team: lint --fix writes owners as handles in your own file",
              ("owner:Jo-Lee" in read(pil / "tasks" / "kim.md"), "written as handles" in out), (False, True))
        rc, out = run("set", "PIL-J3", "due=fri")
        rc, out = run("brief", "--workspace", "crew")
        check("team brief: a task of yours in a teammate's file counts as owed to them", "Jo Lee (1)" in out, True)
        side = crew / "projects" / "side"
        (side / "tasks").mkdir(parents=True)
        (side / "project.md").write_text("# Project: Side\n\n- status: active\n- lead: jo\n- key: SID\n", encoding="utf-8")
        (side / "tasks" / "jo.md").write_text("## Open\n\n- [ ] SID-J1 Jo's alone added:2026-12-10\n\n## Done\n",
                                              encoding="utf-8")
        rc, out = run("brief", "--workspace", "crew")
        check("team brief: a teammate's project with nothing of yours is one line, not a block",
              ("Teammates' projects, nothing of yours in them: Side [SID] (Jo Lee)" in out, "Side [SID] · on track" in out),
              (True, False))
        duo = REPO / "workspaces" / "duo"
        duo.mkdir()
        (duo / "workspace.md").write_text("# Workspace: Duo\n\n- key: DUO\n", encoding="utf-8")
        (duo / "team.md").write_text("# Team\n\n## Members\n\n- Kim Park\n- Jo Lee\n- Mary-Jane O Neil\n",
                                     encoding="utf-8")
        rc, out = run("add", "--to", "duo/", "First", "one", "--owner", "Jo")
        check("team: each person is the slug of their name, and IDs are plain",
              (rc, (duo / "tasks" / "kim-park.md").exists(), "DUO-1 First one owner:jo-lee" in out,
               sorted(team_of(duo).members)), (0, True, True, ["jo-lee", "kim-park", "mary-jane-o-neil"]))
        run("add", "--to", "duo/", "A note to self", "--for", "kim-park")
        rc, out = run("brief", "--workspace", "duo")
        check("team brief: for: your own handle is you, not someone you owe", "kim-park" in out.split("You owe:")[-1]
              if "You owe:" in out else False, False)
        visa = REPO / "workspaces" / "visa"
        visa.mkdir()
        (visa / "workspace.md").write_text("# Workspace: Visa\n\n- key: VIS\n", encoding="utf-8")
        (visa / "tasks.md").write_text("# Visa\n\n## Open\n\n- [ ] US-A1 visa form\n\n## Done\n", encoding="utf-8")
        rc, out = run("list", "--to", "visa/")
        check("outside a team, a title like 'US-A1 visa form' is still a title", "(no id) US-A1 visa form" in out, True)
        (visa / "tasks.md").write_text("# Visa\n\n## Open\n\n<<<<<<< HEAD\n- [ ] VIS-1 Laptop\n=======\n"
                                       "- [ ] VIS-1 Desktop\n>>>>>>> origin/main\n\n## Done\n", encoding="utf-8")
        before = read(visa / "tasks.md")
        rc, out = run("brief", "--workspace", "visa")
        check("a list with conflict markers: the brief warns", (rc, "unsettled conflict" in out), (0, True))
        rc, out = run("add", "--to", "visa/", "Another")
        check("...and no write lands in it until it's settled",
              (rc, "settle it first" in out, read(visa / "tasks.md") == before), (2, True, True))
    finally:
        shutil.rmtree(REPO, ignore_errors=True)
        REPO = real
        os.environ.pop("MARTY_TODAY", None)
        _SETTINGS_CACHE.clear()
    print(f"\n{passed} passed, {failed} failed")
    return 1 if failed else 0


if __name__ == "__main__":
    if "--self-test" in sys.argv:
        sys.exit(self_test())
    sys.exit(main())
