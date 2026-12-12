#!/usr/bin/env python3
"""Copy a Marty template into place and fill its placeholders. Never overwrites.

    python3 tools/scaffold.py me --name "Dana Reyes"
    python3 tools/scaffold.py workspace acme --name "Acme" [--kind company] [--key ACME]
    python3 tools/scaffold.py project acme website-refresh --name "Website Refresh"
                              [--key WEB] [--goal "..."] [--target 2027-01-31]
    python3 tools/scaffold.py week [--date 2026-12-14]
    python3 tools/scaffold.py workstream acme/website-refresh pricing --name "Pricing"
                              [--triggers "price, discount"] [--state "..."]
    python3 tools/scaffold.py person acme dana-reyes --name "Dana Reyes" [--role "VP Sales"]

`me` fills in whichever me/ files are missing. `week` creates the week's file in
me/weeks/ (one per person, with a section per workspace under Plan and Review),
or prints the existing one; an old workspace argument (`week acme`) is accepted
and ignored. Everything else refuses (exit 1) when the destination exists.

Templates come from tools/templates/, beside this script. A file at the same
path under me/templates/ wins over it, and extra files there are copied too, so
you can customise without editing tracked files. Placeholders: {Name} {slug} {KEY} {Workspace}
{workspace} {kind} {date} {YYYY} {ww} {monday} {sunday} {firstname}
{firstname-lastname} {person-cmd}; [client] becomes the name in me/settings.md
once it's set. Prints every path it creates. Self-test:
python3 tools/scaffold.py --self-test
"""
from __future__ import annotations

import argparse
import datetime as dt
import re
import shutil
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import tasks  # noqa: E402  (shared repo discovery, keys, dates)

REPO = tasks.REPO

WS = ("workspaces", "{workspace}")
PROJ = WS + ("projects", "{project}")
EACH_WS_RE = re.compile(r"^<!-- one section per workspace -->[ \t]*\n(.*?)^<!-- end -->[ \t]*\n?", re.M | re.S)


def templates_root() -> Path:
    """tools/templates/, beside this script. Missing means an incomplete checkout or copy: refuse,
    rather than report success having created nothing."""
    root = REPO / "tools" / "templates"
    if not root.is_dir():
        raise Refuse(f"no templates at {rel(root)}/ (is this checkout complete? `git status` shows what's missing)")
    return root


def tmpl(*parts: str) -> Path:
    """tools/templates mirrors the real tree: me/, and workspaces/{workspace}/ with its people/
    and projects/{project}/ inside. Names in {braces} are per-item templates. A file at the same
    path under me/templates/ wins."""
    own = REPO.joinpath("me", "templates", *parts)
    return own if own.is_file() else templates_root().joinpath(*parts)


def template_files(*parts: str) -> dict:
    """{relative path: source} for a template folder: tools/templates/ first, then me/templates/
    (which overrides a file at the same path and may add files of its own)."""
    out = {}
    for root in (templates_root().joinpath(*parts), REPO.joinpath("me", "templates", *parts)):
        if root.is_dir():
            for p in sorted(root.rglob("*")):
                if p.is_file():
                    out[p.relative_to(root)] = p
    return out


class Refuse(Exception):
    pass


def slugify(name: str) -> str:
    s = re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")
    if not s:
        raise Refuse(f"can't make a folder name from '{name}'")
    return s


def client_name(given: str | None = None) -> str | None:
    """What Marty calls [client]: --name when given, else `name:` in me/settings.md once it's set."""
    name = " ".join((given or "").split()) or tasks.settings().get("name", "").strip()
    return name if name and "[" not in name else None


def fill(text: str, values: dict, client: str | None = None) -> str:
    """One pass, so a value that itself contains {date} or [client] is left as typed."""
    alts = []
    if values:
        alts.append(r"\{(" + "|".join(re.escape(k) for k in sorted(values, key=len, reverse=True)) + r")\}")
    if client:
        alts.append(r"\[client\]")
    if not alts:
        return text
    return re.sub("|".join(alts), lambda m: client if m.group(0) == "[client]" else values[m.group(1)], text)


