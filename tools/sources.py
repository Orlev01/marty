#!/usr/bin/env python3
"""Marty sources tool: register and inspect what a workspace or project draws context from.

Sources live in markdown, one line per source, `key: value` pairs separated by commas:

    workspaces/<ws>/sources.md                          workspace-wide: DMs, calendar, shared folders
    workspaces/<ws>/projects/<p>/sources/registry.md    project sources (/marty-reconcile pulls these)

Connected apps use `type: slack | notion | gdoc | github | linear | jira`. Folders anywhere on
this machine use `type: folder`, and web addresses (a claude.ai document or artifact, a Figma
file, a page) use `type: link`:

    - type: folder, path: ~/Data/acme-research, name: Research data, what: survey exports and interview notes, use-when: user research, interviews, personas, watch: yes
    - type: link, url: https://claude.ai/..., name: Glossary, what: the project's terms, use-when: naming, terms

`what` says what's in it; `use-when` says which topics should send Marty there; `watch: yes`
makes /marty-reconcile report new and changed files in a folder. Links are never pulled or
watched: Marty opens one when the conversation reaches its topics. Commas inside a value are
fine (", key:" inside a value is written as "; key:" so it can't start a new key). A long entry
may continue on indented lines below it.

Commands (python3 tools/sources.py <command> -h for options):

    list                  every registered source; folders checked on disk (--to one workspace or project)
    peek NAME|PATH        a folder at a glance: README, tree, file types, newest files
    changes               new or changed files in watched folders since the last pull (--mark moves the watermark)
    add                   register a folder (--path) or a link (--url): --to, --what, --use-when, [--name]
                          (required for a link), folders also [--watch] [--look-for]
    set NAME|PATH|URL     change a registered folder or link: --what, --use-when, --name; folders also
                          --watch / --no-watch, --look-for
    remove NAME|PATH|URL  unregister a folder or link
    access                registered folders your agent may ask before reading, and how to grant access
                          (exit 1 only when a registered folder is missing)
    connectors            the connectors (MCP servers) your workspaces and you use, whether your agent has
                          each one, and how to add the missing ones: [--agent claude|codex|gemini]
    connector-add NAME    list a connector: --workspace WS (the team's, in its sources.md) or --mine
                          (me/connectors.md, yours only), with --url (its MCP address) or --how, and --what
    connector-remove NAME take one off the list: --workspace WS or --mine

Connectors are the tools Marty reaches through your agent: Linear, Slack, a calendar. The sign-in is
always each person's own, in their own agent; a workspace only lists which ones its work needs:

    - connector: linear, url: https://mcp.linear.app/mcp, what: engineering issues (team ENG)

Read-only except add, set, remove, connector-add, connector-remove, and changes --mark. Python 3.8+, no dependencies.
Self-test: python3 tools/sources.py --self-test
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import re
import subprocess
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import tasks  # noqa: E402  (workspace/project discovery and target resolution)

KNOWN_KEYS = ["type", "id", "channel-id", "name", "path", "what", "use-when", "watch", "look-for", "lookback",
              "priority", "calendar", "tool", "link", "url", "title", "description", "include", "exclude"]
KEY_RE = re.compile(r"(?:^|,\s*)(" + "|".join(re.escape(k) for k in KNOWN_KEYS) + r"):\s*")
VALUE_KEY_RE = re.compile(r",(\s*)(" + "|".join(re.escape(k) for k in KNOWN_KEYS) + r"):")
PLACEHOLDER_RE = re.compile(r"\{[^}]*\}|\[[^\]]*\]")
WHOLE_PLACEHOLDER_RE = re.compile(r"\s*(?:\{[^}]*\}|\[[^\]]*\])\s*")
IDENTITY_KEYS = ("path", "id", "channel-id", "calendar", "link", "url")
SKIP_DIRS = {".git", "node_modules", "__pycache__", ".venv", "venv", "dist", "build", ".next", ".cache",
             ".idea", ".vscode", "target", ".pytest_cache", ".mypy_cache"}
SCAN_LIMIT = 20000        # peek and list: enough for a glance
CHANGES_LIMIT = 200000    # changes only stats files, so it looks much further (and says when it stops)


class UserError(Exception):
    pass


def repo() -> Path:
    return tasks.REPO


def safe_resolve(p) -> Path | None:
    """Like Path.resolve(), but a symlink loop (which raises on Python <= 3.12) is just None."""
    try:
        return Path(os.path.realpath(os.path.expanduser(str(p))))
    except (OSError, RuntimeError, ValueError):
        return None


# ── registry parsing ────────────────────────────────────────────────────────

def raw_attrs(line: str) -> dict:
    body = re.sub(r"^\s*[-*]\s+", "", line).strip()
    ms = list(KEY_RE.finditer(body))
    if not ms or ms[0].start() != 0:
        return {}
    attrs = {}
    for i, m in enumerate(ms):
        end = ms[i + 1].start() if i + 1 < len(ms) else len(body)
        attrs[m.group(1)] = body[m.end():end].strip().rstrip(",").replace("**", "").replace("`", "").strip()
    return attrs


def is_placeholder(key: str, value: str) -> bool:
    """A template example: a path or url that is *entirely* {…} or […] (a real folder may be called
    'Board [2026]', a real address may hold ?filter[status]=open); any other identity value that
    still holds a {placeholder}."""
    if key in ("path", "url"):
        return bool(WHOLE_PLACEHOLDER_RE.fullmatch(value or ""))
    return bool(PLACEHOLDER_RE.search(value or ""))


def parse_entry(line: str) -> dict | None:
    attrs = raw_attrs(line)
    if len(attrs) < 2:
        return None  # prose
    ident = [(k, attrs[k]) for k in IDENTITY_KEYS if k in attrs]
    if not ident or any(is_placeholder(k, v) for k, v in ident):
        return None  # a template example: where it points is still a {placeholder}
    return attrs


def registry_path(c) -> Path:
    return c.dir / "sources.md" if c.kind == "workspace" else c.dir / "sources" / "registry.md"


class Source:
    def __init__(self, container, attrs: dict, line_no: int, section: str, line_end: int | None = None):
        self.c, self.attrs, self.line_no, self.section = container, attrs, line_no, section
        self.line_end = line_end or line_no  # last line (1-based) when the entry wraps

    @property
    def type(self) -> str:
        t = (self.attrs.get("type") or "").lower()
        if t:
            return t
        if self.attrs.get("path"):
            return "folder"
        if self.attrs.get("channel-id"):
            return "slack"
        if self.attrs.get("calendar"):
            return "calendar"
        return "other"

    @property
    def name(self) -> str:
        return (self.attrs.get("name") or self.attrs.get("title") or self.attrs.get("calendar")
                or Path(self.attrs.get("path", "")).name or self.attrs.get("id") or "(unnamed)")

    @property
    def slug(self) -> str:
        return re.sub(r"[^a-z0-9]+", "-", self.name.lower()).strip("-") or "source"

    @property
    def path(self) -> Path | None:
        p = self.attrs.get("path")
        return Path(os.path.expanduser(p)) if p else None

    @property
    def watched(self) -> bool:
        return (self.attrs.get("watch") or "").lower() in ("yes", "true", "on")


CONT_RE = re.compile(r"^\s+\S")
BULLET_RE = re.compile(r"^\s*[-*]\s+")


def sources_in(c) -> list:
    out = []
    p = registry_path(c)
    try:
        lines = p.read_text(encoding="utf-8", errors="replace").splitlines()
    except OSError:
        return out
    section = ""
    i = 0
    while i < len(lines):
        line = lines[i]
        if line.startswith("## "):
            section = line[3:].strip()
            i += 1
            continue
        if section.lower().startswith("how ") or not BULLET_RE.match(line):
            i += 1
            continue
        j, text = i + 1, line
        while j < len(lines) and CONT_RE.match(lines[j]) and not BULLET_RE.match(lines[j]):
            text += " " + lines[j].strip()  # an entry wrapped onto indented lines
            j += 1
        attrs = parse_entry(text)
        if attrs:
            out.append(Source(c, attrs, i + 1, section, j))
        i = j
    return out


def all_sources(include_inactive: bool = False) -> list:
    return [s for c in tasks.containers() if include_inactive or c.active for s in sources_in(c)]


def folders(include_inactive: bool = False) -> list:
    return [s for s in all_sources(include_inactive) if s.type == "folder"]


def links(include_inactive: bool = False) -> list:
    return [s for s in all_sources(include_inactive) if s.type == "link"]


def address(s) -> str:
    """A link's web address: `url`, or `link` in a line written by hand."""
    return (s.attrs.get("url") or s.attrs.get("link") or "").strip()


