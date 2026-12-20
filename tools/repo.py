#!/usr/bin/env python3
"""Marty repo tool: keep the app and your data apart, sync your data, and update the app.

The Marty folder is the app: a git clone of the Marty template. Nobody saves anything to it, so an
update just moves it to the template's latest version (it never merges). Its .gitignore leaves out
your data, which saves to repositories of its own:

    me/                 yours: settings, weekly plans, your people, your settings for each workspace.
                        Its own private repository (your backup, and how a second computer gets it).
    workspaces/<ws>/    a team workspace (it has team.md) is a repository shared with your teammates
                        (tools/team.py); any other workspace can have a private repository of its own,
                        or stay on this computer.

Each workspace with a repository is listed in me/workspaces/<ws>.md (its `- repo:` line), so a second
computer rebuilds everything from me/ alone. No repository sits inside another one's files.

    python3 tools/repo.py status
        The app's version, and each of your folders: where it saves, and what isn't saved yet.
    python3 tools/repo.py setup [--me URL] [--workspace WS URL]... [--confirm-private] [--apply]
        Shows the plan; --apply does it. Makes me/ (or a workspace) its own repository and points
        it at URL, an empty private repository of yours. Refuses the template, a public GitHub
        repository, and one it can't reach; a host it can't check needs --confirm-private. Also
        makes sure the app never pushes to the template.
    python3 tools/repo.py sync [--no-push] [--auto]
        One sync for everything: commit, bring in what your other computer or your teammates
        pushed, and push, for me/, every private workspace repository, and every team workspace.
        Stops on a conflict and says what to decide. --auto (session start, /marty-update) leaves
        me/ and private workspaces alone with repo_sync: off in me/settings.md.
    python3 tools/repo.py resolve PATH... [--theirs | --drop]
        Settle a file a sync couldn't merge line by line (PATH from the Marty folder, e.g.
        me/settings.md): keep yours as it is on disk, take the other side's, or let it go.
    python3 tools/repo.py update [--check]
        Move the app to the template's latest version. Product files you edited are copied to
        me/_product-edits/<date>/ first, then restored, so nothing is lost and nothing merges.
        --check only lists what's new.
    python3 tools/repo.py restore ME_URL
        On a second computer, in a fresh Marty folder: fetch me/ from ME_URL, then every
        workspace its `- repo:` lines list.
    python3 tools/repo.py adopt OLD_FOLDER [--apply]
        In a fresh Marty folder: bring me/ and workspaces/ (team workspaces with their own git
        history) across from an older Marty folder, which stays as it was: your backup.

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
TEMPLATE_URL = os.environ.get("MARTY_TEMPLATE_URL") or "https://github.com/Orlev01/marty.git"  # a fork can name its own
TEMPLATE_BRANCH = "main"
NO_PUSH = "DISABLED-never-push-to-the-template"
DATA_GITIGNORE = ["# On this computer only, never saved (written by tools/repo.py)", ".tasks.lock", ".tasks-*.tmp",
                  ".batch*.json", "memory-pass.log", "_left-behind/", "**/sources/state.md", "**/sources/pulled/",
                  "sources-state.md", ".DS_Store"]
OLD_DATA = ("memory", "missions", "people", "ideas")  # data folders of a Marty from before workspaces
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
            raise Refuse(f"Marty can't check whether {url} is private. If it is, say so: {how or 'python3 tools/repo.py setup --me URL --confirm-private --apply'}")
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


def remotes(root: Path | None = None) -> dict:
    """{name: ([fetch urls], [push urls])}: a remote can have more than one of each."""
    root = root or REPO
    return {n: (team.urls(root, n), team.urls(root, n, push=True))
            for n in team.git(root, "remote", check=False).stdout.split()}


def disabled(pushes: list) -> bool:
    return bool(pushes) and all(u.startswith("DISABLED") for u in pushes)


def template_like(url: str, extra: str | None = None) -> bool:
    return bool(url) and (same_repo(url, TEMPLATE_URL) or bool(extra and same_repo(url, extra)))


# ── the app: the Marty folder's own repository ──────────────────────────────

def app_is_repo() -> bool:
    return team.marty_repo()


def template_remote() -> str | None:
    """The app's remote that points at the Marty template: a fresh clone's `origin`, or `marty` in a
    Marty set up before the app and the data were kept apart."""
    if not app_is_repo():
        return None
    rems = remotes()
    for n in sorted(rems, key=lambda n: (n != "origin", n != "marty", n)):
        if any(template_like(u) for u in rems[n][0]):
            return n
    return None


def guard_template() -> list:
    """Every remote of the app that fetches from the template gets a push URL that can't work."""
    done = []
    for n, (fetch, push) in remotes().items():
        if any(template_like(u) for u in fetch) and not disabled(push):
            git("remote", "set-url", "--push", n, NO_PUSH)
            done.append(n)
    return done


def data_tracked() -> list:
    """Files under me/ or workspaces/ that the app's repository saves: an older Marty, which kept
    your data and the product in one repository."""
    if not app_is_repo():
        return []
    return zsplit(git("ls-files", "-z", "--", "me", "workspaces", *OLD_DATA).stdout)


