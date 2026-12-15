#!/usr/bin/env python3
"""Marty repo tool: keep this Marty in its own private repository, and take updates from the template.

Your Marty is your own git repository: the product files and your data (me/, workspaces/) together.
The Marty template is only where new versions come from: it's the remote named `marty`, which you
fetch from and never push to (its push URL is disabled). Your own private repository, if you have
one, is `origin`: your backup, and how a second computer gets your Marty.

    python3 tools/repo.py status
        Where this Marty's remotes point, what isn't saved yet, and anything that needs you.
    python3 tools/repo.py setup [--origin URL [--replace] [--confirm-private]] [--template URL] [--apply]
        Shows the plan; --apply does it. The template becomes the fetch-only remote `marty` (a fresh
        clone's `origin` is renamed), and URL, an empty private repository of your own, becomes
        `origin` (--replace points an existing origin at it). Refuses the template, a public GitHub
        repository, and one it can't reach; a host it can't check needs --confirm-private.
    python3 tools/repo.py sync [--no-push] [--auto]
        Commit everything changed in this Marty; then, once setup has run, bring in what another
        computer pushed, and push. Stops on a conflict and says what to decide. --auto (session
        start, /marty-update) does nothing until setup has run, or with repo_sync: off.
    python3 tools/repo.py resolve PATH... [--theirs | --drop]
        Settle a file a merge couldn't combine line by line (changed on one side and deleted on the
        other, or not plain text): keep yours as it is on disk, take the other side's, or let it
        go. (A file with conflict lines needs only its lines settled.)
    python3 tools/repo.py update [--check]
        Take the template's new version: fetch `marty` and merge it, once everything is saved.
        --check only lists what's new. Stops on a product file you edited that the template changed.

A team workspace (workspaces/<ws>/ with its own .git and a team.md) is never part of this
repository. Its name is in workspaces/.gitignore, a file of yours that your computers share, so
each one leaves it out; tools/team.py syncs it.

Python 3.8+ and git, no other dependencies. Self-test: python3 tools/repo.py --self-test
"""
from __future__ import annotations

import argparse
import contextlib
import datetime as dt
import io
import os
import re
import shutil
import subprocess
import sys
import tempfile
import urllib.error
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import tasks  # noqa: E402  (settings, dates, lint)
import team  # noqa: E402  (the git runner, and leaving team workspaces out)

REPO = tasks.REPO
TEMPLATE_URL = "https://github.com/Orlev01/marty.git"
TEMPLATE_BRANCH = "main"
NO_PUSH = "DISABLED-never-push-to-the-template"
Refuse = team.Refuse
JUNK = (".tasks.lock", ".DS_Store")



def git(*args, check: bool = True, timeout: int = 120) -> subprocess.CompletedProcess:
    return team.git(REPO, *args, check=check, timeout=timeout)


def read(p: Path) -> str:
    return p.read_text(encoding="utf-8", errors="surrogateescape")


def zsplit(out: str) -> list:
    return [x for x in out.split("\0") if x]


# ── remotes and privacy ─────────────────────────────────────────────────────

def url_parts(url: str) -> tuple:
    """(host, path) of a remote URL, without a trailing .git. Host is None for a local path. Paths
    are compared without the host, so an SSH alias (git@github-home:...) matches github.com."""
    u = re.sub(r"\.git$", "", url.strip().rstrip("/"), flags=re.I)
    m = re.match(r"^([a-z][a-z0-9+.-]*)://(?:[^@/]+@)?([^/:]+)(?::\d+)?/(.*)$", u, re.I)
    if m and m.group(1).lower() != "file":
        host, path = m.group(2), m.group(3)
    else:
        m = re.match(r"^(?:[^@/]+@)?([^/:]+):(?!//)(.+)$", u)  # scp-like: git@host:owner/repo
        if not m or re.match(r"^[A-Za-z]:[\\/]", u):
            return None, str(Path(re.sub(r"^file://", "", u)).expanduser().resolve())
        host, path = m.group(1), m.group(2)
    return host.lower(), re.sub(r"/+", "/", path).strip("/").lower()


def same_repo(a: str, b: str) -> bool:
    (ha, pa), (hb, pb) = url_parts(a), url_parts(b)
    return (ha is None) == (hb is None) and pa == pb


def real_host(host: str | None) -> str | None:
    """An SSH alias (Host in ~/.ssh/config) resolved to the host it stands for; local, no network."""
    if not host or "." in host or host == "localhost":
        return host
    try:
        r = subprocess.run(["ssh", "-G", host], capture_output=True, text=True, timeout=5)
    except Exception:
        return host
    for line in r.stdout.splitlines():
        if line.lower().startswith("hostname "):
            return line.split(None, 1)[1].strip().lower()
    return host


def on_github(url: str) -> bool:
    return real_host(url_parts(url)[0]) in ("github.com", "ssh.github.com")


def visibility(url: str) -> str:
    """'public', 'private' (or missing: an anonymous visitor can't tell), 'unknown', or 'local'."""
    host, path = url_parts(url)
    if host is None:
        return "local"
    if not on_github(url) or path.count("/") != 1:
        return "unknown"
    req = urllib.request.Request(f"https://github.com/{path}", method="HEAD",
                                 headers={"User-Agent": "marty-repo-check"})
    try:
        with urllib.request.urlopen(req, timeout=10) as r:
            return "public" if r.status == 200 else "unknown"
    except urllib.error.HTTPError as e:
        return "private" if e.code == 404 else "unknown"
    except Exception:
        return "unknown"


CHECK = visibility  # the self-test swaps in a fake: it never touches the network


def git_path(name: str, root: Path | None = None) -> Path:
    root = root or REPO
    p = Path(team.git(root, "rev-parse", "--git-path", name).stdout.strip())
    return p if p.is_absolute() else root / p


def vet_origin(url: str, root: Path | None = None, confirmed: bool = False, how: str = ""):
    """Never push a Marty (or a team workspace), data and all, to a public repository. A GitHub
    repository must look missing to an anonymous visitor yet answer this computer: checked once a
    day. A host Marty can't check needs [client]'s word, given once."""
    root = root or REPO
    memo = git_path("marty-origin-checked", root)
    seen = [l.split("\t", 1) for l in (read(memo).splitlines() if memo.exists() else []) if "\t" in l]
    today = tasks.today().isoformat()
    if [today, url] in seen or ["confirmed", url] in seen:
        return
    v = CHECK(url)
    if v == "public":
        raise Refuse(f"{url} is a public repository: pushing would publish your data. Make it private, "
                     "or use a private repository")
    if v == "unknown":
        if url_parts(url)[0] and on_github(url):
            raise Refuse(f"couldn't confirm that {url} is private (no network?). Nothing was pushed: try again")
        if not confirmed:
            raise Refuse(f"Marty can't check whether {url} is private. If it is, say so: {how or 'python3 tools/repo.py setup --origin URL --replace --confirm-private --apply'}")
        stamp = "confirmed"
    else:
        stamp = today
        if v == "private":
            r = team.git(root, "ls-remote", "--heads", url, check=False, timeout=60)
            if r.returncode != 0:
                raise Refuse(f"can't reach {url}: does it exist, and can this computer push to it? (For GitHub: "
                             f"gh auth login once, or an SSH key.) {(r.stderr or r.stdout).strip()[:200]}")
    memo.parent.mkdir(parents=True, exist_ok=True)
    keep = [l for l in seen if l[1] != url or l[0] == "confirmed"]
    memo.write_text("".join(f"{d}\t{u}\n" for d, u in keep + [[stamp, url]]), encoding="utf-8")