def find_folder(key: str) -> tuple:
    """(Source or None, Path). Matches a registered name/slug first, then treats key as a path."""
    k = key.strip().lower()
    hits = [s for s in folders(True) if s.name.lower() == k or s.slug == k]
    if len(hits) > 1:
        raise UserError(f"'{key}' matches several folders: " + ", ".join(f"{s.name} ({s.c.label})" for s in hits))
    if hits:
        return hits[0], hits[0].path
    p = safe_resolve(key)
    for s in folders(True):
        if p is not None and s.path and safe_resolve(s.path) == p:
            return s, p
    if p is not None and p.is_dir():
        return None, p
    link = next((s for s in links(True) if k in (s.name.lower(), s.slug) or url_key(address(s)) == url_key(key)), None)
    if link:
        raise UserError(f"'{key}' is a link, not a folder: {address(link)}. Open it with a tool that can read it.")
    raise UserError(f"no registered folder or directory '{key}' (see: python3 tools/sources.py list)")


def url_key(u) -> str:
    """An address as compared: scheme and host in any case, a trailing slash ignored."""
    m = re.match(r"([a-z][a-z0-9+.-]*://[^/?#]*)(.*)", (u or "").strip(), re.I | re.S)
    if not m:
        return (u or "").strip()
    rest = m.group(2)
    return m.group(1).lower() + (rest[:-1] if rest.endswith("/") else rest)


def name_taken(name: str, other_than=None):
    """The registered folder or link already called `name` (any case, or the same slug), other than `other_than`."""
    k = name.strip().lower()
    slug = re.sub(r"[^a-z0-9]+", "-", k).strip("-")
    me = (other_than.c.dir, other_than.line_no) if other_than is not None else None
    return next((s for s in folders(True) + links(True)
                 if (s.name.lower() == k or s.slug == slug) and (s.c.dir, s.line_no) != me), None)


def find_source(key: str):
    """A registered folder or link, for set and remove: by name, then a link's url, then a folder's path."""
    k = key.strip().lower()
    hits = [s for s in folders(True) + links(True) if s.name.lower() == k or s.slug == k]
    if len(hits) > 1:
        raise UserError(f"'{key}' matches several sources: "
                        + ", ".join(f"{s.name} ({s.type} in {s.c.label}: {s.attrs.get('path') or address(s)})"
                                    for s in hits)
                        + ". Name the one you mean by its path or address.")
    if hits:
        return hits[0]
    link = next((s for s in links(True) if url_key(address(s)) == url_key(key)), None)
    if link or URL_RE.fullmatch(key.strip()):
        return link  # an address that isn't registered is "not registered", not "not a folder"
    return find_folder(key)[0]


# ── folder inspection ───────────────────────────────────────────────────────

def changed_at(st) -> float:
    """When a file last changed *or arrived*: a copy that kept its old mtime (cp -p, rsync -a,
    unzip, mv, a sync client) still gets a fresh ctime."""
    return max(st.st_mtime, st.st_ctime)


def walk(root: Path, limit: int = SCAN_LIMIT, info: dict | None = None):
    """Yield (path, stat) for files under root, skipping heavy/tool dirs; stop after `limit` files
    (and set info['capped'])."""
    n = 0
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = sorted(d for d in dirnames if d not in SKIP_DIRS and not d.startswith("."))
        for f in sorted(filenames):
            if f.startswith("."):
                continue
            p = Path(dirpath) / f
            try:
                st = p.stat()
            except OSError:
                continue
            yield p, st
            n += 1
            if n >= limit:
                if info is not None:
                    info["capped"] = True
                return


def human(n: float) -> str:
    for unit in ("B", "KB", "MB", "GB"):
        if n < 1024 or unit == "GB":
            return f"{n:.0f} {unit}" if unit == "B" else f"{n:.1f} {unit}"
        n /= 1024
    return f"{n:.1f} GB"


def fmt_time(ts: float) -> str:
    return dt.datetime.fromtimestamp(ts).strftime("%Y-%m-%d")


def short_path(p: Path) -> str:
    home = str(Path.home())
    s = str(p)
    return "~" + s[len(home):] if s.startswith(home + os.sep) or s == home else s


def is_git(p: Path) -> bool:
    return (p / ".git").exists()


def folder_status(s: Source) -> str:
    p = s.path
    if not p or not p.exists():
        return "MISSING (path not found)"
    if not p.is_dir():
        return "not a folder"
    n, newest = 0, 0.0
    for _, st in walk(p, 5000):
        n += 1
        newest = max(newest, changed_at(st))
    more = "+" if n >= 5000 else ""
    bits = [f"{n:,}{more} files"]
    if newest:
        bits.append(f"newest {fmt_time(newest)}")
    if is_git(p):
        bits.append("git repo")
    return ", ".join(bits)


# ── commands ────────────────────────────────────────────────────────────────

def cmd_list(a) -> int:
    only = tasks.resolve_target(a.to) if a.to else None  # an unknown --to is an error, not "nothing yet"
    any_out = False
    for c in tasks.containers():
        if only is not None and c.dir != only.dir:
            continue
        if only is None and not c.active:
            continue
        ss = sources_in(c)
        if not ss:
            continue
        any_out = True
        print(f"{c.label}  ({registry_path(c).relative_to(repo())})")
        for s in ss:
            if s.type == "folder":
                print(f"  folder  {s.name} — {s.attrs.get('path')}  [{folder_status(s)}]")
                print(f"          what: {s.attrs.get('what', '?')} · use-when: {s.attrs.get('use-when', '?')}"
                      + (" · watched" if s.watched else ""))
            elif s.type == "link":
                print(f"  link    {s.name} — {address(s) or '?'}")
                print(f"          what: {s.attrs.get('what', '?')} · use-when: {s.attrs.get('use-when', '?')}")
            else:
                ident = s.attrs.get("id") or s.attrs.get("channel-id") or s.attrs.get("calendar") or ""
                extra = f" · lookback {s.attrs['lookback']}" if s.attrs.get("lookback") else ""
                print(f"  {s.type:<7} {s.name}" + (f" ({ident})" if ident and ident != s.name else "") + extra)
    if not any_out:
        where = f" in {only.label}" if only is not None else ""
        print(f"No sources registered{where} yet. Add a folder: python3 tools/sources.py add --to <project> "
              "--path <dir> --what \"...\" --use-when \"...\"")
    return 0


def cmd_peek(a) -> int:
    s, p = find_folder(a.target)
    if not p.is_dir():
        raise UserError(f"{short_path(p)} isn't a folder (or can't be read)")
    head = f"{s.name} — {short_path(p)}  (registered in {s.c.label})" if s else f"{short_path(p)}  (not registered)"
    print(head)
    if s:
        print(f"what: {s.attrs.get('what', '?')} · use-when: {s.attrs.get('use-when', '?')}")
    for readme in ("README.md", "README", "readme.md", "INDEX.md", "index.md"):
        rp = p / readme
        if rp.is_file():
            lines = rp.read_text(encoding="utf-8", errors="replace").splitlines()
            print(f"\n{readme} (first {min(len(lines), a.readme_lines)} of {len(lines)} lines):")
            for l in lines[:a.readme_lines]:
                print(f"  {l[:160]}")
            break
    info = {}
    files = list(walk(p, SCAN_LIMIT, info))
    capped = bool(info.get("capped"))
    print(f"\nTree (depth {a.depth}):")
    shown = 0
    for dirpath, dirnames, filenames in os.walk(p):
        rel = Path(dirpath).relative_to(p)
        depth = len(rel.parts)
        dirnames[:] = sorted(d for d in dirnames if d not in SKIP_DIRS and not d.startswith("."))
        if depth >= a.depth:
            dirnames[:] = []
        visible = [f for f in sorted(filenames) if not f.startswith(".")]
        indent = "  " * (depth + 1)
        if depth:
            count = sum(1 for _ in walk(Path(dirpath), 2000))
            print(f"{'  ' * depth}{rel.name}/  ({count:,}{'+' if count >= 2000 else ''} files)")
            shown += 1
        if depth < a.depth:
            for f in visible[:12]:
                print(f"{indent}{f}")
                shown += 1
            if len(visible) > 12:
                print(f"{indent}… {len(visible) - 12} more files")
        if shown > 80:
            print("  … (tree truncated)")
            break
    by_ext = {}
    total = 0
    for f, st in files:
        ext = f.suffix.lower() or "(none)"
        by_ext[ext] = by_ext.get(ext, 0) + 1
        total += st.st_size
    top = sorted(by_ext.items(), key=lambda x: -x[1])[:8]
    print(f"\nTypes: " + ", ".join(f"{n} {e}" for e, n in top)
          + f" · {len(files):,}{'+' if capped else ''} files · {human(total)}")
    newest = sorted(files, key=lambda x: -changed_at(x[1]))[:a.newest]
    if newest:
        print("Newest: " + " · ".join(f"{fmt_time(changed_at(st))} {f.relative_to(p)}" for f, st in newest))
    if is_git(p):
        r = subprocess.run(["git", "-C", str(p), "log", "-5", "--pretty=format:%ad %s", "--date=short"],
                           capture_output=True, text=True, errors="replace")
        if r.returncode == 0 and r.stdout.strip():
            print("Recent commits:\n" + "\n".join(f"  {l[:140]}" for l in r.stdout.splitlines()))
    return 0