def product_edits() -> list:
    """Product files changed or deleted on disk since the app's last version (your data folders are
    left out by the app's .gitignore)."""
    if not app_is_repo():
        return []
    out = []
    for e in zsplit(git("status", "--porcelain=v1", "-z", "--untracked-files=no").stdout):
        path = e[3:]
        if not path.startswith(("me/", "workspaces/")):
            out.append((e[:2].strip(), path))
    return out


def count(rng: str, root: Path | None = None) -> int:
    r = team.git(root or REPO, "rev-list", "--count", rng, check=False)
    return int(r.stdout.strip() or 0) if r.returncode == 0 else 0


def ref_exists(ref: str, root: Path | None = None) -> bool:
    return team.git(root or REPO, "rev-parse", "-q", "--verify", ref, check=False).returncode == 0


# ── your data: me/ and each workspace ───────────────────────────────────────

def data_repos() -> list:
    """[(label, folder, kind)] for each data folder that is its own repository; kind is 'me',
    'private' or 'team'. Workspaces first, me/ last (a sync may note a workspace's repo in me/)."""
    out = []
    root = REPO / "workspaces"
    for d in sorted(root.iterdir()) if root.is_dir() else []:
        if d.is_dir() and not d.name.startswith(("_", ".")) and (d / ".git").exists():
            out.append((f"workspaces/{d.name}", d, "team" if (d / "team.md").exists() else "private"))
    if (REPO / "me" / ".git").exists():
        out.append(("me", REPO / "me", "me"))
    return out


def local_only() -> list:
    """Workspaces that save nowhere but this computer."""
    root = REPO / "workspaces"
    return [d.name for d in sorted(root.iterdir()) if root.is_dir() and d.is_dir() and not d.name.startswith(("_", "."))
            and (d / "workspace.md").exists() and not (d / ".git").exists()] if root.is_dir() else []


def has_files(d: Path) -> bool:
    return d.is_dir() and any(f.is_file() and f.name not in JUNK for f in d.rglob("*"))


def origin_url(root: Path) -> str | None:
    u = team.urls(root, "origin")
    return u[0] if u else None


def write_ignore(root: Path):
    gi = root / ".gitignore"
    have = read(gi).splitlines() if gi.exists() else []
    missing = [l for l in DATA_GITIGNORE if l not in have]
    if missing:
        gi.write_text("\n".join(have + ([""] if have else []) + missing) + "\n", encoding="utf-8")


def commit_all(root: Path, msg: str) -> int:
    """Commit everything changed in a data repository; the number of files committed."""
    team.git(root, "add", "-A")
    n = len([l for l in team.git(root, "diff", "--cached", "--name-only").stdout.splitlines() if l])
    if n:
        r = team.git(root, "commit", "-q", "-m", msg, check=False)
        if r.returncode != 0:
            err = (r.stderr or r.stdout).strip()
            if "tell me who you are" in err.lower() or "user.email" in err:
                raise Refuse("git doesn't know who you are on this computer. Once: git config --global user.name "
                             "\"Your Name\" and git config --global user.email you@example.com, then sync again")
            raise Refuse(f"git commit in {rel(root)}: {err[:300]}")
    return n


def rel(p: Path) -> str:
    try:
        return p.resolve().relative_to(REPO.resolve()).as_posix() or "."
    except ValueError:
        return str(p)


def check_remote(root: Path, url: str, confirmed: bool, how: str):
    """A data repository's remote: never the template, never public, reachable, and empty or this
    repository's own history."""
    if template_like(url, next(iter(remotes().get(template_remote() or "", ([], []))[0]), None)):
        raise Refuse("that's the Marty template, which is public: your data needs a private repository of its own")
    v = CHECK(url)
    if v == "public":
        raise Refuse(f"{url} is a public repository: everything in {rel(root)}/ would be published. Make it "
                     "private, or create a private one")
    if v == "unknown" and on_github(url):
        raise Refuse(f"couldn't confirm that {url} is private (no network?). Nothing changed: try again")
    if v == "unknown" and not confirmed:
        raise Refuse(f"Marty can't check whether {url} is private. If it is, say so: {how}")
    r = team.git(REPO, "ls-remote", "--heads", url, check=False, timeout=60)
    if r.returncode != 0:
        raise Refuse(f"can't reach {url}: create it first (completely empty), and check this computer can push to "
                     "it (for GitHub: gh auth login once, or an SSH key)")
    if r.stdout.strip():  # it has work in it: only this repository's own history will do
        if not ref_exists("HEAD", root) if (root / ".git").exists() else True:
            raise Refuse(f"{url} already holds other work: use a completely empty repository (or, to fetch your "
                         "data from it on this computer, python3 tools/repo.py restore)")
        team.git(root, "fetch", "-q", url, "+refs/heads/*:refs/marty-check/*", timeout=600)
        refs = team.git(root, "for-each-ref", "--format=%(refname)", "refs/marty-check").stdout.split()
        try:
            mine = [x for x in refs if team.git(root, "merge-base", "HEAD", x, check=False).returncode == 0]
        finally:
            for x in refs:
                team.git(root, "update-ref", "-d", x, check=False)
        if not mine:
            raise Refuse(f"{url} already holds other work: use a completely empty repository")