def copy_tree(parts: tuple, dest: Path, values: dict, client: str | None = None,
              skip=("_README.md", ".gitkeep")) -> list:
    """Copy the template's shared files. Per-item templates (any path part in {braces}, like
    projects/{project}/ or people/{firstname-lastname}.md) are left for their own commands, and a
    folder is only created when a file lands in it."""
    base = templates_root().joinpath(*parts)  # a missing or partial copy refuses instead of creating nothing
    if not any(p.is_file() and p.name not in skip and "{" not in p.relative_to(base).as_posix() for p in base.rglob("*")):
        raise Refuse(f"no templates at {rel(base)}/ (is this checkout complete?)")
    created = []
    for rel_path, src in sorted(template_files(*parts).items()):
        if src.name in skip or any("{" in part for part in rel_path.parts):
            continue
        target = dest / rel_path
        if target.exists() or target.is_symlink():  # never write through a (dangling) link
            continue
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(fill(src.read_text(encoding="utf-8"), values, client), encoding="utf-8")
        created.append(target)
    return created


def taken_keys() -> set:
    return {c.key for c in tasks.containers(include_archived=True)}


def pick_key(name: str, wanted: str | None) -> str:
    taken = taken_keys()
    if wanted:
        k = wanted.upper()
        if not re.fullmatch(r"[A-Z][A-Z0-9]{0,9}", k):
            raise Refuse(f"key '{wanted}' must be 1-10 capitals/digits, starting with a letter")
        if k in taken:
            raise Refuse(f"key {k} is already used by another project or workspace (archived ones count)")
        return k
    words = [w for w in re.split(r"[^A-Za-z0-9]+", name) if w]
    first = re.sub(r"^[0-9]+", "", words[0] if words else "").upper()
    for cand in (first[:3], tasks.derive_key(name), first[:4], first[:2]):
        if cand and re.fullmatch(r"[A-Z][A-Z0-9]{0,9}", cand) and cand not in taken:
            return cand
    base, n = (first[:3] or "P"), 2
    while f"{base}{n}" in taken:
        n += 1
    return f"{base}{n}"


def rel(p: Path) -> str:
    try:
        return str(p.relative_to(REPO))
    except ValueError:
        return str(p)


def ws_dir(slug: str) -> Path:
    d = REPO / "workspaces" / slug
    if not (d / "workspace.md").exists():
        raise Refuse(f"no workspace '{slug}' (create it with: scaffold.py workspace {slug} --name ...)")
    return d


def ws_name(slug: str) -> str:
    return tasks.read_meta(ws_dir(slug) / "workspace.md")[1] or slug


def cmd_me(a) -> list:
    dest = REPO / "me"
    created = copy_tree(("me",), dest, {"date": tasks.today().isoformat()}, client_name(a.name))
    (dest / "people").mkdir(parents=True, exist_ok=True)
    settings = dest / "settings.md"
    if a.name and settings.exists():
        text = settings.read_text(encoding="utf-8")
        new = re.sub(r"^(- name:)\s*\[client\]", lambda m: f"{m.group(1)} {a.name.strip()}", text, count=1, flags=re.M)
        if new != text:
            settings.write_text(new, encoding="utf-8")
    return created


def cmd_workspace(a) -> list:
    slug = slugify(a.slug)
    dest = REPO / "workspaces" / slug
    if dest.exists():
        raise Refuse(f"{rel(dest)} already exists")
    name = a.name or slug.replace("-", " ").title()
    values = {"Name": name, "slug": slug, "KEY": pick_key(name, a.key), "kind": a.kind or "other",
              "date": tasks.today().isoformat(), "Workspace": name, "workspace": slug}
    return copy_tree(WS, dest, values, client_name())


GOAL_PLACEHOLDER_RE = re.compile(r"^\{One sentence: what this project delivers[^\n]*\}$", re.M)