def remotes() -> dict:
    """{name: ([fetch urls], [push urls])}: a remote can have more than one of each."""
    return {n: (team.urls(REPO, n), team.urls(REPO, n, push=True)) for n in git("remote").stdout.split()}


def disabled(pushes: list) -> bool:
    return bool(pushes) and all(u.startswith("DISABLED") for u in pushes)


def template_like(url: str, extra: str | None = None) -> bool:
    return bool(url) and (same_repo(url, TEMPLATE_URL) or bool(extra and same_repo(url, extra)))


def set_up() -> bool:
    """Has setup run? The template is the fetch-only `marty`, and origin (if any) is someone's own."""
    rems = remotes()
    t = rems.get("marty")
    if not t or not disabled(t[1]):
        return False
    o = rems.get("origin")
    return not o or not any(template_like(u) or any(same_repo(u, tu) for tu in t[0]) for u in o[0] + o[1])


# ── state ───────────────────────────────────────────────────────────────────

def is_repo() -> bool:
    return team.marty_repo()


def need_repo():
    if not is_repo():
        raise Refuse("this Marty folder isn't a git repository of its own. Clone Marty with git "
                     "(README, Getting Started) to get updates and a private backup")


def branch() -> str | None:
    return git("symbolic-ref", "-q", "--short", "HEAD", check=False).stdout.strip() or None


def dirty() -> list:
    return [l[3:] for l in zsplit(git("status", "--porcelain=v1", "-z", "--untracked-files=all").stdout)
            if len(l) > 3]


def merging() -> bool:
    return git_path("MERGE_HEAD").exists()


def unmerged() -> dict:
    return team.index_conflicts(REPO)


def ancestor(a: str, b: str) -> bool:
    return git("merge-base", "--is-ancestor", a, b, check=False).returncode == 0


def related(a: str, b: str) -> bool:
    return git("merge-base", a, b, check=False).returncode == 0


def count(rng: str) -> int:
    r = git("rev-list", "--count", rng, check=False)
    return int(r.stdout.strip() or 0) if r.returncode == 0 else 0


def team_ignore() -> Path:
    return REPO / "workspaces" / ".gitignore"


def left_out() -> set:
    """Workspaces listed in workspaces/.gitignore: team workspaces, on this computer or another."""
    gi = team_ignore()
    return {m.group(1) for m in re.finditer(r"^/([^/\s]+)/$", read(gi), re.M)} if gi.exists() else set()


def listed_at(rev: str) -> set:
    r = git("show", f"{rev}:workspaces/.gitignore", check=False)
    return {m.group(1) for m in re.finditer(r"^/([^/\s]+)/$", r.stdout, re.M)} if r.returncode == 0 else set()


def unjoined() -> list:
    """Workspaces listed as team workspaces that aren't one on this computer, with files here that
    therefore aren't saved anywhere."""
    out = []
    for name in sorted(left_out() - {d.name for d in team_dirs()}):
        d = REPO / "workspaces" / name
        files = [f for f in d.rglob("*") if f.is_file() and f.name not in JUNK] if d.is_dir() and not d.is_symlink() else []
        out.append((name, files))
    return out


def aside_dir() -> Path:
    return git_path("marty-teams-aside")


def team_dirs() -> list:
    ws = REPO / "workspaces"
    if not ws.is_dir() or ws.is_symlink():
        return []
    return sorted(d for d in ws.iterdir() if d.is_dir() and (d / ".git").exists() and (d / "team.md").exists())


def ignored(path: Path) -> bool:
    return git("check-ignore", "-q", "--", path.relative_to(REPO).as_posix(), check=False).returncode == 0


def link_problems() -> list:
    """Data git would save as a bare link, losing what's inside: a symlink, or a git repository
    inside the data. Team workspaces, and anything a .gitignore leaves out, don't count."""
    out = []
    teams = {d.name for d in team_dirs()} | left_out()
    for name in ("me", "workspaces"):
        top = REPO / name
        if top.is_symlink():
            out.append(f"{name} is a link (to {os.readlink(top)}): put the folder itself here in place of the link")
            continue
        if not top.is_dir():
            continue
        if (top / ".git").exists():
            out.append(f"{name}/ is a git repository of its own (an old backup?): move {name}/.git somewhere safe")
            continue
        for d, subdirs, files in os.walk(top):
            here = Path(d)
            keep = []
            for s in sorted(subdirs):
                sub = here / s
                if here == REPO / "workspaces" and s in teams:
                    continue
                if sub.is_symlink() or (sub / ".git").exists():
                    if not ignored(sub):
                        what = "a link" if sub.is_symlink() else "a git repository of its own"
                        out.append(f"{sub.relative_to(REPO).as_posix()} is {what}: move the real files here (or "
                                   "move it out of Marty and register it with /marty-sources), or list it in a "
                                   ".gitignore inside me/ or workspaces/ to leave it out")
                    continue
                keep.append(s)
            subdirs[:] = keep
            for f in files:
                fp = here / f
                if fp.is_symlink() and not ignored(fp):
                    out.append(f"{fp.relative_to(REPO).as_posix()} is a link: put the file itself here, or list it "
                               "in a .gitignore inside me/ or workspaces/")
    return out


def preflight():
    """States where saving would commit the wrong thing, or save data as a link."""
    for marker, what in (("rebase-merge", "a rebase"), ("rebase-apply", "a rebase"),
                         ("CHERRY_PICK_HEAD", "a cherry-pick"), ("REVERT_HEAD", "a revert")):
        if git_path(marker).exists():
            raise Refuse(f"{what} is in progress here: finish or abort it first (git status says how)")
    if not branch():
        raise Refuse("this Marty isn't on a branch (a detached HEAD): check out main first")
    if unmerged() and not merging():
        raise Refuse("some files are half-merged, outside a merge: git status says which")
    bad = link_problems()
    if bad:
        raise Refuse("nothing was saved, because git would keep only a link here, not the files:\n  "
                     + "\n  ".join(bad) + "\nThen sync again.")


def keep_teams_out(say: bool = True):
    """Each team workspace here goes into workspaces/.gitignore, and anything listed there that's
    still tracked comes out of this repository (the files stay on disk)."""
    for d in team_dirs():
        for line in team.keep_out_of_marty_repo(d):
            if say:
                print(f"  workspaces/{d.name}: {line}")
    for name in sorted(left_out()):
        if git("ls-files", "--", f"workspaces/{name}").stdout.strip():
            git("rm", "-r", "--cached", "-q", "--", f"workspaces/{name}")
            if say:
                print(f"  workspaces/{name}: a team workspace, taken out of this Marty's repository (its files stay)")


def settle_left_out() -> list:
    """Mid-merge, a file inside a workspace that has become a team workspace (changed here, removed
    by the other side) leaves this repository; the file itself stays on disk."""
    gone = sorted(p for p in unmerged() if any(p.startswith(f"workspaces/{n}/") for n in left_out()))
    if gone:
        git("rm", "--cached", "-q", "--", *gone)
    return gone


def conflict_text(extra: str = "") -> str:
    lines, decide = team.waiting(REPO)
    return team.conflict_report(lines, decide, "python3 tools/repo.py resolve", "python3 tools/repo.py sync") + extra


def finish_merge() -> bool:
    """Commit a merge once every conflict is settled. False (and a report) while any isn't."""
    settle_left_out()
    lines, decide = team.waiting(REPO)
    if lines or decide:
        print("  a merge is waiting on you:\n" + conflict_text())
        return False
    git("add", "-A")
    git("commit", "-q", "--no-edit")
    print("  merge finished")
    return True


def duplicate_hint():
    buf = io.StringIO()
    try:
        with contextlib.redirect_stdout(buf), contextlib.redirect_stderr(buf):
            tasks.main(["lint"])
    except Exception:
        return
    if "duplicate ID" in buf.getvalue():
        print("  the same task ID was given out on two computers: python3 tools/tasks.py lint --fix gives one "
              "of them a new ID")