def plan_data_repo(label: str, root: Path, url: str, confirmed: bool) -> list:
    how = (f"python3 tools/repo.py setup {'--me' if label == 'me' else '--workspace ' + root.name} {url} "
           "--confirm-private --apply")
    if (root / "team.md").exists():
        raise Refuse(f"{label} is a team workspace: it already has its own repository (python3 tools/team.py status "
                     f"{root.name})")
    if not root.is_dir():
        raise Refuse(f"no {label}/ folder here" + ("" if label == "me" else f" (workspaces/{root.name})"))
    have = origin_url(root) if (root / ".git").exists() else None
    if have and same_repo(have, url):
        return [(f"{label}: already saves to {url}", lambda: None)]
    if have:
        raise Refuse(f"{label} already saves to {have}. To move it, point that repository's owner at the new one by "
                     "hand; Marty won't swap a backup silently")
    steps = [(f"{label}: check that {url} is private, reachable and empty",
              lambda: check_remote(root, url, confirmed, how))]
    if not (root / ".git").exists():
        steps.append((f"{label}: becomes its own git repository (branch main)", lambda: (
            team.git(root, "init", "-q"), team.git(root, "symbolic-ref", "HEAD", "refs/heads/main"))))
    steps.append((f"{label}: a .gitignore keeps locks, source state and the memory-pass log on this computer",
                  lambda: write_ignore(root)))
    steps.append((f"{label}: saves to {url}", lambda: (
        team.git(root, "remote", "add", "origin", url), vet_origin(url, root=root, confirmed=confirmed, how=how))))
    steps.append((f"{label}: first commit of everything in it", lambda: commit_all(root, f"Marty: {label}")))
    if label != "me":
        steps.append((f"me/workspaces/{root.name}.md notes the repository, so your other computers fetch it",
                      lambda: team.record_repo(root.name, url)))
    return steps


def pull_data(label: str, root: Path) -> bool:
    """Merge in what your other computer pushed. False when a conflict waits on [client]."""
    br = team.git(root, "symbolic-ref", "-q", "--short", "HEAD", check=False).stdout.strip() or "main"
    before = team.head(root)
    r = team.git(root, "fetch", "-q", "origin", check=False, timeout=600)
    if r.returncode != 0:
        raise Refuse(f"couldn't reach {origin_url(root)}: {(r.stderr or r.stdout).strip()[:200]}")
    if not ref_exists(f"refs/remotes/origin/{br}", root):
        return True
    if not team.upstream(root):
        team.git(root, "branch", "-q", "--set-upstream-to", f"origin/{br}", check=False)
    r = team.git(root, "merge", "--no-edit", "--allow-unrelated-histories", f"origin/{br}", check=False)
    if r.returncode != 0:
        if team.index_conflicts(root):
            print("  brought in your other computer's changes, with conflicts:\n"
                  + team.conflict_report(*team.waiting(root), f"python3 tools/repo.py resolve {label}/<path>",
                                         "repo.py sync again"))
            return False
        raise Refuse(f"git merge in {label}: {(r.stderr or r.stdout).strip()[:300]}")
    now = team.head(root)
    if before and now and before != now:
        n = len([f for f in team.git(root, "diff", "--name-only", before, now).stdout.splitlines() if f])
        print(f"  from your other computer: {n} file(s) changed")
    return True


def sync_data(label: str, root: Path, push: bool) -> int:
    print(f"{label}:")
    if (root / ".git" / "MERGE_HEAD").exists():
        lines, decide = team.waiting(root)
        if lines or decide:
            print("  still conflicted:\n" + team.conflict_report(lines, decide, f"python3 tools/repo.py resolve "
                                                                 f"{label}/<path>", "repo.py sync again"))
            return 1
        team.git(root, "add", "-A")
        team.git(root, "commit", "-q", "--no-edit")
        print("  merge finished")
    else:
        n = commit_all(root, f"Marty sync: {tasks.today().isoformat()}")
        if n:
            print(f"  committed {n} change(s)")
    url = origin_url(root)
    if not url:
        print(f"  saved on this computer only: python3 tools/repo.py setup {'--me' if label == 'me' else '--workspace ' + root.name} "
              "<url> backs it up")
        return 0
    if not pull_data(label, root):
        return 1
    if not push:
        return 0
    up = team.upstream(root)
    if up and not count(f"{up}..HEAD", root):
        print("  up to date")
        return 0
    for u in team.urls(root, "origin", push=True):
        if template_like(u):
            raise Refuse(f"{label} pushes to the Marty template ({u}): never. Point it at your own private repository")
        vet_origin(u, root=root, how=f"python3 tools/repo.py setup {'--me' if label == 'me' else '--workspace ' + root.name} "
                                     f"{u} --confirm-private --apply")
    r = team.git(root, "push", "-u", "origin", "HEAD", check=False, timeout=600)
    if r.returncode != 0:  # your other computer pushed meanwhile
        if not pull_data(label, root):
            return 1
        r = team.git(root, "push", "-u", "origin", "HEAD", check=False, timeout=600)
        if r.returncode != 0:
            raise Refuse(f"git push in {label}: {(r.stderr or r.stdout).strip()[:300]}")
    print("  pushed")
    return 0