def cmd_project(a) -> list:
    ws = slugify(a.ws)
    wdir = ws_dir(ws)
    slug = slugify(a.slug)
    dest = wdir / "projects" / slug
    if dest.exists():
        raise Refuse(f"{rel(dest)} already exists")
    target = None
    if a.target:  # checked before anything is written, so a bad date leaves nothing behind
        target = tasks.parse_date(a.target, prefer="future")
        if not target:
            raise Refuse(f"can't read target date '{a.target}'")
    name = a.name or slug.replace("-", " ").title()
    values = {"Name": name, "slug": slug, "KEY": pick_key(name, a.key), "Workspace": ws_name(ws),
              "workspace": ws, "date": tasks.today().isoformat()}
    created = copy_tree(PROJ, dest, values, client_name())
    (dest / "sources" / "pulled").mkdir(parents=True, exist_ok=True)
    pm = dest / "project.md"
    if pm.exists() and (a.goal or target):
        text = pm.read_text(encoding="utf-8")
        goal = " ".join((a.goal or "").split())
        if goal:
            new = GOAL_PLACEHOLDER_RE.sub(lambda m: goal, text, count=1)
            if new == text:  # a customised template without the placeholder line
                new = re.sub(r"^## Goal[ \t]*\n", lambda m: m.group(0) + "\n" + goal + "\n", text, count=1, flags=re.M)
            if new == text:
                print(f"note: no '## Goal' in {rel(pm)}; add the goal by hand")
            text = new
        if target:
            text = re.sub(r"^- target: none", lambda m: f"- target: {target.isoformat()}", text, count=1, flags=re.M)
        pm.write_text(text, encoding="utf-8")
    return created


def iso_week(d: dt.date):
    y, w, _ = d.isocalendar()
    return y, w


def cmd_week(a) -> list:
    if getattr(a, "ws", None):
        print(f"note: week files are per person now (me/weeks/), with a section per workspace; "
              f"the workspace argument '{a.ws}' is ignored", file=sys.stderr)
    d = tasks.parse_date(a.date) if a.date else tasks.today()
    if not d:
        raise Refuse(f"can't read date '{a.date}'")
    y, w = iso_week(d)
    name = f"{y}-W{w:02d}.md"
    dest = REPO / "me" / "weeks" / name
    if dest.exists():
        print(f"exists: {rel(dest)}")
        return []
    src = tmpl("me", "weeks", "{YYYY}-W{ww}.md")
    if not src.is_file():
        raise Refuse(f"no week template at {rel(src)}")
    monday = d - dt.timedelta(days=d.weekday())
    text = fill(src.read_text(encoding="utf-8"),
                {"YYYY": str(y), "ww": f"{w:02d}", "date": d.isoformat(), "monday": monday.isoformat(),
                 "sunday": (monday + dt.timedelta(days=6)).isoformat()}, client_name())
    wss = [(c.name, c.slug) for c in tasks.containers() if c.kind == "workspace"] or [("All work", "")]
    text = EACH_WS_RE.sub(lambda m: "".join(fill(m.group(1), {"Workspace": n, "workspace": s}) for n, s in wss), text)
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_text(text, encoding="utf-8")
    older = sorted((REPO / "workspaces").glob(f"*/weeks/{name}"))
    if older:
        print("note: this week also has a file from the older per-workspace layout: "
              + ", ".join(rel(p) for p in older))
    return [dest]