def state_file(c) -> Path:
    return c.dir / "sources" / "state.md" if c.kind == "project" else c.dir / "sources-state.md"


def read_watermark(c, key: str) -> dt.datetime | None:
    try:
        text = state_file(c).read_text(encoding="utf-8", errors="replace")
    except OSError:
        return None
    m = re.search(rf"^- {re.escape(key)}:\s*(\S+)", text, re.M)
    if not m or m.group(1) == "never":
        return None
    try:
        return dt.datetime.fromisoformat(m.group(1))
    except ValueError:
        return None


def write_watermark(c, key: str, when: dt.datetime):
    sf = state_file(c)
    sf.parent.mkdir(parents=True, exist_ok=True)
    text = sf.read_text(encoding="utf-8") if sf.exists() else f"# Source State — {c.name}\n\nLast pull: never\n\n## Watermarks\n"
    stamp = when.isoformat(timespec="seconds")
    line = f"- {key}: {stamp}"
    if re.search(rf"^- {re.escape(key)}:", text, re.M):
        text = re.sub(rf"^- {re.escape(key)}:.*$", lambda m: line, text, count=1, flags=re.M)
    elif "## Watermarks" in text:
        text = text.rstrip("\n") + "\n" + line + "\n"
    else:
        text = text.rstrip("\n") + "\n\n## Watermarks\n" + line + "\n"
    text = re.sub(r"^Last pull:.*$", lambda m: f"Last pull: {stamp}", text, count=1, flags=re.M)
    sf.write_text(text, encoding="utf-8")


def lookback_start(spec: str | None, now: dt.datetime) -> dt.datetime | None:
    m = re.fullmatch(r"(\d+)([dwm])", (spec or "").strip())
    if not m:
        return None
    n = int(m.group(1)) * {"d": 1, "w": 7, "m": 30}[m.group(2)]
    return now - dt.timedelta(days=n)


def changed_files(p: Path, cutoff: float, info: dict | None = None) -> list:
    """[(path, stat)] changed or arrived after cutoff (epoch seconds), newest first."""
    hits = [(f, st) for f, st in walk(p, CHANGES_LIMIT, info) if changed_at(st) > cutoff]
    return sorted(hits, key=lambda x: -changed_at(x[1]))


def cmd_changes(a) -> int:
    now = dt.datetime.now()
    targets = [tasks.resolve_target(a.to)] if a.to else [c for c in tasks.containers() if c.active]
    found = False
    for c in targets:
        for s in sources_in(c):
            if s.type != "folder" or not (s.watched or a.all):
                continue
            found = True
            key = f"folder:{s.slug}"
            since = None
            if a.since:
                spec = a.since.strip()
                if re.fullmatch(r"-?\d+[dwm]", spec):
                    since = lookback_start(spec.lstrip("-"), now)
                else:
                    d = tasks.parse_date(spec)
                    if not d:
                        raise UserError(f"can't read --since '{a.since}' (try 7d, 2w, mon, or 2026-12-01)")
                    if d > tasks.today():  # "mon" means the last Monday here, not the next one
                        d -= dt.timedelta(days=7)
                    since = dt.datetime.combine(d, dt.time())
            since = since or read_watermark(c, key) or lookback_start(s.attrs.get("lookback"), now)
            p = s.path
            label = f"{s.name} — {s.attrs.get('path')}  ({c.label})"
            if not p or not p.is_dir():
                print(f"{label}\n  MISSING: path not found")
                continue
            info = {}
            if since is None:
                print(f"{label}\n  first look (no watermark yet): newest files")
                newest = sorted(walk(p, CHANGES_LIMIT, info), key=lambda x: -changed_at(x[1]))[:a.max]
                for f, st in newest:
                    print(f"  {fmt_time(changed_at(st))}  {f.relative_to(p)}")
            else:
                changed = changed_files(p, since.timestamp(), info)
                print(f"{label}\n  since {since.isoformat(timespec='minutes')}: {len(changed)} new or changed files")
                for f, st in changed[:a.max]:
                    print(f"  {fmt_time(changed_at(st))}  {f.relative_to(p)}")
                if len(changed) > a.max:
                    print(f"  … {len(changed) - a.max} more")
                if is_git(p):
                    r = subprocess.run(["git", "-C", str(p), "log", f"--since={since.isoformat()}", "-20",
                                        "--pretty=format:%ad %an: %s", "--date=short"], capture_output=True,
                                       text=True, errors="replace")
                    commits = [l for l in r.stdout.splitlines() if l.strip()]
                    print(f"  commits: {len(commits)}" + ("" if commits else " (none)"))
                    for l in commits:
                        print(f"    {l[:150]}")
            if info.get("capped"):
                print(f"  … scan stopped at {CHANGES_LIMIT:,} files: changes beyond that aren't shown")
            if a.mark:
                write_watermark(c, key, now)
                print(f"  watermark -> {now.isoformat(timespec='minutes')}")
    if not found:
        print("No watched folders" + (" (use --all for every registered folder)" if not a.all else "") + ".")
    return 0


def clean(v: str) -> str:
    """One line; ', key:' inside a value becomes '; key:' so it can't start a new key on read-back."""
    v = " ".join((v or "").split())
    return VALUE_KEY_RE.sub(lambda m: ";" + m.group(1) + m.group(2) + ":", v)


def normalize_path(raw: str) -> tuple:
    p = safe_resolve(raw.strip())
    if p is None:
        raise UserError(f"can't resolve {raw}")
    stored = short_path(p)
    if VALUE_KEY_RE.search(stored):
        raise UserError(f"{stored} contains ', <key>:', which the registry would misread: "
                        "rename the folder, or register the folder above it")
    return p, stored


def write_registry(rp: Path, lines: list):
    rp.write_text("\n".join(lines).rstrip("\n") + "\n", encoding="utf-8")


def insert_entry(c, heading: str, line: str, kind: str, ident: str) -> Path:
    """Put the line under its `## heading` (made before any `## How …` section when missing),
    dropping the template's example line of the same kind: a folder whose path, or a link whose url,
    is *entirely* a {placeholder} (a real line with [..] or {..} in it stays)."""
    rp = registry_path(c)
    if not rp.exists():
        rp.parent.mkdir(parents=True, exist_ok=True)
        rp.write_text(f"# Sources — {c.name}\n", encoding="utf-8")
    lines = rp.read_text(encoding="utf-8").splitlines()
    sec = next((i for i, l in enumerate(lines) if l.strip().lower().startswith("## " + heading.lower())), None)
    if sec is None:
        how = next((i for i, l in enumerate(lines) if l.lower().startswith("## how ")), len(lines))
        block = ["## " + heading, "", line, ""]
        if how and lines[how - 1].strip():
            block = [""] + block
        lines[how:how] = block
    else:
        end = next((i for i in range(sec + 1, len(lines)) if lines[i].startswith("## ")), len(lines))
        for i in range(end - 1, sec, -1):
            ra = raw_attrs(lines[i])
            if ra.get("type") == kind and is_placeholder(ident, ra.get(ident, "")):
                del lines[i]
                end -= 1
        last = max((i for i in range(sec + 1, end) if lines[i].strip()), default=sec)
        lines.insert(last + 1, line)
    write_registry(rp, lines)
    return rp