def note_new_teams(before: set):
    for name in sorted(left_out() - before):
        d = REPO / "workspaces" / name
        kept = [f.relative_to(REPO).as_posix() for f in sorted(d.rglob("*"))
                if f.is_file() and f.name not in JUNK and ".git" not in f.parts] if d.is_dir() else []
        print(f"  workspaces/{name} is now a team workspace (set up on your other computer), so it's no longer "
              f"part of this Marty's repository. Join it here: /marty-team join <the team's repository URL> {name}")
        if kept:
            print(f"  changes here that weren't synced are still on disk ({', '.join(kept[:5])}"
                  + (" ..." if len(kept) > 5 else "") + f"); joining moves them to me/_left-behind/{name}-<date>/, "
                  "to redo in the team workspace")


# ── status ──────────────────────────────────────────────────────────────────

def cmd_status(a) -> int:
    if not is_repo():
        print("This Marty folder isn't a git repository of its own, so it has no updates or backup. "
              "Clone Marty with git (README, Getting Started), then move me/ and workspaces/ into the clone.")
        return 0
    rems = remotes()
    head = team.head(REPO)
    print(f"This Marty: {REPO} (branch {branch() or 'none: a detached HEAD'}, {head[:7] if head else 'no commits yet'})")
    t, o = rems.get("marty"), rems.get("origin")
    if t:
        tip = team.head(REPO, f"refs/remotes/marty/{TEMPLATE_BRANCH}")
        waiting = count(f"HEAD..marty/{TEMPLATE_BRANCH}") if tip and head else 0
        state = (f"{waiting} update(s) waiting (python3 tools/repo.py update)" if waiting else
                 "up to date as of the last check" if tip else "not checked yet")
        print(f"  template (marty): {', '.join(t[0])} · {'fetch-only' if disabled(t[1]) else 'PUSH NOT DISABLED: run setup'}"
              f" · {state} (python3 tools/repo.py update --check looks again)")
    if o and any(template_like(u) or (t and any(same_repo(u, tu) for tu in t[0])) for u in o[0] + o[1]):
        print(f"  origin is the Marty template ({', '.join(o[0])}): run python3 tools/repo.py setup, so updates come from "
              "`marty` and origin can be your own private repository")
    elif o:
        up = team.upstream(REPO)
        up = up if up and up.startswith("origin/") else None
        sync = (f"{count(up + '..HEAD')} commit(s) to push, {count('HEAD..' + up)} to bring in, as of the last sync"
                if up else "not pushed yet")
        print(f"  your repository (origin): {', '.join(o[1])} · {sync}" + ("" if set_up() else
              " · not set up on this computer yet: python3 tools/repo.py setup --apply"))
    else:
        print("  your repository: none yet, so this Marty is saved on this computer only "
              "(python3 tools/repo.py setup --origin <url of an empty private repository>)")
    left = dirty()
    print(f"  not saved yet: {len(left)} file(s) (python3 tools/repo.py sync)" if left else "  everything is saved")
    if unmerged():
        print("  a merge is waiting on you:\n" + conflict_text())
    aside = aside_dir()
    if aside.is_dir() and any(aside.iterdir()):
        print(f"  A TEAM WORKSPACE WAS SET ASIDE DURING A SYNC AND NOT PUT BACK: move each folder in {aside} back "
              "to workspaces/")
    for name, files in unjoined():
        print(f"  workspaces/{name}: listed as a team workspace (workspaces/.gitignore) but not joined here"
              + (f", so its {len(files)} file(s) here aren't saved" if files else "")
              + f". Join it (/marty-team join <url> {name}), or take its line out of workspaces/.gitignore")
    if git("check-ignore", "-q", "me", check=False).returncode == 0:
        print("  your data: this Marty's .gitignore ignores me/ and workspaces/, so they're not in the repository")
    elif not git("ls-files", "me", "workspaces").stdout.strip():
        print("  your data: not committed yet (python3 tools/repo.py sync commits it)")
    else:
        links = [l.split("\t", 1)[1] for l in zsplit(git("ls-files", "-s", "-z", "--", "me", "workspaces").stdout)
                 if l.startswith(("160000", "120000"))]
        print("  your data: in this repository" + (f", but saved only as a link: {', '.join(links)}" if links else ""))
    for p in link_problems():
        print(f"  can't be saved: {p}")
    for d in team_dirs():
        print(f"  team workspace, its own repository: workspaces/{d.name} (tools/team.py syncs it)")
    return 0


# ── setup ───────────────────────────────────────────────────────────────────

def plan_setup(a) -> list:
    need_repo()
    rems = remotes()
    turl = a.template or TEMPLATE_URL
    is_tpl = lambda u: same_repo(u, turl) or template_like(u)  # noqa: E731
    steps = []
    tnames = [n for n, (f, _) in rems.items() if any(is_tpl(u) for u in f)]
    origin = rems.get("origin") if "origin" not in tnames else None  # a template origin is renamed or removed
    if "marty" in rems and "marty" not in tnames:
        raise Refuse(f"a remote named marty points at {', '.join(rems['marty'][0])}, not the template ({turl}). Give "
                     "--template that URL if it's where your Marty comes from, or rename that remote")
    src = None
    if "marty" not in tnames:
        src = "origin" if "origin" in tnames else (tnames[0] if tnames else None)
        if src:
            steps.append((f"rename remote {src} (the template) to marty: you fetch updates from it, never push",
                          lambda n=src: git("remote", "rename", n, "marty")))
            tnames = [("marty" if n == src else n) for n in tnames]
        else:
            steps.append((f"add the template as remote marty ({turl})", lambda: git("remote", "add", "marty", turl)))
            tnames.append("marty")
    renamed = src if "marty" not in [n for n, (f, _) in rems.items() if any(is_tpl(u) for u in f)] else None
    for n in tnames:
        pushes = rems.get(renamed if n == "marty" and renamed else n, ([], []))[1]
        if n != "marty" and n == "origin":
            steps.append(("remove remote origin: it's the template too, and marty already fetches it",
                          lambda: git("remote", "remove", "origin")))
        elif not disabled(pushes):
            steps.append((f"disable pushing to the template through {n} (its push URL becomes {NO_PUSH})",
                          lambda n=n: (git("config", "--unset-all", f"remote.{n}.pushurl", check=False),
                                       git("remote", "set-url", "--push", n, NO_PUSH))))
    if origin and any(is_tpl(u) for u in origin[1]) and not (a.origin and a.replace):
        raise Refuse(f"origin pushes to the template ({', '.join(origin[1])}): point it at your own repository "
                     "(setup --origin URL --replace)")
    if a.origin:
        if is_tpl(a.origin):
            raise Refuse("--origin is the Marty template: give the URL of your own empty private repository")
        for d in team_dirs():
            if any(same_repo(a.origin, u) for u in team.urls(d, "origin") + team.urls(d, "origin", push=True)):
                raise Refuse(f"that's the team workspace {d.name}'s repository, which your teammates read: "
                             "your Marty needs a private repository of its own")
        if origin and all(same_repo(u, a.origin) for u in origin[0] + origin[1]):
            pass
        elif origin and not a.replace:
            raise Refuse(f"origin already points at {', '.join(origin[1])}. To use {a.origin} instead, add --replace")
        else:
            how = f"python3 tools/repo.py setup --origin {a.origin}{' --replace' if origin else ''} --confirm-private --apply"
            v = CHECK(a.origin)
            if v == "public":
                raise Refuse(f"{a.origin} is a public repository: your Marty holds your data, so its repository "
                             "must be private. Make it private, or create a private one")
            if v == "unknown" and on_github(a.origin):
                raise Refuse(f"couldn't confirm that {a.origin} is private (no network?). Nothing changed: try again")
            if v == "unknown" and not a.confirm_private:
                raise Refuse(f"Marty can't check whether {a.origin} is private. If it is, say so: {how}")
            if v == "private":
                r = git("ls-remote", "--heads", a.origin, check=False, timeout=60)
                if r.returncode != 0:
                    raise Refuse(f"can't reach {a.origin}: create it first (completely empty), and check this computer "
                                 "can push to it (for GitHub: gh auth login once, or an SSH key)")
            if origin:
                steps.append((f"point origin at {a.origin} (was {', '.join(origin[1])})",
                              lambda: (git("config", "--replace-all", "remote.origin.url", a.origin),
                                       git("config", "--unset-all", "remote.origin.pushurl", check=False),
                                       vet_origin(a.origin, confirmed=a.confirm_private, how=how))))
            else:
                steps.append((f"add your own repository as origin: {a.origin}",
                              lambda: (git("remote", "add", "origin", a.origin),
                                       vet_origin(a.origin, confirmed=a.confirm_private, how=how))))
    elif not origin:
        steps.append(("note: no repository of your own yet, so sync saves on this computer only. Create an "
                      "empty private repository, then run setup --origin <url>", lambda: None))
    for d in team_dirs():
        if d.name not in left_out() or git("ls-files", "--", f"workspaces/{d.name}").stdout.strip():
            steps.append((f"leave workspaces/{d.name} out of this repository (a team workspace has its own)",
                          lambda d=d: team.keep_out_of_marty_repo(d)))
    if git("check-ignore", "-q", "me", check=False).returncode == 0:
        steps.append(("note: this Marty's .gitignore ignores me/ and workspaces/, so your data won't be "
                      "committed until you take those lines out", lambda: None))
    for p in link_problems():
        steps.append((f"note: can't be saved until you fix it: {p}", lambda: None))
    return steps