def cmd_workstream(a) -> list:
    ws, _, proj = a.project.partition("/")
    if not proj:
        raise Refuse("give the project as ws/project")
    pdir = ws_dir(slugify(ws)) / "projects" / slugify(proj)
    if not (pdir / "project.md").exists():
        raise Refuse(f"no project {a.project}")
    slug = slugify(a.slug)
    dest = pdir / "workstreams" / f"{slug}.md"
    if dest.exists():
        raise Refuse(f"{rel(dest)} already exists")
    name = a.name or slug.replace("-", " ").title()
    text = tmpl(*PROJ, "workstreams", "{workstream}.md").read_text(encoding="utf-8")
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_text(fill(text, {"Name": name, "slug": slug, "date": tasks.today().isoformat()}, client_name()),
                    encoding="utf-8")
    km = pdir / "knowledge-map.md"
    placed = False
    if km.exists():
        lines = km.read_text(encoding="utf-8").splitlines()
        row = f"| {name} | {a.state or '—'} | {a.triggers or '—'} | `workstreams/{slug}.md` | |"
        start = next((i for i, l in enumerate(lines) if l.strip().lower() == "## active"), None)
        if start is not None:
            end = next((i for i in range(start + 1, len(lines)) if lines[i].startswith("## ")), len(lines))
            last_row = max((i for i in range(start, end) if lines[i].strip().startswith("|")), default=None)
            if last_row is not None:
                lines.insert(last_row + 1, row)
                km.write_text("\n".join(lines) + "\n", encoding="utf-8")
                placed = True
    if not placed:
        print(f"note: no '## Active' table in {rel(km)}; add the workstream's row by hand")
    return [dest]


def cmd_person(a) -> list:
    me_person = a.ws == "me"
    ws = "me" if me_person else slugify(a.ws)
    base = REPO / "me" if me_person else ws_dir(ws)
    slug = slugify(a.slug)
    if "-" not in slug:
        raise Refuse("person files are firstname-lastname.md, so two people with one first name never collide")
    dest = base / "people" / f"{slug}.md"
    if dest.exists():
        raise Refuse(f"{rel(dest)} already exists")
    name = a.name or slug.replace("-", " ").title()
    values = {"Name": name, "slug": slug, "firstname-lastname": slug, "firstname": slug.split("-")[0],
              "workspace": ws, "Workspace": "me" if me_person else ws_name(ws), "date": tasks.today().isoformat(),
              "person-cmd": f"python3 tools/tasks.py person {slug}" + ("" if me_person else f" --workspace {ws}")}
    text = tmpl(*WS, "people", "{firstname-lastname}.md").read_text(encoding="utf-8")
    dest.parent.mkdir(parents=True, exist_ok=True)
    body = fill(text, values, client_name())
    body = re.sub(r"\A(# [^\n]*\n)\n> .*?\n\n", r"\1\n", body, count=1, flags=re.S)  # drop the how-to note
    dest.write_text(body, encoding="utf-8")
    index = base / "people" / "index.md"
    line = f"- [{name}]({slug}.md): {a.role or 'role?'}"
    if index.exists():
        text = index.read_text(encoding="utf-8")
        if f"({slug}.md)" not in text:
            index.write_text(text.rstrip("\n") + "\n" + line + "\n", encoding="utf-8")
    else:
        index.write_text(f"# People\n\n{line}\n", encoding="utf-8")
    return [dest]


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="scaffold.py", description=__doc__.split("\n\n")[0])
    sub = ap.add_subparsers(dest="cmd")
    p = sub.add_parser("me")
    p.add_argument("--name")
    p.set_defaults(fn=cmd_me)
    p = sub.add_parser("workspace")
    p.add_argument("slug")
    p.add_argument("--name")
    p.add_argument("--kind")
    p.add_argument("--key")
    p.set_defaults(fn=cmd_workspace)
    p = sub.add_parser("project")
    p.add_argument("ws")
    p.add_argument("slug")
    p.add_argument("--name")
    p.add_argument("--key")
    p.add_argument("--goal")
    p.add_argument("--target")
    p.set_defaults(fn=cmd_project)
    p = sub.add_parser("week", help="this week's file in me/weeks/ (--date next-mon plans the coming week)")
    p.add_argument("ws", nargs="?", help="ignored: week files are per person now")
    p.add_argument("--date")
    p.set_defaults(fn=cmd_week)
    p = sub.add_parser("workstream")
    p.add_argument("project", help="ws/project")
    p.add_argument("slug")
    p.add_argument("--name")
    p.add_argument("--triggers")
    p.add_argument("--state")
    p.set_defaults(fn=cmd_workstream)
    p = sub.add_parser("person")
    p.add_argument("ws", help="workspace slug, or me")
    p.add_argument("slug", help="firstname-lastname")
    p.add_argument("--name")
    p.add_argument("--role")
    p.set_defaults(fn=cmd_person)
    a = ap.parse_args(argv)
    if not getattr(a, "fn", None):
        ap.print_help()
        return 0
    try:
        for path in a.fn(a):
            print(f"created: {rel(path)}")
    except Refuse as e:
        print(f"scaffold.py: {e}", file=sys.stderr)
        return 1
    except OSError as e:
        print(f"scaffold.py: {e.strerror or e}" + (f": {e.filename}" if e.filename else ""), file=sys.stderr)
        return 1
    return 0