URL_RE = re.compile(r"https?://\S+", re.I)


def add_link(a, c) -> int:
    url = (a.url or "").strip().rstrip(",")  # a trailing comma is never read back
    if not URL_RE.fullmatch(url):
        raise UserError(f"'{a.url}' isn't a web address: give the whole link, starting with https://")
    if VALUE_KEY_RE.search(url):
        raise UserError(f"{url} contains ', <key>:', which the registry would misread: write that comma as %2C")
    if "`" in url or "**" in url:
        raise UserError(f"{url} holds ` or **, which the registry drops on read-back: write them as %60 or %2A%2A")
    if a.watch or a.look_for:
        raise UserError("a link is never watched or pulled: drop --watch and --look-for")
    what, use, name = clean(a.what), clean(a.use_when), clean(a.name)
    if not what or not use:
        raise UserError("say what it is (--what) and when Marty should open it (--use-when)")
    if not name:
        raise UserError("give the link a short --name, so it can be found again")
    for s in links(True):
        if url_key(address(s)) == url_key(url):
            raise UserError(f"already registered as '{s.name}' in {s.c.label}")
    if name_taken(name):
        raise UserError(f"a source called '{name}' is already registered: pick another --name")
    line = "- " + ", ".join(["type: link", f"url: {url}", f"name: {name}", f"what: {what}", f"use-when: {use}"])
    rp = insert_entry(c, "Links", line, "link", "url")
    print(f"{line}\n  · {rp.relative_to(repo())}")
    return 0


def cmd_add(a) -> int:
    if bool(a.path) == bool(a.url):
        raise UserError("give --path for a folder on this machine, or --url for a link (one of the two)")
    c = tasks.resolve_target(a.to)
    if a.url:
        return add_link(a, c)
    p, stored = normalize_path(a.path)
    if not p.is_dir():
        raise UserError(f"{a.path} isn't a folder on this machine")
    for s in folders(True):
        if s.path and safe_resolve(s.path) == p:
            raise UserError(f"already registered as '{s.name}' in {s.c.label}")
    what, use = clean(a.what), clean(a.use_when)
    if not what or not use:
        raise UserError("say what's in it (--what) and when Marty should look there (--use-when)")
    name = clean(a.name) or p.name
    clash = name_taken(name)
    if clash is not None and clash.type == "link":
        raise UserError(f"a link called '{clash.name}' is already registered: give the folder another --name")
    parts = [f"type: folder", f"path: {stored}", f"name: {name}", f"what: {what}", f"use-when: {use}"]
    if a.look_for:
        parts.append(f"look-for: {clean(a.look_for)}")
    parts.append(f"watch: {'yes' if a.watch else 'no'}")
    line = "- " + ", ".join(parts)
    rp = insert_entry(c, "Local folders", line, "folder", "path")
    print(f"{line}\n  · {rp.relative_to(repo())}")
    if not readable(p):
        print(access_hint([p]))
    return 0


def cmd_set(a) -> int:
    s = find_source(a.target)
    if not s:
        raise UserError(f"{a.target} isn't registered (add it with: python3 tools/sources.py add ...)")
    if s.type == "link" and (a.watch is not None or a.look_for is not None):
        raise UserError("a link is never watched or pulled: only --what, --use-when, and --name apply")
    if a.name is not None:
        if not clean(a.name) and s.type == "link":
            raise UserError("a link needs a --name, so it can be found again")
        clash = name_taken(clean(a.name), other_than=s) if clean(a.name) else None
        if clash is not None:
            raise UserError(f"a source called '{clash.name}' is already registered in {clash.c.label}: pick another --name")
    attrs = dict(s.attrs)
    if a.watch is not None:
        attrs["watch"] = "yes" if a.watch else "no"
    for key, val in (("name", a.name), ("what", a.what), ("use-when", a.use_when), ("look-for", a.look_for)):
        if val is not None:
            v = clean(val)
            if not v and key in ("what", "use-when"):
                raise UserError(f"--{key} can't be empty")
            attrs[key] = v
    if attrs == s.attrs:
        print(f"nothing to change for {s.name}")
        return 0
    line = "- " + ", ".join(f"{k}: {v}" for k, v in attrs.items() if v)
    rp = registry_path(s.c)
    lines = rp.read_text(encoding="utf-8").splitlines()
    lines[s.line_no - 1:s.line_end] = [line]
    write_registry(rp, lines)
    print(f"{line}\n  · {rp.relative_to(repo())}")
    return 0


def cmd_remove(a) -> int:
    s = find_source(a.target)
    if not s:
        raise UserError(f"{a.target} isn't registered")
    rp = registry_path(s.c)
    lines = rp.read_text(encoding="utf-8").splitlines()
    removed = lines[s.line_no - 1:s.line_end]
    del lines[s.line_no - 1:s.line_end]  # the entry and any indented continuation lines
    write_registry(rp, lines)
    print(f"removed from {rp.relative_to(repo())}: {' '.join(l.strip() for l in removed)}")
    return 0