def note_repos():
    """Keep me/workspaces/<ws>.md's `- repo:` lines current: they're how a second computer finds them."""
    if not (REPO / "me").is_dir():
        return
    for label, root, kind in data_repos():
        if kind == "me":
            continue
        url = origin_url(root)
        f = REPO / "me" / "workspaces" / f"{root.name}.md"
        if url and not (f.exists() and re.search(rf"^- repo:\s*{re.escape(url)}\s*$", read(f), re.M)):
            team.record_repo(root.name, url)


def repo_sync_off() -> bool:
    v = tasks.settings().get("repo_sync", "on").split("#")[0].strip().lower()
    return v in ("off", "false", "no", "0")


# ── commands ────────────────────────────────────────────────────────────────

def cmd_status(a) -> int:
    rem = template_remote()
    print("The app (this Marty folder):")
    if not app_is_repo():
        print("  not a git clone of the Marty template, so updates can't reach it (README, Installing)")
    elif not rem:
        print("  none of its remotes is the Marty template, so updates can't reach it")
    else:
        print(f"  version {team.git(REPO, 'log', '-1', '--format=%h %cs', check=False).stdout.strip()} "
              f"from {remotes()[rem][0][0]} ({rem}{'' if disabled(remotes()[rem][1]) else ', PUSH NOT DISABLED: run setup'})")
    old = data_tracked()
    if old:
        print(f"  saves {len(old)} file(s) of your data with the product (an older layout): bring it into a fresh "
              "copy with `repo.py adopt` (README, Updating)")
    for st, path in product_edits()[:10]:
        print(f"  product file edited: {path} ({st}): an update copies it to me/_product-edits/ first")
    print("Your data:")
    if not (REPO / "me").is_dir():
        print("  no me/ yet (/marty-onboard sets you up; on a second computer: python3 tools/repo.py restore <url>)")
    for label, root, kind in data_repos():
        url = origin_url(root) or "this computer only"
        dirty = len([l for l in team.git(root, "status", "--porcelain").stdout.splitlines() if l])
        up = team.upstream(root)
        ahead = count(f"{up}..HEAD", root) if up else 0
        bits = [f"{dirty} unsaved change(s)" if dirty else "", f"{ahead} commit(s) not pushed" if ahead else "",
                "MERGE WAITING" if (root / ".git" / "MERGE_HEAD").exists() else ""]
        print(f"  {label} ({'team' if kind == 'team' else 'private'}): {url}"
              + (" — " + ", ".join(b for b in bits if b) if any(bits) else ""))
    if (REPO / "me").is_dir() and not (REPO / "me" / ".git").exists():
        print("  me: this computer only (python3 tools/repo.py setup --me <url> backs it up)")
    for ws in local_only():
        print(f"  workspaces/{ws}: this computer only (python3 tools/repo.py setup --workspace {ws} <url> backs it up)")
    return 0


def cmd_setup(a) -> int:
    steps = []
    if app_is_repo():
        rem = template_remote()
        for n, (fetch, push) in remotes().items():
            if any(template_like(u) for u in fetch) and not disabled(push):
                steps.append((f"the app: never push to the template through `{n}` (its push URL becomes {NO_PUSH})",
                              guard_template))
                break
        if not rem:
            print("Note: none of the app's remotes is the Marty template, so `repo.py update` can't reach it.")
        if data_tracked():
            print("Note: this Marty folder saves your data with the product (an older layout). Bring the data into a "
                  "fresh copy instead: README, Updating (python3 tools/repo.py adopt).")
    else:
        print("Note: this Marty folder isn't a git clone of the template, so `repo.py update` can't reach it.")
    if a.me:
        steps += plan_data_repo("me", REPO / "me", a.me, a.confirm_private)
    for ws, url in a.workspace or []:
        steps += plan_data_repo(f"workspaces/{ws}", REPO / "workspaces" / ws, url, a.confirm_private)
    if not steps:
        print("Nothing to set up. To back up your data: --me URL, --workspace WS URL (an empty private repository each).")
        return 0
    for desc, _ in steps:
        print(f"  - {desc}")
    if not a.apply:
        print("Nothing changed yet: run the same command with --apply.")
        return 0
    for _, fn in steps:
        fn()
    print("Done. Next: python3 tools/repo.py sync")
    return 0


def cmd_sync(a) -> int:
    rc, did = 0, 0
    off = a.auto and repo_sync_off()
    for label, root, kind in data_repos():
        if kind == "me":
            note_repos()  # before me/ commits, so its repo lines go out with it
        if off and kind != "team":
            continue
        did += 1
        try:
            if kind == "team":
                rc = max(rc, team.sync_one(team.team_workspaces(root.name)[0], not a.no_push))
            else:
                rc = max(rc, sync_data(label, root, not a.no_push))
        except Refuse as e:
            print(f"  not synced: {e}")
            rc = max(rc, 2)
    if off:
        print("repo_sync: off in me/settings.md: me/ and private workspaces weren't synced")
    elif not did:
        print("Nothing to sync: your data is on this computer only. To back it up: python3 tools/repo.py setup "
              "--me <url> (and --workspace <ws> <url>)")
    if data_tracked():
        print("Note: this Marty folder still saves your data with the product (an older layout): README, Updating.")
    return rc