def self_test() -> int:
    import contextlib
    import io
    import os
    global REPO
    real = REPO
    tmp = Path(tempfile.mkdtemp(prefix="marty-scaffold-test-")).resolve()
    shutil.copytree(real / "tools" / "templates", tmp / "tools" / "templates")
    REPO = tasks.REPO = tmp
    tasks._SETTINGS_CACHE.clear()
    os.environ["MARTY_TODAY"] = "2026-12-14"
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

    try:
        rc, out = run("me", "--name", "Dana Reyes")
        check("me rc", rc, 0)
        check("me name set", "- name: Dana Reyes" in (tmp / "me" / "settings.md").read_text(), True)
        check("me files", {"decisions.md", "ideas", "me.md", "north-star.md", "open-threads.md", "people",
                           "settings.md", "values.md"} <= {p.name for p in (tmp / "me").iterdir()}, True)
        check("me: [client] becomes the name", any("[client]" in p.read_text() for p in (tmp / "me").rglob("*.md")), False)
        check("me: no week file until asked", (tmp / "me" / "weeks").exists(), False)
        (tmp / "me" / "me.md").write_text("mine\n")
        rc, out = run("me")
        check("me never overwrites", (tmp / "me" / "me.md").read_text(), "mine\n")

        rc, out = run("workspace", "Acme Corp", "--name", "Acme", "--kind", "company")
        check("workspace slug", (tmp / "workspaces" / "acme-corp" / "workspace.md").exists(), True)
        wtext = (tmp / "workspaces" / "acme-corp" / "workspace.md").read_text()
        check("workspace key + kind", ("- key: ACM " in wtext or "- key: ACM\n" in wtext, "- kind: company" in wtext), (True, True))
        check("workspace no leftover placeholders", re.findall(r"\{(?:Name|KEY|kind|slug)\}|\[client\]", "".join(
            p.read_text() for p in (tmp / "workspaces" / "acme-corp").rglob("*.md"))), [])
        rc, out = run("workspace", "acme-corp")
        check("workspace refuses overwrite", rc, 1)

        rc, out = run("project", "acme-corp", "website-refresh", "--name", "Website Refresh",
                      "--goal", "Relaunch the site before the January campaign.", "--target", "01-31")
        pdir = tmp / "workspaces" / "acme-corp" / "projects" / "website-refresh"
        ptext = (pdir / "project.md").read_text()
        check("project goal", "Relaunch the site before the January campaign." in ptext, True)
        check("project target", "- target: 2027-01-31" in ptext, True)
        check("project key WEB", "- key: WEB " in ptext or "- key: WEB\n" in ptext, True)
        check("project skips _README", (pdir / "_README.md").exists(), False)
        check("project pulled dir", (pdir / "sources" / "pulled").is_dir(), True)
        rc, out = run("project", "acme-corp", "website-redo", "--name", "Website Redo")
        check("second key avoids WEB", "- key: WR" in (tmp / "workspaces" / "acme-corp" / "projects" / "website-redo" / "project.md").read_text(), True)
        rc, out = run("project", "acme-corp", "x", "--key", "WEB")
        check("taken key refused", rc, 1)
        rc, out = run("project", "nope", "x")
        check("missing workspace refused", rc, 1)
        rc, out = run("project", "acme-corp", "tools", "--name", "Tools", "--goal", r"Ship v2 \o/ to C:\Users\1")
        check("a goal with backslashes is stored as typed", (rc, r"Ship v2 \o/ to C:\Users\1" in
              (tmp / "workspaces" / "acme-corp" / "projects" / "tools" / "project.md").read_text()), (0, True))
        rc, out = run("project", "acme-corp", "later", "--target", "someday")
        check("a bad --target leaves nothing behind", (rc, (tmp / "workspaces" / "acme-corp" / "projects" / "later").exists()),
              (1, False))
        rc, out = run("project", "acme-corp", "ops", "--name", "Ops {date} {KEY}")
        check("a name containing {date} is kept as typed", "# Project: Ops {date} {KEY}" in
              (tmp / "workspaces" / "acme-corp" / "projects" / "ops" / "project.md").read_text(), True)

        rc, out = run("week")
        wk = tmp / "me" / "weeks" / "2026-W51.md"
        wtx = wk.read_text() if wk.exists() else ""
        check("week file is per person, in me/weeks/", wk.exists(), True)
        check("week file names its dates", wtx.startswith("# Week 2026-W51 (2026-12-14 to 2026-12-20)"), True)
        check("week file has a section per workspace in Plan and Review", wtx.count("### Acme\n"), 2)
        check("week file has no template markers left", ("<!--" in wtx, "{Workspace}" in wtx), (False, False))
        rc, out = run("week", "acme-corp")
        check("an old workspace argument is accepted and ignored",
              (rc, "exists: me/weeks/2026-W51.md" in out, "ignored" in out), (0, True, True))
        run("week", "--date", "2026-12-28")
        run("week", "--date", "2027-01-04")
        check("ISO week 53 and the new year", ((tmp / "me" / "weeks" / "2026-W53.md").exists(),
                                               (tmp / "me" / "weeks" / "2027-W01.md").exists()), (True, True))
        rc, out = run("week", "--date", "next-mon")
        check("--date next-mon plans the coming week", (tmp / "me" / "weeks" / "2026-W52.md").exists(), True)

        rc, out = run("workstream", "acme-corp/website-refresh", "Pricing Page", "--triggers", "price, plans",
                      "--state", "Copy drafted")
        km = (pdir / "knowledge-map.md").read_text()
        check("workstream file", (pdir / "workstreams" / "pricing-page.md").exists(), True)
        check("knowledge-map row", "| Pricing Page | Copy drafted | price, plans | `workstreams/pricing-page.md` | |" in km, True)
        check("row lands in Active, before Closed", km.index("pricing-page") < km.index("## Closed"), True)
        (pdir / "knowledge-map.md").write_text("# Knowledge Map\n\n(renamed sections)\n")
        rc, out = run("workstream", "acme-corp/website-refresh", "Billing")
        check("workstream says so when there's no Active table", "add the workstream's row by hand" in out, True)

        rc, out = run("person", "acme-corp", "dana-reyes", "--name", "Dana Reyes", "--role", "VP Sales")
        person = (tmp / "workspaces" / "acme-corp" / "people" / "dana-reyes.md")
        check("person file", person.exists(), True)
        check("person index", "- [Dana Reyes](dana-reyes.md): VP Sales" in
              (tmp / "workspaces" / "acme-corp" / "people" / "index.md").read_text(), True)
        check("person how-to note dropped", any(l.startswith(">") for l in person.read_text().splitlines()[:8]), False)
        check("person placeholders filled", re.findall(r"\{(?:firstname|firstname-lastname|slug|workspace|person-cmd)\}",
                                                        person.read_text()), [])
        rc, out = run("person", "acme-corp", "dana")
        check("first-name-only refused", rc, 1)
        rc, out = run("person", "me", "sam-ortiz", "--name", "Sam Ortiz", "--role", "mentor")
        check("cross-workspace person", (tmp / "me" / "people" / "sam-ortiz.md").exists(), True)

        own = tmp / "me" / "templates" / "workspaces" / "{workspace}"
        (own / "projects" / "{project}").mkdir(parents=True)
        (own / "workspace.md").write_text("# Workspace: {Name}\n\n- key: {KEY}\n\nMy own layout.\n")
        (own / "projects" / "{project}" / "risks.md").write_text("# Risks — {Name}\n")
        run("workspace", "beta", "--name", "Beta")
        run("project", "beta", "launch", "--name", "Launch")
        check("me/templates overrides a template file", "My own layout." in (tmp / "workspaces" / "beta" / "workspace.md").read_text(), True)
        check("me/templates can add a file", (tmp / "workspaces" / "beta" / "projects" / "launch" / "risks.md").read_text(),
              "# Risks — Launch\n")
        check("tools/templates still fill the rest", (tmp / "workspaces" / "beta" / "tasks.md").exists(), True)

        (tmp / "elsewhere").mkdir()
        (tmp / "workspaces" / "gamma").mkdir()
        (tmp / "workspaces" / "gamma" / "tasks.md").symlink_to(tmp / "elsewhere" / "nothing-here.md")
        made = copy_tree(WS, tmp / "workspaces" / "gamma", {"Name": "Gamma", "KEY": "GAM", "kind": "other", "slug": "gamma"})
        check("copy_tree never writes through a dangling symlink",
              ((tmp / "elsewhere" / "nothing-here.md").exists(), any(p.name == "tasks.md" for p in made)), (False, False))

        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            tasks.main(["add", "--to", "website-refresh", "First", "task"])
        check("tasks.py sees the new project", buf.getvalue().split()[3], "WEB-1")

        own_person = tmp / "me" / "templates" / "workspaces" / "{workspace}" / "people" / "{firstname-lastname}.md"
        own_person.parent.mkdir(parents=True, exist_ok=True)
        own_person.write_text("# {Name}\n\nMY PERSON LAYOUT\n")
        run("person", "beta", "kai-moss", "--name", "Kai Moss")
        check("me/templates overrides a single-file template (tmpl)",
              "MY PERSON LAYOUT" in (tmp / "workspaces" / "beta" / "people" / "kai-moss.md").read_text(), True)
        (tmp / "tools" / "templates" / "workspaces").rename(tmp / "tools" / "workspaces-moved")
        rc, out = run("workspace", "epsilon", "--name", "Epsilon")
        check("partial tools/templates/: refuses and creates nothing",
              (rc, "no templates at tools/templates/workspaces/{workspace}/" in out, (tmp / "workspaces" / "epsilon").exists()),
              (1, True, False))
        (tmp / "tools" / "workspaces-moved").rename(tmp / "tools" / "templates" / "workspaces")
        (tmp / "tools" / "templates").rename(tmp / "tools" / "templates-moved")
        rc, out = run("workstream", "beta/launch", "scope")
        check("no tools/templates/: workstream refuses without leaving a folder",
              (rc, (tmp / "workspaces" / "beta" / "projects" / "launch" / "workstreams").exists()), (1, False))
        rc, out = run("workspace", "delta", "--name", "Delta")
        check("no tools/templates/: refuses and creates nothing (not a silent success)",
              (rc, "no templates at tools/templates/" in out, (tmp / "workspaces" / "delta").exists()), (1, True, False))
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
        REPO = tasks.REPO = real
        tasks._SETTINGS_CACHE.clear()
        os.environ.pop("MARTY_TODAY", None)
    print(f"\n{passed} passed, {failed} failed")
    return 1 if failed else 0


if __name__ == "__main__":
    if "--self-test" in sys.argv:
        sys.exit(self_test())
    sys.exit(main())