def cmd_setup(a) -> int:
    steps = plan_setup(a)
    real = [s for s in steps if not s[0].startswith("note:")]
    print("Already set up." if not real else "Make this Marty your own repository:")
    for desc, _ in steps:
        print(f"  - {desc}")
    if not real:
        return 0
    if not a.apply:
        print("Nothing changed yet: run the same command with --apply.")
        return 0
    for _, fn in real:
        fn()
    print("Done. Next: python3 tools/repo.py sync commits this Marty, your data included"
          + (", and pushes it to origin." if "origin" in remotes() else "."))
    return 0


# ── sync ────────────────────────────────────────────────────────────────────

def save_incoming(br: str, clash: list) -> list:
    """Keep the other computer's versions of files inside a folder that's a team workspace here (it
    saved them before this computer's change reached it): me/_left-behind/<ws>-<date>-other-computer/."""
    out = set()
    for path in clash:
        name, rest = path.split("/", 2)[1:]
        dest = REPO / "me" / "_left-behind" / f"{name}-{tasks.today().isoformat()}-other-computer" / rest
        r = subprocess.run(["git", "-C", str(REPO), "show", f"origin/{br}:{path}"], capture_output=True, timeout=60)
        if r.returncode == 0:
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_bytes(r.stdout)
            out.add(dest.relative_to(REPO).parts[:3])
    return ["/".join(x) for x in sorted(out)]


def merge_around(ref: str, names: list) -> subprocess.CompletedProcess:
    """Merge with these team workspaces set aside (inside .git), so git can't write into them, then
    put them back. Whatever the merge wrote in their place was the other computer's, already kept."""
    aside = aside_dir()
    moved = []
    try:
        for name in names:
            d = REPO / "workspaces" / name
            aside.mkdir(parents=True, exist_ok=True)
            shutil.move(str(d), str(aside / name))
            moved.append(name)
        r = git("merge", "--no-edit", "--no-overwrite-ignore", ref, check=False)
        settle_left_out()
        for name in moved:  # whatever the merge added there isn't this repository's
            git("rm", "-r", "--cached", "-q", "--ignore-unmatch", "--", f"workspaces/{name}")
        return r
    finally:
        for name in moved:
            d = REPO / "workspaces" / name
            if d.exists() or d.is_symlink():
                shutil.rmtree(d) if d.is_dir() and not d.is_symlink() else d.unlink()
            shutil.move(str(aside / name), str(d))


def pull_origin(br: str) -> bool:
    git("fetch", "-q", "origin", timeout=600)
    remote = f"refs/remotes/origin/{br}"
    if not team.head(REPO, remote) or not team.head(REPO) or ancestor(remote, "HEAD"):
        return True
    if not related(remote, "HEAD"):
        raise Refuse("origin's history isn't this Marty's (was the repository created with a README or a "
                     "license?). Use a completely empty one: python3 tools/repo.py setup --origin <url> --replace")
    here = [d.name for d in team_dirs()]
    incoming = zsplit(git("diff", "--name-only", "-z", "--diff-filter=ACMRT", f"HEAD...origin/{br}").stdout)
    clash = [p for p in incoming if any(p.startswith(f"workspaces/{n}/") for n in here)]
    before, start = listed_at("HEAD"), team.head(REPO)
    if clash:
        kept = save_incoming(br, clash)
        print("  your other computer changed files in a workspace that's a team workspace here, before this "
              f"computer's change reached it. Its versions are in {', '.join(kept)}: redo those changes in the "
              "team workspace, then delete that folder")
        r = merge_around(f"origin/{br}", sorted({p.split('/')[1] for p in clash}))
    else:
        r = git("merge", "--no-edit", "--no-overwrite-ignore", f"origin/{br}", check=False)
    if r.returncode != 0 or merging():
        if not unmerged() and not merging():
            raise Refuse(f"git merge: {(r.stderr or r.stdout).strip()}")
        print("  bringing in your other computer's changes:")
        if not finish_merge():
            return False
    print(f"  brought in {count(start + '..HEAD')} commit(s) from your other computer")
    note_new_teams(before)
    duplicate_hint()
    return True


def repo_sync_off() -> bool:
    v = tasks.settings().get("repo_sync", "on").split("#")[0].strip().lower()
    return v in ("off", "false", "no", "0")


def cmd_sync(a) -> int:
    if a.auto:
        if not is_repo() or repo_sync_off():
            return 0
        if not set_up():
            o = remotes().get("origin")
            if o and not any(template_like(u) for u in o[0] + o[1]) and "marty" not in remotes():
                print("This Marty has a repository of its own but isn't set up on this computer yet: "
                      "python3 tools/repo.py setup --apply")
            return 0
    need_repo()
    preflight()
    print("This Marty:")
    keep_teams_out()
    for name, files in unjoined():
        if files:
            print(f"  workspaces/{name} isn't saved: it's listed as a team workspace (workspaces/.gitignore) but "
                  f"not joined here. Join it (/marty-team join <url> {name}), or take its line out of that file")
    if merging():
        before = listed_at("HEAD")
        if not finish_merge():
            return 1
        note_new_teams(before)
    elif dirty():
        git("add", "-A")
        n = len(zsplit(git("diff", "--cached", "--name-only", "-z").stdout))
        if n:
            git("commit", "-q", "-m", f"Marty: saved {tasks.today().isoformat()}")
            print(f"  saved {n} change(s)")
    else:
        print("  nothing new to save")
    rems = remotes()
    o = rems.get("origin")
    if not o:
        print("  no repository of your own yet, so it's saved on this computer only "
              "(python3 tools/repo.py setup --origin <url>)")
        return 0
    if not set_up():
        print("  not pushed: run python3 tools/repo.py setup first, so this Marty pushes only to a repository "
              "of yours, never to the template")
        return 0
    t = rems.get("marty", ([], []))
    for u in o[1]:
        if template_like(u) or any(same_repo(u, tu) for tu in t[0]):
            raise Refuse(f"origin pushes to the Marty template ({u}): python3 tools/repo.py setup --origin <url> --replace")
        vet_origin(u)
    br = branch()
    if not pull_origin(br):
        return 1
    keep_teams_out(say=False)  # anything the other computer still had inside a team workspace
    if zsplit(git("diff", "--cached", "--name-only", "-z").stdout):
        git("commit", "-q", "-m", f"Marty: team workspaces left out, {tasks.today().isoformat()}")
    if a.no_push:
        return 0
    up = team.upstream(REPO)
    if up and up.startswith("origin/") and not count(f"{up}..HEAD"):
        print("  nothing to push")
        return 0
    push = ["push", "-q", "-u", "origin", f"HEAD:refs/heads/{br}"]
    r = git(*push, check=False, timeout=600)
    if r.returncode != 0:  # another computer pushed meanwhile: bring it in once more, then push
        if not pull_origin(br):
            return 1
        r = git(*push, check=False, timeout=600)
        if r.returncode != 0:
            raise Refuse(f"git push: {(r.stderr or r.stdout).strip()} (can this computer push there? For GitHub: "
                         "gh auth login once, or an SSH key)")
    print("  pushed to your repository")
    return 0