def cmd_resolve(a) -> int:
    groups = {}
    for raw in a.paths:
        p = (REPO / raw).resolve() if not Path(raw).is_absolute() else Path(raw).resolve()
        owner = next((root for _, root, _ in sorted(data_repos(), key=lambda x: -len(str(x[1])))
                      if p == root.resolve() or root.resolve() in p.parents), None)
        if not owner:
            raise Refuse(f"{raw} isn't in me/ or a workspace with a repository")
        groups.setdefault(owner, []).append(p.relative_to(owner.resolve()).as_posix())
    for root, paths in groups.items():
        for line in team.resolve_paths(root, paths, "theirs" if a.theirs else "drop" if a.drop else "keep"):
            print(f"  {rel(root)}/{line}")
    print("Then: python3 tools/repo.py sync")
    return 0


def cmd_update(a) -> int:
    rem = template_remote()
    if not rem:
        raise Refuse("this Marty folder isn't a git clone of the Marty template, so there's nothing to update from. "
                     f"Install a fresh copy (git clone {TEMPLATE_URL}) and bring your data across: "
                     "python3 tools/repo.py adopt <this folder> (README, Updating)")
    guard_template()
    r = git("fetch", "-q", rem, check=False, timeout=600)
    if r.returncode != 0:
        raise Refuse(f"couldn't reach the template: {(r.stderr or r.stdout).strip()[:200]}")
    ref = f"refs/remotes/{rem}/{TEMPLATE_BRANCH}"
    if not ref_exists(ref):
        raise Refuse(f"the template has no {TEMPLATE_BRANCH} branch")
    if data_tracked() or count(f"{ref}..HEAD"):
        raise Refuse("this Marty folder has commits of its own (an older layout saved your data, or changes, with the "
                     "product), so it can't simply move to the new version. Install a fresh copy beside it and bring "
                     f"your data across: git clone {TEMPLATE_URL} <new folder>, then in the new folder: python3 "
                     "tools/repo.py adopt <this folder> --apply. This folder stays as it is: your backup "
                     "(README, Updating)")
    new = team.git(REPO, "log", "--format=%h %s", f"HEAD..{ref}").stdout.splitlines()
    edits = product_edits()
    if a.check or not new:
        print(f"{len(new)} new change(s) in the template" + (":" if new else ": up to date"))
        for l in new[:20]:
            print(f"  {l}")
        if edits:
            print("Product files you edited (an update copies them to me/_product-edits/ first, then restores them): "
                  + ", ".join(p for _, p in edits))
        return 0
    if edits:
        aside = REPO / "me" / "_product-edits" / tasks.today().isoformat()
        n = 2
        while aside.exists():
            aside = aside.with_name(f"{tasks.today().isoformat()}-{n}")
            n += 1
        for st, path in edits:
            if (REPO / path).is_file():
                (aside / path).parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(str(REPO / path), str(aside / path))
        git("checkout", "--", *[p for _, p in edits])
        print(f"Your edits to {len(edits)} product file(s) are in {rel(aside)}/. Put what you need in me/ (your "
              "skills, your template overrides), where updates never reach.")
    r = git("merge", "--ff-only", "-q", ref, check=False)
    if r.returncode != 0:
        raise Refuse(f"couldn't move to the new version: {(r.stderr or r.stdout).strip()[:300]}")
    print(f"Updated: {len(new)} change(s). Start a new session so your agent reads the new version.")
    return 0


def cmd_restore(a) -> int:
    me = REPO / "me"
    if (me / ".git").exists():
        have = origin_url(me)
        if have and not same_repo(have, a.url):
            raise Refuse(f"me/ here already saves to {have}, not {a.url}")
        print("me/ is here already")
    else:
        if has_files(me):
            raise Refuse("me/ already has data on this computer. Restore into a fresh Marty folder, or back it up with "
                         "python3 tools/repo.py setup --me <url>")
        if template_like(a.url):
            raise Refuse("that's the Marty template, not your data")
        if CHECK(a.url) == "public":
            raise Refuse(f"{a.url} is public: your data belongs in a private repository. Make it private first")
        if me.exists():
            shutil.rmtree(me)
        r = team.git(REPO, "clone", "-q", a.url, "me", check=False, timeout=600)
        if r.returncode != 0:
            shutil.rmtree(me, ignore_errors=True)
            raise Refuse(f"couldn't fetch {a.url}: {(r.stderr or r.stdout).strip()[:200]}")
        if not has_files(me):
            shutil.rmtree(me, ignore_errors=True)
            raise Refuse(f"{a.url} is empty: back up me/ on your first computer first (python3 tools/repo.py setup --me "
                         f"{a.url} --apply, then sync)")
        print(f"me/: fetched from {a.url}")
    got = 0
    for f in sorted((me / "workspaces").glob("*.md")):
        m = re.search(r"^- repo:\s*(\S+)\s*$", read(f), re.M)
        if not m:
            continue
        ws, url = f.stem, m.group(1)
        dest = REPO / "workspaces" / ws
        if (dest / ".git").exists():
            print(f"workspaces/{ws}: here already")
            continue
        if has_files(dest):
            print(f"workspaces/{ws}: a folder of that name is here already, so it wasn't fetched")
            continue
        if dest.exists():
            shutil.rmtree(dest)
        dest.parent.mkdir(parents=True, exist_ok=True)
        r = team.git(dest.parent, "clone", "-q", url, ws, check=False, timeout=600)
        if r.returncode != 0:
            shutil.rmtree(dest, ignore_errors=True)
            print(f"workspaces/{ws}: couldn't fetch {url} ({(r.stderr or r.stdout).strip()[:120]})")
            continue
        if (dest / "team.md").exists():
            team.merge_setup(dest)
        got += 1
        print(f"workspaces/{ws}: fetched ({'team' if (dest / 'team.md').exists() else 'private'})")
    print(f"Done: {got} workspace(s) fetched. Next: python3 tools/repo.py sync")
    return 0