def allowed_dirs() -> list:
    out = []
    for f in (repo() / ".claude" / "settings.local.json", repo() / ".claude" / "settings.json"):
        try:
            d = json.loads(f.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        if not isinstance(d, dict):
            continue
        for x in ((d.get("permissions") or {}).get("additionalDirectories") or []):
            r = safe_resolve(x)
            if r is not None:
                out.append(r)
    return out


def readable(p: Path) -> bool:
    """True if Claude Code can read p without asking: inside the repo or an additionalDirectories entry."""
    p = safe_resolve(p)
    if p is None:
        return False
    for base in [safe_resolve(repo())] + allowed_dirs():
        try:
            p.relative_to(base)
            return True
        except ValueError:
            continue
    return False


def access_hint(paths: list) -> str:
    snippet = json.dumps({"permissions": {"additionalDirectories": [str(x) for x in paths]}}, indent=2)
    return ("  Your agent may ask before reading outside this folder. To let Marty read it without asking, give\n"
            "  your agent access to that folder. In Claude Code, add it to additionalDirectories in\n"
            "  .claude/settings.local.json (merge with what's there; only with your OK):\n"
            + "\n".join("    " + l for l in snippet.splitlines())
            + "\n  or grant it for one session with: " + " ".join(f"/add-dir {x}" for x in paths)
            + "\n  (this tool can't see /add-dir grants, so a folder granted that way still shows here)")


def cmd_access(a) -> int:
    missing, gone = [], []
    for s in folders():
        if not s.path or not s.path.is_dir():
            gone.append(s)
        elif not readable(s.path):
            missing.append(s)
    for s in gone:
        print(f"MISSING  {s.name} — {s.attrs.get('path')} ({s.c.label}): the folder isn't there; fix the path or remove it")
    if missing:
        print("Not readable without asking:")
        for s in missing:
            print(f"  {s.name} — {s.attrs.get('path')} ({s.c.label})")
        print(access_hint([safe_resolve(s.path) for s in missing]))
    elif not gone:
        print("ok: every registered folder exists and is readable (inside the Marty folder, or granted in "
              "Claude Code's settings)")
    return 1 if gone else 0  # a needed setting is advice, not an error


# ── connectors: which tools each person's agent needs ──────────────────────

AGENTS = {"claude": "Claude Code", "codex": "Codex CLI", "gemini": "Gemini CLI"}
CONNECTOR_RE = re.compile(r"^\s*[-*]\s+connector:\s*(?P<body>\S.*)$")
CONNECTOR_NAME_RE = re.compile(r"[a-z0-9][a-z0-9_.-]{0,40}")


def parse_connector(line: str) -> dict | None:
    m = CONNECTOR_RE.match(line)
    if not m:
        return None
    parts = re.split(r",\s*(?=(?:url|what|how):)", m.group("body").strip())
    out = {"name": parts[0].strip().strip("`").lower()}
    for part in parts[1:]:
        k, _, v = part.partition(":")
        out[k.strip()] = v.strip().strip("`")
    if not CONNECTOR_NAME_RE.fullmatch(out["name"]) or is_placeholder("url", out.get("url", "")):
        return None  # a template example
    return out


def connector_files() -> list:
    """[(label, path)]: each workspace's sources.md (a team workspace's is shared), then yours."""
    out = []
    for c in tasks.containers():
        if c.kind == "workspace":
            out.append((c.slug + (" (team)" if (c.dir / "team.md").exists() else ""), c.dir / "sources.md"))
    out.append(("yours", tasks.REPO / "me" / "connectors.md"))
    return out


def connectors_in(path: Path) -> list:
    try:
        lines = path.read_text(encoding="utf-8", errors="replace").splitlines()
    except OSError:
        return []
    return [c for c in (parse_connector(l) for l in lines) if c]


def _json(path: Path) -> dict:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def agent_servers(agent: str) -> dict:
    """{server name: url} that this computer's agent has set up, from its own settings files. Connectors
    an agent gets from its account (claude.ai's) aren't in any file, so they can't show here."""
    home = Path(os.environ.get("HOME") or Path.home())
    found = {}

    def take(servers, where):
        for n, conf in (servers or {}).items():
            if isinstance(conf, dict):
                found.setdefault(n.lower(), (conf.get("url") or conf.get("httpUrl") or "", where))
    if agent == "claude":
        homes = [Path(os.environ["CLAUDE_CONFIG_DIR"])] if os.environ.get("CLAUDE_CONFIG_DIR") else []
        for f in [h / ".claude.json" for h in homes] + [home / ".claude.json"]:
            j = _json(f)
            take(j.get("mcpServers"), "user")
            take((j.get("projects") or {}).get(str(tasks.REPO), {}).get("mcpServers"), "this folder")
        take(_json(tasks.REPO / ".mcp.json").get("mcpServers"), "this folder")
    elif agent == "codex":
        f = Path(os.environ.get("CODEX_HOME") or home / ".codex") / "config.toml"
        try:
            text = f.read_text(encoding="utf-8")
        except OSError:
            text = ""
        for m in re.finditer(r'^\[mcp_servers\.(?:"([^"]+)"|([^\]\s]+))\]\s*$(?P<body>(?:\n(?!\[).*)*)', text, re.M):
            u = re.search(r'^\s*url\s*=\s*"([^"]*)"', m.group("body"), re.M)
            found.setdefault((m.group(1) or m.group(2)).lower(), (u.group(1) if u else "", "user"))
    elif agent == "gemini":
        take(_json(home / ".gemini" / "settings.json").get("mcpServers"), "user")
        take(_json(tasks.REPO / ".gemini" / "settings.json").get("mcpServers"), "this folder")
    return found


def has_connector(found: dict, c: dict) -> str | None:
    """Where the agent has it: matched by name (- and _ alike) or by address."""
    norm = lambda n: re.sub(r"[_.]", "-", n.lower())  # noqa: E731
    for n, (u, where) in found.items():
        if norm(n) == norm(c["name"]) or (c.get("url") and u and url_key(u) == url_key(c["url"])):
            return where
    return None


def setup_steps(agent: str, c: dict) -> list:
    n, u = c["name"], c.get("url")
    steps = []
    if u and agent == "claude":
        steps = [f"claude mcp add --transport http --scope user {n} {u}", "then type /mcp in Claude Code and sign in"]
    elif u and agent == "codex":
        steps = [f"add to ~/.codex/config.toml:  [mcp_servers.{n}]  url = \"{u}\"", f"then run: codex mcp login {n}"]
    elif u and agent == "gemini":
        steps = [f"gemini mcp add --transport http {n} {u}", f"then type /mcp auth {n} in Gemini CLI"]
    if c.get("how"):
        steps.append(c["how"])
    return steps or ["ask whoever listed it how to connect it (it has no url or how)"]


def cmd_connectors(a) -> int:
    agents = [a.agent] if a.agent else [k for k in AGENTS if shutil_which(k)] or list(AGENTS)
    lists = [(label, path, connectors_in(path)) for label, path in connector_files()]
    if not any(cs for _, _, cs in lists):
        print("No connectors listed yet. List the tools your work needs: python3 tools/sources.py connector-add NAME "
              "--workspace WS (the team's) or --mine (yours), with --url or --how, and --what")
        return 0
    for agent in agents:
        found = agent_servers(agent)
        print(f"{AGENTS[agent]} on this computer:")
        for label, path, cs in lists:
            if not cs:
                continue
            print(f"  {label} ({tasks.relpath(path)}):")
            for c in cs:
                where = has_connector(found, c)
                what = f"  ({c['what']})" if c.get("what") else ""
                print(f"    {'ok     ' if where else 'MISSING'} {c['name']}{what}" + (f"  [{where}]" if where else ""))
                if not where:
                    for step in setup_steps(agent, c):
                        print(f"            {step}")
        if agent == "claude":
            print("  Connectors turned on in your claude.ai account appear in Claude Code without any file here: if "
                  "your agent already has a tool for one marked MISSING, it's set up.")
    print("The sign-in is always yours, in your own agent; nothing secret goes in these lists.")
    return 0


def shutil_which(cmd: str) -> bool:
    import shutil  # noqa: PLC0415
    return bool(shutil.which(cmd))


def connector_target(a) -> tuple:
    if bool(a.workspace) == bool(a.mine):
        raise UserError("say where it goes: --workspace WS (the team's list) or --mine (yours only)")
    if a.mine:
        return tasks.REPO / "me" / "connectors.md", "# Your connectors\n\nTools only you use, through your own " \
            "agent (your calendar, say). The team's are in each workspace's sources.md. Your agent keeps the " \
            "sign-in; nothing secret goes here. Check them: python3 tools/sources.py connectors\n\n## Connectors\n"
    c = tasks.resolve_target(a.workspace.rstrip("/") + "/")
    return c.dir / "sources.md", f"# Sources — {c.slug}\n\n## Connectors\n"


def cmd_connector_add(a) -> int:
    name = connector_slug(a.name)
    if not CONNECTOR_NAME_RE.fullmatch(name):
        raise UserError(f"'{a.name}': give it a name of letters and digits (Linear, Google Calendar)")
    if not a.url and not a.how:
        raise UserError("give its MCP address (--url) or how to connect it (--how)")
    path, fresh = connector_target(a)
    bits = [f"connector: {name}"] + [f"{k}: {clean(v)}" for k, v in (("url", a.url), ("what", a.what), ("how", a.how)) if v]
    line = "- " + ", ".join(bits)
    lines = path.read_text(encoding="utf-8").splitlines() if path.exists() else fresh.rstrip("\n").splitlines()
    at = next((i for i, l in enumerate(lines) if (parse_connector(l) or {}).get("name") == name), None)
    if at is not None:
        lines[at] = line
    else:
        head = next((i for i, l in enumerate(lines) if l.strip().lower() == "## connectors"), None)
        if head is None:
            lines += ["", "## Connectors", "", "The tools this workspace's work lives in. Each person connects them in "
                      "their own agent, with their own sign-in; `python3 tools/sources.py connectors` says what's "
                      "missing and how to add it.", ""]
            head = len(lines) - 1
        end = head + 1
        while end < len(lines) and not lines[end].startswith("## "):
            end += 1
        while end > head + 1 and not lines[end - 1].strip():
            end -= 1
        lines[end:end] = [line]
    path.parent.mkdir(parents=True, exist_ok=True)
    write_registry(path, lines)
    print(f"{'updated' if at is not None else 'listed'} {name} in {tasks.relpath(path)}" +
          (" (shared with the team at the next sync)" if (path.parent / "team.md").exists() else ""))
    return 0


def connector_slug(raw: str) -> str:
    """'Microsoft 365' -> microsoft-365: the name a connector is listed and matched by."""
    return re.sub(r"[^a-z0-9]+", "-", str(raw or "").strip().lower()).strip("-")


def cmd_connector_remove(a) -> int:
    path, _ = connector_target(a)
    lines = path.read_text(encoding="utf-8").splitlines() if path.exists() else []
    keep = [l for l in lines if (parse_connector(l) or {}).get("name") != connector_slug(a.name)]
    if len(keep) == len(lines):
        raise UserError(f"no connector '{a.name}' in {tasks.relpath(path)}")
    write_registry(path, keep)
    print(f"removed {a.name} from {tasks.relpath(path)}")
    return 0


def build_parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(prog="sources.py", description="Marty sources tool (see module docstring)")
    sub = ap.add_subparsers(dest="cmd")
    p = sub.add_parser("list", help="every registered source")
    p.add_argument("--to", help="one workspace (ws/) or project")
    p.set_defaults(fn=cmd_list)
    p = sub.add_parser("peek", help="a folder at a glance")
    p.add_argument("target", help="registered folder name, or a path")
    p.add_argument("--depth", type=int, default=2)
    p.add_argument("--newest", type=int, default=8)
    p.add_argument("--readme-lines", type=int, default=15)
    p.set_defaults(fn=cmd_peek)
    p = sub.add_parser("changes", help="new or changed files in watched folders")
    p.add_argument("--to", help="a workspace (ws/) or project; default every active one")
    p.add_argument("--since", help="a date (2026-12-01, mon) or a window back from now (7d, 2w, 1m)")
    p.add_argument("--all", action="store_true", help="every registered folder, watched or not")
    p.add_argument("--mark", action="store_true", help="move each folder's watermark to now")
    p.add_argument("--max", type=int, default=25)
    p.set_defaults(fn=cmd_changes)
    p = sub.add_parser("add", help="register a folder (--path) or a link (--url)")
    p.add_argument("--to", help=tasks.TARGET_HELP)
    p.add_argument("--path", help="a folder on this machine")
    p.add_argument("--url", help="a web address: a claude.ai document or artifact, a Figma file, a page")
    p.add_argument("--name", help="a short name (a folder defaults to its own name; a link needs one)")
    p.add_argument("--what", required=True, help="what's in it")
    p.add_argument("--use-when", required=True, help="topics or trigger words that should send Marty there")
    p.add_argument("--look-for", help="what matters when it changes (for watched folders)")
    p.add_argument("--watch", action="store_true", help="have /marty-reconcile report new and changed files")
    p.set_defaults(fn=cmd_add)
    p = sub.add_parser("set", help="change a registered folder or link (what, use-when, name; folders: watch, look-for)")
    p.add_argument("target", help="registered name, a folder's path, or a link's url")
    p.add_argument("--watch", dest="watch", action="store_true", help="report its new and changed files")
    p.add_argument("--no-watch", dest="watch", action="store_false", help="stop reporting them")
    p.add_argument("--what")
    p.add_argument("--use-when")
    p.add_argument("--look-for")
    p.add_argument("--name")
    p.set_defaults(fn=cmd_set, watch=None)
    p = sub.add_parser("remove", help="unregister a folder or link")
    p.add_argument("target", help="registered name, a folder's path, or a link's url")
    p.set_defaults(fn=cmd_remove)
    p = sub.add_parser("access", help="which registered folders your agent may ask before reading")
    p.set_defaults(fn=cmd_access)
    p = sub.add_parser("connectors", help="which connectors your agent is missing, and how to add them")
    p.add_argument("--agent", choices=sorted(AGENTS), help="the agent you're in (default: every one installed)")
    p.set_defaults(fn=cmd_connectors)
    p = sub.add_parser("connector-add", help="list a connector the team's work (or yours) needs")
    p.add_argument("name")
    p.add_argument("--workspace", help="the team's list, in that workspace's sources.md")
    p.add_argument("--mine", action="store_true", help="yours only, in me/connectors.md")
    p.add_argument("--url", help="its MCP server address")
    p.add_argument("--how", help="how to connect it, when there's no address to add")
    p.add_argument("--what", help="what it's for")
    p.set_defaults(fn=cmd_connector_add)
    p = sub.add_parser("connector-remove", help="take a connector off a list")
    p.add_argument("name")
    p.add_argument("--workspace")
    p.add_argument("--mine", action="store_true")
    p.set_defaults(fn=cmd_connector_remove)
    return ap


def main(argv=None) -> int:
    ap = build_parser()
    a = ap.parse_args(argv)
    if not getattr(a, "fn", None):
        ap.print_help()
        return 0
    try:
        return a.fn(a)
    except (UserError, tasks.UserError) as e:
        print(f"sources.py: {e}", file=sys.stderr)
        return 2
    except OSError as e:
        print(f"sources.py: {e.strerror or e}" + (f": {e.filename}" if e.filename else ""), file=sys.stderr)
        return 2


def self_test() -> int:
    import contextlib
    import io
    import shutil
    import tempfile
    global CHANGES_LIMIT
    real, real_limit = tasks.REPO, CHANGES_LIMIT
    tmp = Path(tempfile.mkdtemp(prefix="marty-sources-test-")).resolve()
    tasks.REPO = tmp / "marty"
    data = tmp / "data"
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
            try:
                rc = main(list(argv))
            except SystemExit as e:
                rc = e.code
        return rc, buf.getvalue()

    try:
        ws = tasks.REPO / "workspaces" / "acme"
        proj = ws / "projects" / "app"
        (proj / "sources").mkdir(parents=True)
        (ws / "workspace.md").write_text("# Workspace: Acme\n\n- key: ACME\n", encoding="utf-8")
        (proj / "project.md").write_text("# Project: App\n\n- key: APP\n", encoding="utf-8")
        reg = proj / "sources" / "registry.md"
        reg.write_text(
            "# Sources — App\n\n## Slack\n- type: slack, id: {channel-id}, name: {#channel}, lookback: 7d, look-for: {x}\n"
            "- type: slack, id: C123, name: #app-launch, lookback: 7d, look-for: blockers, sign-off\n\n"
            "## Local folders\n- type: folder, path: {~/path/to/folder}, name: {short name}, what: {what}, use-when: {topics}, watch: no\n",
            encoding="utf-8")
        (proj / "sources" / "state.md").write_text("# Source State — App\n\nLast pull: never\n\n## Watermarks\n- C123: never\n",
                                                   encoding="utf-8")
        (ws / "sources.md").write_text("# Sources — Acme\n\n## Calendar (example)\n- calendar: primary, priority: high\n\n"
                                       "## How Marty Uses This\n\nProse.\n", encoding="utf-8")
        (data / "interviews").mkdir(parents=True)
        (data / "node_modules" / "junk").mkdir(parents=True)
        (data / "README.md").write_text("# Research\nInterview notes and survey exports.\n", encoding="utf-8")
        (data / "interviews" / "dana.md").write_text("pricing feels high\n", encoding="utf-8")
        (data / "survey.csv").write_text("a,b\n1,2\n", encoding="utf-8")
        (data / "node_modules" / "junk" / "x.js").write_text("//", encoding="utf-8")

        e = parse_entry("- type: folder, path: ~/x, name: X, what: notes, exports, and decks, use-when: research, personas, watch: yes")
        check("parse keeps commas inside values", (e["what"], e["use-when"], e["watch"]),
              ("notes, exports, and decks", "research, personas", "yes"))
        check("template placeholders ignored", parse_entry("- type: folder, path: {~/p}, name: {n}"), None)
        check("prose ignored", parse_entry("- Marty reads these: on demand"), None)
        check("a real id with a leftover placeholder elsewhere still counts",
              (parse_entry("- channel-id: D0123, name: Sam DM, look-for: [what matters]") or {}).get("channel-id"), "D0123")
        check("a real path with brackets in it counts", (parse_entry("- type: folder, path: ~/Data/Board [2026], name: B") or {}).get("path"),
              "~/Data/Board [2026]")

        rc, out = run("add", "--to", "app", "--path", str(data), "--what", "interview notes, survey exports",
                      "--use-when", "user research, pricing feedback, personas", "--watch")
        check("add rc", rc, 0)
        text = reg.read_text(encoding="utf-8")
        check("add replaces the template example", "{~/path/to/folder}" in text, False)
        check("add writes the line under Local folders",
              text.index("## Local folders") < text.index("what: interview notes, survey exports"), True)
        check("add prints the access hint", "additionalDirectories" in out and "/add-dir" in out, True)
        rc, out = run("add", "--to", "app", "--path", str(data), "--what", "x", "--use-when", "y")
        check("duplicate path refused", rc, 2)
        rc, out = run("add", "--to", "app", "--path", str(tmp / "nope"), "--what", "x", "--use-when", "y")
        check("missing path refused", rc, 2)
        (tmp / "shared").mkdir()
        rc, out = run("add", "--to", "acme/", "--path", str(tmp / "shared"), "--name", "Brand assets",
                      "--what", "logos and fonts", "--use-when", "brand, design")
        ws_text = (ws / "sources.md").read_text(encoding="utf-8")
        check("workspace add lands before the How section",
              ws_text.index("## Local folders") < ws_text.index("## How Marty Uses This"), True)

        # brackets and braces in real entries survive later adds (M2)
        for d in ("Board [2026]", "plain", "later", "logs"):
            (tmp / d).mkdir()
        rc, out = run("add", "--to", "app", "--path", str(tmp / "Board [2026]"), "--what", "board minutes", "--use-when", "board")
        rc, out = run("list", "--to", "app")
        check("a folder with [..] in its path is listed", "Board [2026]" in out, True)
        rc, out = run("add", "--to", "app", "--path", str(tmp / "Board [2026]"), "--what", "x", "--use-when", "y")
        check("a folder with [..] in its path can't be registered twice", rc, 2)
        run("add", "--to", "app", "--path", str(tmp / "plain"), "--name", "Plain", "--what", "exports [CSV] and {raw} notes",
            "--use-when", "data")
        run("add", "--to", "app", "--path", str(tmp / "later"), "--what", "later", "--use-when", "later")
        text = reg.read_text(encoding="utf-8")
        check("a later add never deletes real entries with [..] or {..}", ("Board [2026]" in text, "name: Plain" in text), (True, True))
        rc, out = run("add", "--to", "app", "--path", str(tmp / "logs"), "--what", "server logs, type: archive", "--use-when", "incidents")
        rc, out = run("peek", "logs")
        check("', type:' inside a value can't re-type the folder", (rc, "what: server logs; type: archive" in out), (0, True))

        rc, out = run("list")
        check("list shows the folder with its status", "folder  data — " in out and "3 files" in out, True)
        check("list shows connector sources", "slack   #app-launch (C123) · lookback 7d" in out, True)
        rc, out = run("list", "--to", "nowhere")
        check("list --to an unknown target is an error", rc, 2)

        rc, out = run("peek", "data")
        check("peek reads the README", "Interview notes and survey exports." in out, True)
        check("peek skips node_modules", "node_modules" not in out and "x.js" not in out, True)
        check("peek counts types", "3 files" in out, True)

        # changes: watermarks, files that arrive with an old mtime (M8), --since mon (m10)
        rc, out = run("changes", "--to", "app")
        check("first look lists newest files", "first look (no watermark yet)" in out, True)
        rc, out = run("changes", "--to", "app", "--mark")
        st = (proj / "sources" / "state.md").read_text(encoding="utf-8")
        check("--mark writes the watermark", "- folder:data: " in st and "Last pull: never" not in st, True)
        cutoff = time.time()
        time.sleep(0.05)
        old = time.time() - 30 * 86400
        (data / "q3-board-deck.txt").write_text("copied with cp -p\n", encoding="utf-8")
        os.utime(data / "q3-board-deck.txt", (old, old))
        hits = [f.name for f, _ in changed_files(data, cutoff)]
        check("a new file that kept an old mtime still counts as new", hits, ["q3-board-deck.txt"])
        os.environ["MARTY_TODAY"] = "2026-12-12"  # a Saturday
        rc, out = run("changes", "--to", "app", "--since", "mon")
        check("--since mon means the last Monday", "since 2026-12-07T00:00" in out, True)
        os.environ.pop("MARTY_TODAY", None)

        # wrapped entries (m7)
        (tmp / "research").mkdir()
        with open(reg, "a", encoding="utf-8") as fh:
            fh.write(f"- type: folder, path: {tmp / 'research'}, name: Research data, what: survey exports and\n"
                     "  interview notes, use-when: user research, interviews, personas, watch: yes\n")
        rc, out = run("list", "--to", "app")
        check("a wrapped entry keeps its later fields", ("use-when: user research, interviews, personas · watched" in out), True)
        rc, out = run("remove", "Research data")
        check("remove takes the continuation line too", "interview notes, use-when" in reg.read_text(encoding="utf-8"), False)

        # set (watch toggle)
        rc, out = run("set", "later", "--watch", "--what", "the later folder")
        text = reg.read_text(encoding="utf-8")
        check("set --watch updates the line in place", ("what: the later folder" in text and "name: later" in text,
                                                       re.search(r"name: later.*watch: yes", text) is not None), (True, True))
        rc, out = run("set", "later", "--no-watch")
        check("set --no-watch", re.search(r"name: later.*watch: no", reg.read_text(encoding="utf-8")) is not None, True)

        # links: a claude.ai document or artifact, a Figma file, any page
        with open(reg, "a", encoding="utf-8") as fh:
            fh.write("\n## Links\n- type: link, url: {https://…}, name: {short name}, what: {what it is}, use-when: {topics}\n")
        rc, out = run("add", "--to", "app", "--url", "https://claude.ai/public/artifacts/abc", "--name", "Prototype",
                      "--what", "the clickable prototype", "--use-when", "prototype, catalogue, screens")
        text = reg.read_text(encoding="utf-8")
        check("add --url writes the link under Links and drops the example",
              (rc, "- type: link, url: https://claude.ai/public/artifacts/abc, name: Prototype" in text, "{https://" in text,
               text.index("## Links") < text.index("name: Prototype")), (0, True, False, True))
        check("a link gets no folder access hint", "additionalDirectories" in out, False)
        rc, out = run("list", "--to", "app")
        check("list shows a link with its address",
              ("link    Prototype — https://claude.ai/public/artifacts/abc" in out, "what: the clickable prototype" in out),
              (True, True))
        refused = [run("add", "--to", "app", *bad, "--what", "x", "--use-when", "y")[0] for bad in (
            ["--url", "https://claude.ai/public/artifacts/abc", "--name", "Again"],
            ["--url", "claude.ai/x", "--name", "N1"],
            ["--url", "https://x.com/a,name:b", "--name", "N2"],
            ["--url", "https://x.com/z", "--name", "N3", "--watch"],
            ["--url", "https://x.com/y"],
            ["--url", "https://x.com/w", "--name", "Prototype"],
            ["--url", "https://x.com/v", "--path", str(data), "--name", "N4"],
            ["--name", "N5"])]
        check("add refuses a known link, a non-address, ', key:' in it, --watch, no name, a taken name, both, neither",
              refused, [2] * 8)
        rc, out = run("set", "prototype", "--what", "the v2 catalogue prototype")
        check("set changes a link in place, found by name in any case",
              (rc, "what: the v2 catalogue prototype" in reg.read_text(encoding="utf-8")), (0, True))
        rc, out = run("set", "Prototype", "--watch")
        check("set --watch on a link is refused", rc, 2)
        rc, out = run("peek", "Prototype")
        check("peek on a link says it's a link", (rc, "is a link" in out), (2, True))
        rc, out = run("changes", "--to", "app", "--since", "30d")
        check("changes ignores links", "Prototype" in out, False)
        rc, out = run("remove", "https://claude.ai/public/artifacts/abc")
        check("remove takes a link by its address", (rc, "Prototype" in reg.read_text(encoding="utf-8")), (0, False))

        # a real address may hold [..] or {..}: it's listed, and a later add never deletes it
        run("add", "--to", "app", "--url", "https://api.x.com/items?filter[status]=open", "--name", "Items",
            "--what", "open items", "--use-when", "items")
        run("add", "--to", "app", "--url", "https://x.com/later", "--name", "Later link", "--what", "l", "--use-when", "l")
        rc, out = run("list", "--to", "app")
        check("a link with [..] in its address is listed and survives a later add",
              ("filter[status]=open" in reg.read_text(encoding="utf-8"), "link    Items" in out), (True, True))
        rc, out = run("add", "--to", "app", "--url", "HTTPS://API.X.COM/items?filter[status]=open/", "--name", "Twin",
                      "--what", "x", "--use-when", "y")
        check("the same address in another case, or with a trailing slash, is a duplicate", rc, 2)
        rc, out = run("remove", "https://API.x.com/items?filter[status]=open")
        check("remove finds a link whatever the host's case", (rc, "name: Items" in reg.read_text(encoding="utf-8")), (0, False))
        rc, out = run("remove", "https://nowhere.example/x")
        check("an unknown address is 'not registered', not 'a link, not a folder'", (rc, "isn't registered" in out), (2, True))
        run("add", "--to", "app", "--url", "https://x.com/trail,", "--name", "Trail", "--what", "t", "--use-when", "t")
        rc, out = run("add", "--to", "app", "--url", "https://x.com/trail,", "--name", "Trail 2", "--what", "t", "--use-when", "t")
        check("a trailing comma isn't stored, so the same address pasted again is a duplicate", rc, 2)
        (tmp / "later link").mkdir()
        rc, out = run("add", "--to", "app", "--path", str(tmp / "later link"), "--what", "x", "--use-when", "y")
        check("a folder can't take a link's name", rc, 2)
        rc, out = run("set", "https://x.com/later", "--name", "plain")
        check("set --name refuses a name already registered", (rc, "already registered" in out), (2, True))
        rc, out = run("set", "https://x.com/later", "--name", "")
        check("set refuses to leave a link without a name", (rc, "needs a --name" in out), (2, True))
        run("remove", "https://x.com/later")
        run("remove", "https://x.com/trail")
        with open(reg, "a", encoding="utf-8") as fh:
            fh.write("- type: link, link: https://x.com/handwritten, name: By hand, what: h, use-when: h\n")
        rc, out = run("list", "--to", "app")
        check("a hand-written link using link: shows its address", "link    By hand — https://x.com/handwritten" in out, True)
        run("remove", "https://x.com/handwritten")

        # workspace-level watched folders are part of the default changes run (m11)
        (tmp / "wsw").mkdir()
        run("add", "--to", "acme/", "--path", str(tmp / "wsw"), "--what", "w", "--use-when", "w", "--watch")
        (tmp / "wsw" / "a.txt").write_text("x", encoding="utf-8")
        rc, out = run("changes")
        check("changes includes a workspace's watched folders", "wsw" in out and "(acme/)" in out, True)
        run("changes", "--to", "acme/", "--mark")
        check("a workspace watermark lives in sources-state.md", (ws / "sources-state.md").exists(), True)

        # the scan cap is reported (m12)
        CHANGES_LIMIT = 2
        rc, out = run("changes", "--to", "app", "--since", "30d")
        check("changes says when its scan stopped early", "scan stopped at 2 files" in out, True)
        CHANGES_LIMIT = real_limit

        # symlink loops never crash (m9)
        loop = tmp / "loopA"
        os.symlink(str(loop), str(loop))
        rc, out = run("add", "--to", "app", "--path", str(loop), "--what", "x", "--use-when", "y")
        check("adding a symlink loop is a clean error", (rc, "Traceback" in out), (2, False))
        with open(reg, "a", encoding="utf-8") as fh:
            fh.write(f"- type: folder, path: {loop}, name: Loopy, what: x, use-when: y, watch: no\n")
        rc, out = run("peek", str(tmp / "plain"))
        check("a registered loop doesn't break peek of another folder", (rc, "Traceback" in out), (0, False))

        rc, out = run("access")
        check("access exits 1 when a registered folder is missing", (rc, "MISSING  Loopy" in out), (1, True))
        reg.write_text("\n".join(l for l in reg.read_text(encoding="utf-8").splitlines() if "Loopy" not in l) + "\n",
                       encoding="utf-8")
        rc, out = run("access")
        check("access exits 0 when the only issue is a setting (advice, not an error)",
              (rc, "Not readable without asking" in out), (0, True))
        (tasks.REPO / ".claude").mkdir()
        (tasks.REPO / ".claude" / "settings.local.json").write_text(
            json.dumps({"permissions": {"additionalDirectories": [str(tmp)]}}), encoding="utf-8")
        rc, out = run("access")
        check("access ok once added", (rc, out.strip().startswith("ok:")), (0, True))

        rc, out = run("remove", "Brand assets")
        check("remove", "Brand assets" not in (ws / "sources.md").read_text(encoding="utf-8"), True)
        rc, out = run("peek", "nothing-here")
        check("peek unknown fails", rc, 2)

        # connectors: the team's list, yours, and what each agent on this computer has
        saved_env = {k: os.environ.get(k) for k in ("HOME", "CLAUDE_CONFIG_DIR", "CODEX_HOME")}
        home = tmp / "home"
        (home / ".codex").mkdir(parents=True)
        (home / ".gemini").mkdir()
        os.environ["HOME"] = str(home)
        for k in ("CLAUDE_CONFIG_DIR", "CODEX_HOME"):
            os.environ.pop(k, None)
        try:
            rc, out = run("connectors", "--agent", "claude")
            check("connectors with none listed says how to list one", (rc, "No connectors listed yet" in out), (0, True))
            (ws / "team.md").write_text("## Members\n\n- Kim Park\n- Jo Lee\n", encoding="utf-8")
            rc, out = run("connector-add", "linear", "--workspace", "acme", "--url", "https://mcp.linear.app/mcp",
                          "--what", "engineering issues")
            rc2, _ = run("connector-add", "slack", "--workspace", "acme", "--url", "https://mcp.slack.com/mcp",
                         "--what", "decisions in #ops")
            rc3, _ = run("connector-add", "google-calendar", "--mine", "--how", "turn on Google Calendar in your agent's "
                         "connectors", "--what", "my meetings")
            text = (ws / "sources.md").read_text(encoding="utf-8")
            check("connector-add lists the team's in the workspace's sources.md, and yours in me/connectors.md",
                  (rc, rc2, rc3, "shared with the team" in out, "- connector: linear, url: https://mcp.linear.app/mcp" in text,
                   "## Calendar (example)" in text,
                   "connector: google-calendar" in (tasks.REPO / "me" / "connectors.md").read_text(encoding="utf-8")),
                  (0, 0, 0, True, True, True, True))
            rc, out = run("connector-add", "linear", "--workspace", "acme", "--url", "https://mcp.linear.app/mcp",
                          "--what", "engineering issues, team ENG")
            check("connector-add again updates the line instead of adding a second",
                  ((ws / "sources.md").read_text(encoding="utf-8").count("connector: linear"), "team ENG" in
                   (ws / "sources.md").read_text(encoding="utf-8")), (1, True))
            (ws / "sources.md").write_text((ws / "sources.md").read_text(encoding="utf-8")
                                           + "- connector: {name}, url: {https://…}, what: {what it's for}\n", encoding="utf-8")
            (home / ".claude.json").write_text(json.dumps({"mcpServers": {"Linear": {"type": "http", "url": "https://mcp.linear.app/mcp"}}}),
                                               encoding="utf-8")
            (home / ".codex" / "config.toml").write_text('model = "x"\n\n[mcp_servers.work-chat]\nurl = "https://mcp.slack.com/mcp"\n',
                                                        encoding="utf-8")
            rc, out = run("connectors", "--agent", "claude")
            check("connectors: what Claude Code has, what's missing, and the exact step to add it",
                  (rc, "ok      linear" in out, "MISSING slack" in out,
                   "claude mcp add --transport http --scope user slack https://mcp.slack.com/mcp" in out,
                   "MISSING google-calendar" in out, "turn on Google Calendar" in out, "{name}" in out, "claude.ai" in out),
                  (0, True, True, True, True, True, False, True))
            rc, out = run("connectors", "--agent", "codex")
            check("connectors: Codex matches a server by its address, and gives Codex's steps",
                  ("ok      slack" in out, "MISSING linear" in out, "codex mcp login linear" in out), (True, True, True))
            (home / ".gemini" / "settings.json").write_text(json.dumps({"mcpServers": {"google_calendar": {"httpUrl": "https://x"}}}),
                                                            encoding="utf-8")
            rc, out = run("connectors", "--agent", "gemini")
            check("connectors: Gemini's steps, and - and _ count as the same name",
                  ("ok      google-calendar" in out, "gemini mcp add --transport http linear" in out), (True, True))
            rc, out = run("connector-add", "Microsoft 365", "--mine", "--how", "turn it on in your agent")
            check("connector-add turns a display name into its slug",
                  (rc, "connector: microsoft-365" in (tasks.REPO / "me" / "connectors.md").read_text(encoding="utf-8")),
                  (0, True))
            rc, out = run("connector-remove", "slack", "--workspace", "acme")
            rc2, out2 = run("connector-add", "x", "--url", "https://x")
            check("connector-remove, and connector-add needs a place", (rc, "connector: slack" in
                  (ws / "sources.md").read_text(encoding="utf-8"), rc2), (0, False, 2))
        finally:
            for k, v in saved_env.items():
                if v is None:
                    os.environ.pop(k, None)
                else:
                    os.environ[k] = v
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
        tasks.REPO = real
        CHANGES_LIMIT = real_limit
        os.environ.pop("MARTY_TODAY", None)
    print(f"\n{passed} passed, {failed} failed")
    return 1 if failed else 0


if __name__ == "__main__":
    if "--self-test" in sys.argv:
        sys.exit(self_test())
    sys.exit(main())