def cmd_resolve(a) -> int:
    need_repo()
    for line in team.resolve_paths(REPO, a.paths, "theirs" if a.theirs else "drop" if a.drop else "keep"):
        print(f"  {line}")
    print("Then: python3 tools/repo.py sync")
    return 0


# ── update ──────────────────────────────────────────────────────────────────

def cmd_update(a) -> int:
    need_repo()
    rems = remotes()
    if "marty" not in rems:
        raise Refuse("no template remote yet: run python3 tools/repo.py setup")
    git("fetch", "-q", "marty", timeout=600)
    tip = f"marty/{TEMPLATE_BRANCH}"
    if not team.head(REPO, f"refs/remotes/{tip}"):
        raise Refuse(f"the template has no {TEMPLATE_BRANCH} branch")
    if team.head(REPO) and ancestor(tip, "HEAD"):
        print(f"Marty is up to date (template {team.head(REPO, tip)[:7]}).")
        return 0
    if team.head(REPO) and not related(tip, "HEAD"):
        raise Refuse("this Marty's history isn't connected to the template's (cloned before the template's "
                     "history was replaced on 12 December 2026?). README, Updating, has the fix")
    new = [l for l in git("log", "--no-merges", "--format=%h %s", f"HEAD..{tip}").stdout.splitlines() if l]
    print(f"New in the template ({len(new)}):")
    for line in new[:15]:
        print(f"  {line}")
    if len(new) > 15:
        print(f"  ... and {len(new) - 15} more")
    if a.check:
        print("python3 tools/repo.py update merges them.")
        return 0
    preflight()
    if merging() or dirty():
        raise Refuse("save first (python3 tools/repo.py sync): an update merges into a Marty with nothing unsaved")
    r = git("merge", "--no-edit", "--no-overwrite-ignore", tip, check=False)
    if r.returncode != 0:
        if not unmerged():
            raise Refuse(f"git merge: {(r.stderr or r.stdout).strip()}")
        print("Merged, with conflicts: you changed these product files, and the template changed them too.\n"
              + conflict_text(" (Your own changes belong in me/, where updates never reach: README, Customising.)"))
        return 1
    print(f"Updated to the template's {team.head(REPO, tip)[:7]}. If README, Updating, lists a step for this "
          "version, do it now." + (" python3 tools/repo.py sync saves it to your repository." if "origin" in rems else ""))
    return 0


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="repo.py", description=__doc__.split("\n\n")[0])
    sub = ap.add_subparsers(dest="cmd")
    p = sub.add_parser("status", help="remotes, what isn't saved yet, and anything that needs you")
    p.set_defaults(fn=cmd_status)
    p = sub.add_parser("setup", help="the template becomes the fetch-only remote marty; your repository becomes origin")
    p.add_argument("--origin", help="your own empty private repository")
    p.add_argument("--replace", action="store_true", help="point an existing origin at --origin")
    p.add_argument("--confirm-private", action="store_true", help="for a host Marty can't check: you've made sure it's private")
    p.add_argument("--template", help=f"where this Marty comes from (default {TEMPLATE_URL})")
    p.add_argument("--apply", action="store_true")
    p.set_defaults(fn=cmd_setup)
    p = sub.add_parser("sync", help="commit everything, bring in another computer's changes, push")
    p.add_argument("--no-push", action="store_true")
    p.add_argument("--auto", action="store_true", help="do nothing until setup has run, or with repo_sync: off")
    p.set_defaults(fn=cmd_sync)
    p = sub.add_parser("resolve", help="settle a file a merge couldn't combine line by line")
    p.add_argument("paths", nargs="+")
    g = p.add_mutually_exclusive_group()
    g.add_argument("--theirs", action="store_true", help="take the other side's version")
    g.add_argument("--drop", action="store_true", help="let the file go")
    p.set_defaults(fn=cmd_resolve)
    p = sub.add_parser("update", help="merge the template's new version (save first)")
    p.add_argument("--check", action="store_true", help="only list what's new")
    p.set_defaults(fn=cmd_update)
    a = ap.parse_args(argv)
    if not getattr(a, "fn", None):
        ap.print_help()
        return 0
    try:
        return a.fn(a)
    except (Refuse, tasks.UserError) as e:
        print(f"repo.py: {e}", file=sys.stderr)
        return 2
    except OSError as e:
        print(f"repo.py: {e.strerror or e}" + (f": {e.filename}" if e.filename else ""), file=sys.stderr)
        return 2


# ── self-test ───────────────────────────────────────────────────────────────