def cmd_adopt(a) -> int:
    old = Path(a.old).expanduser().resolve()
    if old == REPO.resolve():
        raise Refuse("that's this folder: give the older Marty folder")
    found = [d for d in ("me", "workspaces") + OLD_DATA if (old / d).is_dir()]
    if not found:
        raise Refuse(f"{old} has no me/ or workspaces/ (is it a Marty folder?)")
    busy = [d for d in found if has_files(REPO / d)]
    if busy:
        raise Refuse(f"this Marty folder already has data in {', '.join(busy)}/: adopt only into a fresh copy")
    local = old / ".claude" / "settings.local.json"
    print(f"Bring your data across from {old}:")
    for d in found:
        print(f"  - copy {d}/" + (" (team workspaces keep their own git history)" if d == "workspaces" else ""))
    if local.exists() and not (REPO / ".claude" / "settings.local.json").exists():
        print("  - copy .claude/settings.local.json (Claude Code's settings for this computer)")
    print(f"  {old} itself isn't changed: it stays as your backup.")
    if not a.apply:
        print("Nothing changed yet: run the same command with --apply.")
        return 0
    for d in found:
        if (REPO / d).exists():
            shutil.rmtree(REPO / d)
        shutil.copytree(str(old / d), str(REPO / d), symlinks=True)
    if local.exists() and not (REPO / ".claude" / "settings.local.json").exists():
        (REPO / ".claude").mkdir(exist_ok=True)
        shutil.copy2(str(local), str(REPO / ".claude" / "settings.local.json"))
    tasks._SETTINGS_CACHE.clear()
    tasks._TEAM_CACHE.clear()
    for label, root, kind in data_repos():
        if kind == "team":
            team.merge_setup(root)
    note_repos()
    print("Done.")
    if set(found) & set(OLD_DATA):
        print("  Your data is from before workspaces: python3 tools/migrate.py --workspace \"<name>\" shows the move.")
    nxt = [] if (REPO / "me" / ".git").exists() else ["python3 tools/repo.py setup --me <url> --apply"]
    nxt += [f"python3 tools/repo.py setup --workspace {ws} <url> --apply" for ws in local_only()]
    if nxt:
        print("  To back it up, give each folder an empty private repository of its own:\n    " + "\n    ".join(nxt))
    print("  Then: python3 tools/repo.py sync")
    return 0


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="repo.py", description=__doc__.split("\n\n")[0])
    sub = ap.add_subparsers(dest="cmd")
    p = sub.add_parser("status", help="the app's version, and where each of your folders saves")
    p.set_defaults(fn=cmd_status)
    p = sub.add_parser("setup", help="back up me/ or a workspace in a private repository of its own")
    p.add_argument("--me", metavar="URL")
    p.add_argument("--workspace", nargs=2, action="append", metavar=("WS", "URL"))
    p.add_argument("--confirm-private", action="store_true", help="for a host Marty can't check: you've made sure it's private")
    p.add_argument("--apply", action="store_true")
    p.set_defaults(fn=cmd_setup)
    p = sub.add_parser("sync", help="one sync for me/, private workspaces and team workspaces")
    p.add_argument("--no-push", action="store_true")
    p.add_argument("--auto", action="store_true", help="session start: respects repo_sync: off")
    p.set_defaults(fn=cmd_sync)
    p = sub.add_parser("resolve", help="settle a file a sync couldn't merge line by line")
    p.add_argument("paths", nargs="+")
    g = p.add_mutually_exclusive_group()
    g.add_argument("--theirs", action="store_true")
    g.add_argument("--drop", action="store_true")
    p.set_defaults(fn=cmd_resolve)
    p = sub.add_parser("update", help="move the app to the template's latest version")
    p.add_argument("--check", action="store_true")
    p.set_defaults(fn=cmd_update)
    p = sub.add_parser("restore", help="second computer: fetch me/, then every workspace it lists")
    p.add_argument("url")
    p.set_defaults(fn=cmd_restore)
    p = sub.add_parser("adopt", help="bring your data across from an older Marty folder")
    p.add_argument("old")
    p.add_argument("--apply", action="store_true")
    p.set_defaults(fn=cmd_adopt)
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
    os.environ["MARTY_TODAY"] = "2026-12-20"
    saved_env = {k: os.environ.pop(k) for k in list(os.environ)
                 if k.startswith(("GIT_AUTHOR_", "GIT_COMMITTER_", "GIT_CONFIG"))}  # a launcher's identity
    empty = tmp / "gitconfig"
    empty.write_text("[user]\n\tname = Kim\n\temail = kim@example.com\n[commit]\n\tgpgsign = false\n", encoding="utf-8")
    os.environ.update(GIT_CONFIG_GLOBAL=str(empty), GIT_CONFIG_NOSYSTEM="1")  # never the machine's config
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

    def run(*argv):
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf), contextlib.redirect_stderr(buf):
            rc = main(list(argv))
        return rc, buf.getvalue()

    def sh(cwd, *args):
        return subprocess.run(["git", "-C", str(cwd)] + list(args), capture_output=True, text=True,
                              env=dict(os.environ, GIT_TERMINAL_PROMPT="0"))

    def put(p: Path, text: str):
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(text, encoding="utf-8")

    def bare(name):
        b = tmp / f"{name}.git"
        sh(tmp, "init", "-q", "--bare", str(b))
        sh(b, "symbolic-ref", "HEAD", "refs/heads/main")
        return b

    try:
        CHECK = lambda url: next((v for k, v in looks.items() if same_repo(k, url)),  # noqa: E731
                                 "local" if url_parts(url)[0] is None else "unknown")  # never the network
        work = tmp / "template-work"
        work.mkdir()
        sh(work, "init", "-q")
        sh(work, "symbolic-ref", "HEAD", "refs/heads/main")
        put(work / "README.md", "# Marty\n")
        put(work / "tools" / "x.py", "VERSION = 1\n")
        put(work / ".gitignore", "/me/\n/workspaces/\n.tasks.lock\n")
        sh(work, "add", "-A")
        sh(work, "commit", "-q", "-m", "template v1")
        tpl = tmp / "template.git"
        sh(tmp, "clone", "-q", "--bare", str(work), str(tpl))
        sh(work, "remote", "add", "origin", str(tpl))
        TEMPLATE_URL = str(tpl)

        # A fresh install: the app is a clone of the template
        app = tmp / "app"
        sh(tmp, "clone", "-q", str(tpl), str(app))
        at(app)
        put(app / "me" / "settings.md", "- name: Kim Park\n")
        put(app / "workspaces" / "home" / "workspace.md", "# Workspace: Home\n\n- key: HOM\n")
        rc, out = run("status")
        check("status: the app, and data on this computer only",
              (rc, "version" in out, "me: this computer only" in out, "workspaces/home: this computer only" in out),
              (0, True, True, True))
        rc, out = run("sync")
        check("sync with nothing backed up says how", (rc, "Nothing to sync" in out), (0, True))
        rc, out = run("setup")
        check("setup offers to stop pushes to the template", ("never push to the template" in out, "--apply" in out),
              (True, True))
        run("setup", "--apply")
        check("setup disables the template's push URL", sh(app, "remote", "get-url", "--push", "origin").stdout.strip(),
              NO_PUSH)
        me_git = bare("me")
        looks["https://github.com/kim/marty-me"] = "public"
        rc, out = run("setup", "--me", "https://github.com/kim/marty-me", "--apply")
        check("setup refuses a public repository for your data", (rc, "public" in out, (app / "me" / ".git").exists()),
              (2, True, False))
        rc, out = run("setup", "--me", str(tpl), "--apply")
        check("setup refuses the template for your data", (rc, "template" in out), (2, True))
        busy = tmp / "busy.git"
        sh(tmp, "clone", "-q", "--bare", str(tpl), str(busy))
        rc, out = run("setup", "--me", str(busy), "--apply")
        check("setup refuses a repository that holds other work", (rc, "other work" in out, (app / "me" / ".git").exists()),
              (2, True, False))
        rc, out = run("setup", "--me", str(me_git))
        check("setup --me shows the plan and changes nothing", (rc, "--apply" in out, (app / "me" / ".git").exists()),
              (0, True, False))
        home_git = bare("home")
        rc, out = run("setup", "--me", str(me_git), "--workspace", "home", str(home_git), "--apply")
        check("setup makes me/ and a workspace repositories of their own, and notes the workspace's",
              (rc, (app / "me" / ".git").exists(), (app / "workspaces" / "home" / ".git").exists(),
               f"- repo: {home_git}" in read(app / "me" / "workspaces" / "home.md")), (0, True, True, True))
        check("the app's repository never sees your data", sh(app, "status", "--porcelain").stdout.strip(), "")
        rc, out = run("sync")
        check("one sync saves and pushes each folder",
              (rc, out.count("pushed"), bool(sh(me_git, "log", "--oneline").stdout.strip()),
               "settings.md" in sh(me_git, "ls-tree", "-r", "--name-only", "main").stdout), (0, 2, True, True))
        check("locks and the memory-pass log stay on this computer",
              ".tasks.lock" in read(app / "me" / ".gitignore") and "memory-pass.log" in read(app / "me" / ".gitignore"),
              True)
        rc, out = run("status")
        check("status shows where each folder saves", (str(me_git) in out, str(home_git) in out), (True, True))

        # A second computer
        app2 = tmp / "app2"
        sh(tmp, "clone", "-q", str(tpl), str(app2))
        at(app2)
        rc, out = run("restore", str(me_git))
        check("restore fetches me/, then every workspace it lists",
              (rc, (app2 / "me" / "settings.md").exists(), (app2 / "workspaces" / "home" / "workspace.md").exists()),
              (0, True, True))
        put(app2 / "workspaces" / "home" / "notes.md", "From computer two\n")
        put(app2 / "me" / "settings.md", "- name: Kim Park\n- plan_day: mon\n")
        rc, out = run("sync")
        at(app)
        put(app / "me" / "weeks" / "2026-W52.md", "# Week\n")
        rc, out = run("sync")
        check("each computer brings in the other's changes", (rc, "from your other computer" in out,
                                                              (app / "workspaces" / "home" / "notes.md").exists(),
                                                              "plan_day" in read(app / "me" / "settings.md")),
              (0, True, True, True))
        put(app / "me" / "settings.md", "- name: Kim Park\n- plan_day: tue\n")
        run("sync")
        at(app2)
        put(app2 / "me" / "settings.md", "- name: Kim Park\n- plan_day: wed\n")
        rc, out = run("sync")
        check("a conflict stops that folder's sync and says how to settle it",
              (rc, "resolve me/" in out or "<<<<<<<" in read(app2 / "me" / "settings.md")), (1, True))
        put(app2 / "me" / "settings.md", "- name: Kim Park\n- plan_day: wed\n")
        rc, out = run("sync")
        check("once settled, the next sync finishes the merge and pushes", (rc, "merge finished" in out, "pushed" in out),
              (0, True, True))
        rc, out = run("sync", "--auto")
        put(app2 / "me" / "settings.md", "- name: Kim Park\n- plan_day: wed\n- repo_sync: off\n")
        rc, out = run("sync", "--auto")
        check("repo_sync: off leaves me/ alone at session start", (rc, "repo_sync: off" in out, "me:" in out), (0, True, False))

        # Updates replace the app; your edits to product files are set aside
        at(app)
        put(work / "tools" / "x.py", "VERSION = 2\n")
        sh(work, "commit", "-qam", "template v2")
        sh(work, "push", "-q", "origin", "main")
        put(app / "README.md", "# Marty\n\nMy own note.\n")
        rc, out = run("update", "--check")
        check("update --check lists what's new and the edits it would set aside",
              (rc, "template v2" in out, "README.md" in out, read(app / "tools" / "x.py")), (0, True, True, "VERSION = 1\n"))
        rc, out = run("update")
        check("update moves the app to the new version, never merging",
              (rc, read(app / "tools" / "x.py"), sh(app, "rev-parse", "HEAD").stdout == sh(tpl, "rev-parse", "main").stdout),
              (0, "VERSION = 2\n", True))
        check("...and your edit to a product file is kept in me/_product-edits/",
              ("My own note" in read(app / "me" / "_product-edits" / "2026-12-20" / "README.md"), read(app / "README.md")),
              (True, "# Marty\n"))
        rc, out = run("update")
        check("update when there's nothing new", (rc, "up to date" in out), (0, True))

        # An older Marty: data saved with the product in one repository
        old = tmp / "old"
        sh(tmp, "clone", "-q", str(tpl), str(old))
        put(old / ".gitignore", ".tasks.lock\n")
        put(old / "me" / "settings.md", "- name: Kim Park\n")
        put(old / "workspaces" / "acme" / "workspace.md", "# Workspace: Acme\n\n- key: ACM\n")
        crew = old / "workspaces" / "crew"
        put(crew / "workspace.md", "# Workspace: Crew\n\n- key: CRW\n")
        put(crew / "team.md", "## Members\n\n- kim: Kim Park (K)\n- jo: Jo Lee (J)\n")
        sh(crew, "init", "-q")
        sh(crew, "add", "-A")
        sh(crew, "commit", "-qm", "team")
        crew_git = bare("crew")
        sh(crew, "remote", "add", "origin", str(crew_git))
        put(old / "workspaces" / ".gitignore", "/crew/\n")
        sh(old, "add", "-A")
        sh(old, "commit", "-qm", "my data, old style")
        at(old)
        rc, out = run("update")
        check("update refuses an older Marty that saved data with the product, pointing at adopt",
              (rc, "adopt" in out, sh(old, "log", "-1", "--format=%s").stdout.strip()), (2, True, "my data, old style"))
        fresh = tmp / "fresh"
        sh(tmp, "clone", "-q", str(tpl), str(fresh))
        at(fresh)
        rc, out = run("adopt", str(old))
        check("adopt shows the plan and changes nothing", (rc, "--apply" in out, (fresh / "me").exists()), (0, True, False))
        rc, out = run("adopt", str(old), "--apply")
        check("adopt brings me/ and workspaces/ across, team workspaces with their history, and lists them",
              (rc, (fresh / "me" / "settings.md").exists(), (fresh / "workspaces" / "acme" / "workspace.md").exists(),
               (fresh / "workspaces" / "crew" / ".git").exists(), f"- repo: {crew_git}" in read(fresh / "me" / "workspaces" / "crew.md"),
               "setup --workspace acme" in out, (old / "me" / "settings.md").exists()),
              (0, True, True, True, True, True, True))
        check("after adopt, the app's repository holds no data", sh(fresh, "status", "--porcelain").stdout.strip(), "")
        rc, out = run("adopt", str(old), "--apply")
        check("adopt refuses a folder that has data already", (rc, "already has data" in out), (2, True))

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