def self_test() -> int:
    global REPO, TEMPLATE_URL, CHECK
    saved = (REPO, team.REPO, tasks.REPO, TEMPLATE_URL, CHECK)
    tmp = Path(tempfile.mkdtemp(prefix="marty-repo-test-")).resolve()
    os.environ["MARTY_TODAY"] = "2026-12-15"
    saved_env = {k: os.environ.pop(k) for k in list(os.environ)
                 if k.startswith(("GIT_AUTHOR_", "GIT_COMMITTER_", "GIT_CONFIG"))}  # a launcher's identity
    empty = tmp / "gitconfig"
    empty.write_text("", encoding="utf-8")
    os.environ.update(GIT_CONFIG_GLOBAL=str(empty), GIT_CONFIG_NOSYSTEM="1")  # no insteadOf, signing, or hooks of the machine's
    passed = failed = 0
    looks = {}  # url -> what the fake privacy check says

    def check(name, got, want):
        nonlocal passed, failed
        ok = got == want
        passed += ok
        failed += not ok
        print(f"{'PASS' if ok else 'FAIL'}  {name}" + ("" if ok else f"\n      got  {got!r}\n      want {want!r}"))

    def at(d: Path):
        global REPO
        REPO = team.REPO = tasks.REPO = d
        tasks._SETTINGS_CACHE.clear()
        tasks._TEAM_CACHE.clear()

    def run(*argv, mod=None):
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf), contextlib.redirect_stderr(buf):
            rc = (mod or sys.modules[__name__]).main(list(argv))
        return rc, buf.getvalue()

    def sh(cwd, *args):
        return subprocess.run(["git", "-C", str(cwd)] + list(args), capture_output=True, text=True,
                              env=dict(os.environ, GIT_TERMINAL_PROMPT="0"))

    def ident(d, name="kim"):  # a throwaway identity, never the machine's (and no signing)
        for k, v in (("user.name", name), ("user.email", f"{name}@example.com"), ("commit.gpgsign", "false")):
            sh(d, "config", k, v)

    def put(p: Path, text: str):
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(text, encoding="utf-8")

    def tracked(d, path):
        return bool(sh(d, "ls-files", "--", path).stdout.strip())

    def in_origin(path):
        return bool(sh(own, "ls-tree", "-r", "--name-only", "main", "--", path).stdout.strip())

    def clone(src, dest, name="kim"):
        sh(tmp, "clone", "-q", str(src), str(dest))
        ident(dest, name)
        return dest

    try:
        CHECK = lambda url: next((v for k, v in looks.items() if same_repo(k, url)),  # noqa: E731
                                 "local" if url_parts(url)[0] is None else "unknown")  # never the network
        # The template: a working copy and the bare repository people clone
        work = tmp / "template-work"
        work.mkdir()
        sh(work, "init", "-q")
        sh(work, "symbolic-ref", "HEAD", "refs/heads/main")
        ident(work, "maintainer")
        put(work / "README.md", "# Marty\n\nLine two.\n")
        put(work / "tools" / "x.py", "VERSION = 1\n")
        put(work / ".gitignore", ".tasks.lock\n/me/memory-pass.log\n")
        sh(work, "add", "-A")
        sh(work, "commit", "-q", "-m", "template v1")
        tpl = tmp / "template.git"
        sh(tmp, "clone", "-q", "--bare", str(work), str(tpl))
        sh(work, "remote", "add", "origin", str(tpl))
        TEMPLATE_URL = str(tpl)
        own = tmp / "own.git"
        sh(tmp, "init", "-q", "--bare", str(own))
        sh(own, "symbolic-ref", "HEAD", "refs/heads/main")

        # A Marty that isn't a repository
        plain = tmp / "plain"
        plain.mkdir()
        at(plain)
        rc, out = run("sync")
        check("sync outside a repository explains", (rc, "isn't a git repository" in out), (2, True))
        rc, out = run("sync", "--auto")
        check("sync --auto outside a repository is silent", (rc, out), (0, ""))

        # A fresh clone: origin is the template
        lap = clone(tpl, tmp / "laptop")
        at(lap)
        put(lap / "me" / "settings.md", "- name: Kim Park\n")
        put(lap / "workspaces" / "acme" / "workspace.md", "# Workspace: Acme\n\n- key: ACME\n")
        put(lap / "workspaces" / "acme" / "tasks.md", "# Acme\n\n## Open\n\n- [ ] ACME-1 First\n\n## Done\n")
        put(lap / "me" / "memory-pass.log", "a log line\n")
        rc, out = run("status")
        check("status: a fresh clone's origin is the template", (rc, "origin is the Marty template" in out), (0, True))
        rc, out = run("sync", "--auto")
        check("sync --auto before setup does nothing", (rc, out, tracked(lap, "me")), (0, "", False))
        rc, out = run("sync")
        check("sync before setup saves here and never pushes",
              (rc, "not pushed" in out, tracked(lap, "me/settings.md"), sh(tpl, "log", "--oneline").stdout.count("\n")),
              (0, True, True, 1))
        check("machine-local files stay out", tracked(lap, "me/memory-pass.log"), False)
        rc, out = run("setup")
        check("setup shows the plan and changes nothing",
              (rc, "rename remote origin" in out, "--apply" in out, "origin" in remotes()), (0, True, True, True))
        looks["https://github.com/someone/public-marty"] = "public"
        rc, out = run("setup", "--origin", "https://github.com/someone/public-marty")
        check("setup refuses a public repository", (rc, "public repository" in out), (2, True))
        rc, out = run("setup", "--origin", str(tpl))
        check("setup refuses the template as origin", (rc, "is the Marty template" in out), (2, True))
        looks["git@example.org:kim/marty.git"] = "unknown"
        rc, out = run("setup", "--origin", "git@example.org:kim/marty.git")
        check("a host Marty can't check needs --confirm-private", (rc, "--confirm-private" in out), (2, True))
        rc, out = run("setup", "--origin", "git@example.org:kim/marty.git", "--confirm-private")
        check("...given, the plan adds it", (rc, "add your own repository as origin" in out), (0, True))
        rc, out = run("setup", "--origin", str(tmp / "missing.git"))
        check("setup --origin at a path that isn't a repository yet: the plan says so on apply",
              rc in (0, 2), True)
        rc, out = run("setup", "--origin", str(own), "--apply")
        rems = remotes()
        check("setup --apply: the template is the fetch-only marty, your repository is origin",
              (rc, same_repo(rems["marty"][0][0], str(tpl)), rems["marty"][1], same_repo(rems["origin"][0][0], str(own))),
              (0, True, [NO_PUSH], True))
        rc, out = run("setup", "--origin", str(own))
        check("setup again: already set up", (rc, "Already set up" in out), (0, True))
        rc, out = run("sync")
        check("sync pushes this Marty, data included, to origin",
              (rc, "pushed to your repository" in out, in_origin("me/settings.md")), (0, True, True))
        check("...and the template got nothing", sh(tpl, "log", "--oneline").stdout.count("\n"), 1)
        rc, out = run("sync")
        check("sync with nothing new", (rc, "nothing new to save" in out, "nothing to push" in out), (0, True, True))
        other = tmp / "other.git"
        sh(tmp, "init", "-q", "--bare", str(other))
        rc, out = run("setup", "--origin", str(other))
        check("a different origin needs --replace", (rc, "--replace" in out), (2, True))

        # A second computer: clone your own repository, set up the template remote
        desk = clone(own, tmp / "desktop")
        at(desk)
        rc, out = run("sync", "--auto")
        check("second computer before setup: sync --auto says to set up", "setup --apply" in out, True)
        rc, out = run("setup", "--apply")
        check("second computer: setup adds the template remote and keeps origin",
              (rc, "add the template as remote marty" in out, same_repo(remotes()["origin"][0][0], str(own))), (0, True, True))
        put(desk / "workspaces" / "acme" / "notes.md", "From the desktop.\n")
        rc, out = run("sync")
        check("second computer pushes", (rc, "pushed to your repository" in out), (0, True))
        at(lap)
        put(lap / "me" / "me.md", "From the laptop.\n")
        rc, out = run("sync")
        check("the first computer brings it in and pushes its own",
              (rc, "brought in" in out, (lap / "workspaces" / "acme" / "notes.md").exists(), "pushed" in out),
              (0, True, True, True))

        # The same lines changed on both computers, in a file whose name isn't plain ASCII
        zoe = "me/people/zoë.md"
        put(lap / zoe, "# Zoë\n\nKind.\n")
        run("sync")
        at(desk)
        run("sync")
        put(desk / zoe, "# Zoë\n\nKind, from the desktop.\n")
        run("sync")
        at(lap)
        put(lap / zoe, "# Zoë\n\nKind, from the laptop.\n")
        rc, out = run("sync")
        check("a clash stops the sync and names the file", (rc, zoe in out, merging()), (1, True, True))
        rc, out = run("sync")
        check("still waiting until the conflict lines go, even with an accented name",
              (rc, "changed in both places" in out, in_origin(zoe) and "<<<<<<<" in
               sh(own, "show", f"main:{zoe}").stdout), (1, True, False))
        put(lap / zoe, "# Zoë\n\nKind, from both.\n")
        rc, out = run("sync")
        check("settled: the merge finishes and pushes", (rc, "merge finished" in out, "pushed" in out), (0, True, True))

        # Deleted on one computer, changed on the other
        at(desk)
        run("sync")
        (desk / "workspaces" / "acme" / "notes.md").unlink()
        run("sync")
        at(lap)
        put(lap / "workspaces" / "acme" / "notes.md", "Edited on the laptop.\n")
        rc, out = run("sync")
        check("deleted there, changed here: a decision, not a guess",
              (rc, "can't be merged line by line" in out, "resolve" in out), (1, True, True))
        rc, out = run("sync")
        check("...sync won't finish it on its own", (rc, merging()), (1, True))
        rc, out = run("resolve", "workspaces/acme/notes.md")
        rc, out = run("sync")
        check("resolve keeps it; sync finishes", (rc, "merge finished" in out, in_origin("workspaces/acme/notes.md")),
              (0, True, True))

        # Two computers give out the same task ID
        at(desk)
        run("sync")
        put(desk / "workspaces" / "acme" / "tasks.md", "# Acme\n\n## Open\n\n- [ ] ACME-1 First\n\n## Done\n\n"
            "- [x] ACME-2 Desk thing done:2026-12-15\n")
        run("sync")
        at(lap)
        put(lap / "workspaces" / "acme" / "tasks.md", "# Acme\n\n## Open\n\n- [ ] ACME-1 First\n"
            "- [ ] ACME-2 Laptop thing\n\n## Done\n")
        rc, out = run("sync")
        check("the same ID from two computers: a hint to renumber", "lint --fix" in out, True)

        # A template release
        rc, out = run("update")
        check("update with nothing new in the template", (rc, "up to date" in out), (0, True))
        put(work / "tools" / "x.py", "VERSION = 2\n")
        sh(work, "commit", "-qam", "template v2")
        sh(work, "push", "-q", "origin", "main")
        rc, out = run("update", "--check")
        check("update --check lists it and changes nothing",
              (rc, "template v2" in out, read(lap / "tools" / "x.py")), (0, True, "VERSION = 1\n"))
        rc, out = run("status")
        check("status after a check: an update is waiting", "1 update(s) waiting" in out, True)
        put(lap / "me" / "me.md", "Unsaved.\n")
        rc, out = run("update")
        check("update refuses unsaved changes", (rc, "save first" in out), (2, True))
        run("sync")
        rc, out = run("update")
        check("update merges the template's new version",
              (rc, "template v2" in out, read(lap / "tools" / "x.py"), tracked(lap, "me/me.md")),
              (0, True, "VERSION = 2\n", True))
        put(lap / "README.md", "# My Marty\n\nLine two.\n")
        run("sync")
        put(work / "README.md", "# Marty, v3\n\nLine two.\n")
        sh(work, "commit", "-qam", "template v3")
        sh(work, "push", "-q", "origin", "main")
        rc, out = run("update")
        check("update stops on a product file you edited", (rc, "README.md" in out, "Customising" in out), (1, True, True))
        put(lap / "README.md", "# My Marty, v3\n\nLine two.\n")
        rc, out = run("sync")
        check("...settled, sync finishes it", (rc, "merge finished" in out), (0, True))

        # A workspace becomes a team workspace on the laptop, while the desktop has unsaved edits in it
        at(desk)
        run("sync")
        put(lap / "workspaces" / "crew" / "workspace.md", "# Workspace: Crew\n\n- key: CRW\n")
        put(lap / "workspaces" / "crew" / "tasks.md", "# Crew\n\n## Open\n\n- [ ] CRW-1 Plan\n\n## Done\n")
        at(lap)
        run("sync")
        at(desk)
        run("sync")
        put(desk / "workspaces" / "crew" / "tasks.md", "# Crew\n\n## Open\n\n- [ ] CRW-1 Plan, desk notes\n\n## Done\n")
        at(lap)
        crew = lap / "workspaces" / "crew"
        put(crew / "team.md", "# Team\n\n## Members\n\n- kim: Kim Park (K)\n- jo: Jo Lee (J)\n\n## Former members\n")
        sh(crew, "init", "-q")
        sh(crew, "symbolic-ref", "HEAD", "refs/heads/main")
        ident(crew)
        sh(crew, "add", "-A")
        sh(crew, "commit", "-qm", "team start")
        team_git = tmp / "crew.git"
        sh(tmp, "clone", "-q", "--bare", str(crew), str(team_git))
        rc, out = run("sync")
        check("a team workspace leaves this Marty's repository, its files kept",
              (rc, tracked(lap, "workspaces/crew"), (crew / "tasks.md").exists(),
               "/crew/" in read(lap / "workspaces" / ".gitignore"), in_origin("workspaces/.gitignore")),
              (0, False, True, True, True))
        at(desk)
        rc, out = run("sync")
        rc2, st = run("status")
        check("status there: listed as a team workspace, not joined, not saved", "not joined here" in st, True)
        check("the desktop: its unsaved edit stays on disk, out of the repository, with a note to join",
              (rc, "now a team workspace" in out, "/marty-team join" in out, tracked(desk, "workspaces/crew"),
               "desk notes" in read(desk / "workspaces" / "crew" / "tasks.md"), in_origin("workspaces/crew/tasks.md")),
              (0, True, True, False, True, False))
        at(lap)
        rc, out = run("sync")
        check("...and nothing comes back into the laptop's team folder",
              (rc, "desk notes" in read(crew / "tasks.md"), sh(crew, "status", "--porcelain").stdout), (0, False, ""))
        at(desk)
        put(desk / "me" / "settings.md", "- name: Kim Park\n")
        rc, out = run("join", str(team_git), "crew", mod=team)
        left = desk / "me" / "_left-behind" / "crew-2026-12-15" / "tasks.md"
        check("joining there moves the old copy aside and clones the team's",
              (rc, left.exists() and "desk notes" in read(left), (desk / "workspaces" / "crew" / "team.md").exists(),
               "_left-behind" in out), (0, True, True, True))
        rc, out = run("sync")
        check("...and the joined workspace stays out", (rc, tracked(desk, "workspaces/crew/team.md")), (0, False))
        sh(lap / "workspaces" / "crew", "remote", "add", "origin", str(team_git))
        at(lap)
        rc, out = run("setup", "--origin", str(team_git), "--replace")
        check("your Marty can't use a team workspace's repository", (rc, "team workspace crew" in out), (2, True))

        # Things git would save as a link
        at(lap)
        nest = lap / "workspaces" / "acme" / "code"
        put(nest / "app.py", "print(1)\n")
        sh(nest, "init", "-q")
        rc, out = run("sync")
        check("a git repository inside your data: refused, nothing saved",
              (rc, "workspaces/acme/code is a git repository" in out, tracked(lap, "workspaces/acme/code")), (2, True, False))
        shutil.rmtree(nest / ".git")
        run("sync")
        real_me = tmp / "me-elsewhere"
        shutil.move(str(lap / "me"), str(real_me))
        os.symlink(str(real_me), str(lap / "me"))
        rc, out = run("sync", "--auto")
        check("a linked me/: refused even at session start", (rc, "me is a link" in out), (2, True))
        os.unlink(lap / "me")
        shutil.move(str(real_me), str(lap / "me"))
        sh(lap, "checkout", "-q", "--detach")
        rc, out = run("sync")
        check("a detached HEAD: refused", (rc, "detached" in out), (2, True))
        sh(lap, "checkout", "-q", "main")

        # Privacy: checked once a day, and a repository made public is caught
        looks[str(own)] = "public"
        rc, out = run("sync")
        check("checked today already: no second look", rc, 0)
        os.environ["MARTY_TODAY"] = "2026-12-16"
        put(lap / "me" / "me.md", "Next day.\n")
        rc, out = run("sync")
        check("the next day it looks again, and won't push to a public repository",
              (rc, "public repository" in out, in_origin("me/me.md") and "Next day" in sh(own, "show", "main:me/me.md").stdout),
              (2, True, False))
        del looks[str(own)]
        os.environ["MARTY_TODAY"] = "2026-12-15"

        # A binary file changed on both computers
        at(desk)
        run("sync")
        at(lap)
        run("sync")
        (lap / "me" / "blob.bin").write_bytes(b"\0lap0")
        run("sync")
        at(desk)
        run("sync")
        (desk / "me" / "blob.bin").write_bytes(b"\0desk1")
        run("sync")
        at(lap)
        (lap / "me" / "blob.bin").write_bytes(b"\0lap1")
        rc, out = run("sync")
        check("a binary file changed on both computers waits for a decision",
              (rc, "can't be merged line by line" in out, merging()), (1, True, True))
        rc, out = run("sync")
        check("...sync never commits it on its own", (rc, merging()), (1, True))
        run("resolve", "me/blob.bin", "--theirs")
        rc, out = run("sync")
        check("resolve --theirs takes the other computer's", (rc, (lap / "me" / "blob.bin").read_bytes()), (0, b"\0desk1"))

        # A workspace becomes a team workspace here after the other computer already pushed edits to it
        duo = lap / "workspaces" / "duo"
        put(duo / "workspace.md", "# Workspace: Duo\n")
        put(duo / "tasks.md", "# Duo\n\n## Open\n\n- [ ] DUO-1 One\n\n## Done\n")
        run("sync")
        at(desk)
        run("sync")
        put(desk / "workspaces" / "duo" / "tasks.md", "# Duo\n\n## Open\n\n- [ ] DUO-1 One, desk edit\n\n## Done\n")
        put(desk / "workspaces" / "duo" / "new.md", "The desk's new file.\n")
        run("sync")
        at(lap)
        put(duo / "team.md", "# Team\n\n## Members\n\n- kim: Kim Park (K)\n- jo: Jo Lee (J)\n\n## Former members\n")
        sh(duo, "init", "-q")
        ident(duo)
        sh(duo, "add", "-A")
        sh(duo, "commit", "-qm", "team start")
        rc, out = run("sync")
        kept_dir = lap / "me" / "_left-behind" / "duo-2026-12-15-other-computer"
        check("a conversion racing the other computer: its versions are kept, the team folder untouched",
              (rc, "other-computer" in out, "desk edit" in read(duo / "tasks.md"), (duo / "new.md").exists(),
               "desk edit" in read(kept_dir / "tasks.md"), (kept_dir / "new.md").exists(),
               sh(duo, "status", "--porcelain").stdout, tracked(lap, "workspaces/duo"), in_origin("workspaces/duo/new.md")),
              (0, True, False, False, True, True, "", False, False))

        # Every push URL is checked
        sh(lap, "config", "--add", "remote.origin.pushurl", str(own))
        sh(lap, "config", "--add", "remote.origin.pushurl", "https://github.com/someone/public-marty")
        put(lap / "me" / "me.md", "Two push URLs.\n")
        rc, out = run("sync")
        check("a public second push URL stops the push", (rc, "public repository" in out), (2, True))
        sh(lap, "config", "--unset-all", "remote.origin.pushurl")
        run("sync")

        # What a .gitignore in the data leaves out doesn't block; a link deeper in the data does
        vend = lap / "workspaces" / "acme" / "vendor"
        put(vend / "x.txt", "x\n")
        sh(vend, "init", "-q")
        put(lap / "workspaces" / "acme" / ".gitignore", "/vendor/\n")
        rc, out = run("sync")
        check("a nested repository the data's own .gitignore leaves out doesn't block",
              (rc, tracked(lap, "workspaces/acme/vendor/x.txt")), (0, False))
        os.symlink(str(tmp), str(lap / "workspaces" / "acme" / "drop"))
        rc, out = run("sync")
        check("a link deeper in the data is caught", (rc, "workspaces/acme/drop is a link" in out), (2, True))
        os.unlink(lap / "workspaces" / "acme" / "drop")

        # origin pushing to the template: --replace gets out of it
        stuck = clone(own, tmp / "stuck")
        at(stuck)
        run("setup", "--apply")
        sh(stuck, "remote", "set-url", "--push", "origin", str(tpl))
        rc, out = run("setup", "--origin", str(own))
        check("origin pushing to the template: setup says to --replace", (rc, "--replace" in out), (2, True))
        rc, out = run("setup", "--origin", str(own), "--replace", "--apply")
        check("...and --replace gets out of it", (rc, remotes()["origin"][1] == [str(own)]), (0, True))
        at(lap)

        # repo_sync: no keeps the automatic syncs away
        put(lap / "me" / "settings.md", "- name: Kim Park\n- repo_sync: no   # I'll save by hand\n")
        rc, out = run("sync", "--auto")
        check("repo_sync: no: sync --auto does nothing", (rc, out, len(dirty()) > 0), (0, "", True))
        run("sync")

        # origin with a history of its own (created with a README)
        seed = tmp / "seed"
        sh(tmp, "init", "-q", str(seed))
        sh(seed, "symbolic-ref", "HEAD", "refs/heads/main")
        ident(seed)
        put(seed / "README.md", "# other\n")
        sh(seed, "add", "-A")
        sh(seed, "commit", "-qm", "init")
        readme = tmp / "readme.git"
        sh(tmp, "clone", "-q", "--bare", str(seed), str(readme))
        rc, out = run("setup", "--origin", str(readme), "--replace", "--apply")
        rc, out = run("sync")
        check("sync refuses an origin with an unrelated history", (rc, "created with a README" in out), (2, True))
        run("setup", "--origin", str(own), "--replace", "--apply")
        check("--replace points origin back", same_repo(remotes()["origin"][1][0], str(own)), True)

        # origin still the template while marty fetches it too
        twin = clone(tpl, tmp / "twin")
        at(twin)
        sh(twin, "remote", "add", "marty", str(tpl))
        sh(twin, "remote", "set-url", "--push", "marty", NO_PUSH)
        rc, out = run("setup")
        check("origin and marty both the template: setup removes origin, not 'already set up'",
              (rc, "remove remote origin" in out), (0, True))

        # A Marty whose history isn't the template's
        lone = tmp / "lone"
        lone.mkdir()
        sh(lone, "init", "-q")
        ident(lone)
        put(lone / "README.md", "# old\n")
        sh(lone, "add", "-A")
        sh(lone, "commit", "-qm", "old")
        at(lone)
        run("setup", "--apply")
        rc, out = run("update")
        check("update refuses an unconnected history, pointing at the fix", (rc, "README, Updating" in out), (2, True))

        # url parsing
        check("urls: alias, https, ssh, scp, .GIT and doubled slashes",
              (same_repo("git@github-home:Orlev01/marty.git", "https://github.com/orlev01/marty"),
               same_repo("ssh://git@github.com/Orlev01/marty.git", "https://github.com/Orlev01/marty.git"),
               same_repo("https://github.com//Orlev01/marty.GIT/", "https://github.com/Orlev01/marty"),
               same_repo("git@github.com:dana/marty.git", "https://github.com/Orlev01/marty.git")),
              (True, True, True, False))
    finally:
        REPO, team.REPO, tasks.REPO, TEMPLATE_URL, CHECK = saved
        for k in ("GIT_CONFIG_GLOBAL", "GIT_CONFIG_NOSYSTEM", "MARTY_TODAY"):
            os.environ.pop(k, None)
        os.environ.update(saved_env)
        shutil.rmtree(tmp, ignore_errors=True)
    print(f"\n{passed} passed, {failed} failed")
    return 0 if failed == 0 else 1


if __name__ == "__main__":
    if "--self-test" in sys.argv:
        sys.exit(self_test())
    sys.exit(main())
