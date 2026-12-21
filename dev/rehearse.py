#!/usr/bin/env python3
"""Marty rehearsal: three teammates use the template end to end, in a scratch folder.

    python3 dev/rehearse.py [--keep]

It copies this working tree (tracked files plus new ones that aren't ignored) into a scratch template,
then plays the whole team story with the real tools and checks each step: install, a team workspace
made from first-name owners, joining without a workspace name, open editing, two people taking the
same task number, the transcripts setting both ways, a hand-edited .gitignore surviving an update and
a sync, joining from an older Marty with a clashing folder, a second computer, an update that sets a
product edit aside, connectors, and the brief. Local repositories only: never the network, never your
own git identity or settings (it runs with a throwaway HOME and git config). --keep leaves the scratch
folder for a look. Exit 0 when every check passes. Python 3.8+, no dependencies.
"""
from __future__ import annotations

import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
results = []


def check(name: str, ok: bool, detail: str = ""):
    results.append(ok)
    print(f"{'PASS' if ok else 'FAIL'}  {name}" + ("" if ok else f"\n      {detail[:900]}"))


def main() -> int:
    keep = "--keep" in sys.argv
    tmp = Path(tempfile.mkdtemp(prefix="marty-rehearsal-")).resolve()
    home = tmp / "home"
    (home / ".codex").mkdir(parents=True)
    gitconfig = tmp / "gitconfig"
    gitconfig.write_text("[user]\n\tname = Rehearsal\n\temail = rehearsal@example.com\n[commit]\n\tgpgsign = false\n"
                         "[tag]\n\tgpgsign = false\n[init]\n\tdefaultBranch = main\n", encoding="utf-8")
    env = {k: v for k, v in os.environ.items()
           if not k.startswith(("GIT_", "MARTY_", "CLAUDE_CONFIG_DIR", "CODEX_HOME"))}
    env.update(HOME=str(home), GIT_CONFIG_GLOBAL=str(gitconfig), GIT_CONFIG_NOSYSTEM="1", GIT_TERMINAL_PROMPT="0",
               MARTY_TODAY="2026-12-21", MARTY_TEMPLATE_URL=str(tmp / "template.git"))

    def sh(cwd: Path, *cmd) -> tuple:
        r = subprocess.run(list(cmd), cwd=str(cwd), env=env, capture_output=True, text=True, timeout=300)
        return r.returncode, r.stdout + r.stderr

    def tool(cwd: Path, name: str, *args) -> tuple:
        return sh(cwd, sys.executable, f"tools/{name}.py", *args)

    def ident(repo: Path, name: str):
        for k, v in (("user.name", name), ("user.email", f"{name.lower().replace(' ', '.')}@example.com")):
            sh(repo, "git", "config", k, v)

    def read(p: Path) -> str:
        return p.read_text(encoding="utf-8") if p.exists() else ""

    try:
        # ── the template: this working tree, as a repository people clone
        work = tmp / "template-work"
        files = [f for f in subprocess.run(["git", "ls-files", "-z", "-co", "--exclude-standard"], cwd=str(ROOT),
                                           capture_output=True).stdout.decode().split("\0") if f]
        for f in files:
            if (ROOT / f).is_file():
                (work / f).parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(str(ROOT / f), str(work / f))
        sh(work, "git", "init", "-q")
        sh(work, "git", "add", "-A")
        sh(work, "git", "commit", "-qm", "template")
        sh(tmp, "git", "clone", "-q", "--bare", str(work), str(tmp / "template.git"))
        for b in ("crew", "kim-me"):
            sh(tmp, "git", "init", "-q", "--bare", str(tmp / f"{b}.git"))

        # ── Kim installs, and keeps tasks the old way: first names as owners
        kim = tmp / "kim"
        sh(tmp, "git", "clone", "-q", str(tmp / "template.git"), str(kim))
        tool(kim, "scaffold", "me", "--name", "Kim Park")
        tool(kim, "scaffold", "workspace", "crew", "--name", "Crew", "--kind", "company")
        tool(kim, "scaffold", "project", "crew", "pilot", "--goal", "Run the pilot")
        tool(kim, "tasks", "add", "--to", "pilot", "Send the pilot plan", "--due", "2026-12-23")
        tool(kim, "tasks", "add", "--to", "pilot", "Review the deck", "--owner", "Jo")
        tool(kim, "tasks", "add", "--to", "pilot", "Price it", "--for", "Jo")
        tool(kim, "tasks", "add", "--to", "pilot", "Client follow-up", "--for", "Dana")
        _, out = tool(kim, "tasks", "add", "--to", "pilot", "Old thing", "--owner", "Lee")
        old_id = re.search(r"PIL-\d+", out).group(0)
        tool(kim, "tasks", "done", old_id)
        check("install: the app's repository never sees your data", sh(kim, "git", "status", "--porcelain")[1] == "")

        # ── init: names become handles, the plan lists what it can't match
        members = ["--member", "Kim Park", "--member", "Jo Lee", "--member", "Lee Ash"]
        rc, out = tool(kim, "team", "init", "crew", *members)
        check("init's plan turns first-name owners into handles and lists a client it can't match",
              rc == 0 and "name team members by handle in 3 task(s)" in out and "for:Dana (1)" in out, out)
        rc, out = tool(kim, "team", "init", "crew", *members, "--apply")
        kp = read(kim / "workspaces/crew/projects/pilot/tasks/kim-park.md")
        tm = read(kim / "workspaces/crew/team.md")
        check("init --apply: owner:jo-lee, for:jo-lee, a closed task too, the name and transcripts recorded",
              rc == 0 and "Review the deck owner:jo-lee" in kp and "Price it for:jo-lee" in kp and
              re.search(rf"\[x\] {old_id} Old thing owner:lee-ash", kp) is not None and
              "- workspace: crew" in tm and "- transcripts: local" in tm, out + kp)
        ident(kim / "workspaces/crew", "Kim Park")
        tool(kim, "team", "remote", "crew", str(tmp / "crew.git"), "--confirm-private")
        rc, out = tool(kim, "repo", "sync")
        check("Kim's first sync pushes the team workspace", rc == 0 and "pushed" in out, out)
        tool(kim, "repo", "setup", "--me", str(tmp / "kim-me.git"), "--confirm-private", "--apply")
        rc, out = tool(kim, "repo", "sync")
        check("me/ backs up to its own repository", rc == 0 and out.count("pushed") >= 1, out)

        # ── Jo joins without giving the workspace's name
        jo = tmp / "jo"
        sh(tmp, "git", "clone", "-q", str(tmp / "template.git"), str(jo))
        tool(jo, "scaffold", "me", "--name", "Jo Lee")
        rc, out = tool(jo, "team", "join", str(tmp / "crew.git"))
        check("join with no name: the folder takes the name team.md records",
              rc == 0 and (jo / "workspaces/crew/team.md").exists() and "you: jo-lee" in out, out)
        ident(jo / "workspaces/crew", "Jo Lee")
        rc, out = tool(jo, "tasks", "list", "--owner", "me", "--workspace", "crew")
        check("Jo's Marty sees the tasks Kim wrote for Jo as Jo's", "Review the deck" in out, out)

        # ── open editing, and two people taking the same number
        tool(jo, "tasks", "note", "PIL-1", "Client wants a PDF")
        tool(jo, "tasks", "add", "--to", "pilot", "Book the venue")
        rc, out = tool(jo, "team", "sync", "crew")
        _, out_k = tool(kim, "tasks", "add", "--to", "pilot", "Draft the contract")
        rc, out = tool(kim, "team", "sync", "crew")
        check("sync names Kim's task that Jo changed, and renumbers Kim's new task whose number Jo took",
              rc == 0 and "YOUR TASKS A TEAMMATE CHANGED: PIL-1 (note)" in out and "RENUMBERED YOUR NEW TASKS" in out, out)
        tool(kim, "tasks", "add", "--to", "pilot", "A note to self", "--for", "Kim Park")
        rc, out = tool(kim, "tasks", "brief")
        owe = out.split("You owe:")[-1].splitlines()[0] if "You owe:" in out else ""
        check("the brief never lists you as someone you owe (a task for: yourself)",
              "jo-lee" in owe and "kim-park" not in owe, out)

        # ── transcripts: local by default, shared by setting, and back
        tr = kim / "workspaces/crew/projects/pilot/meetings/transcripts"
        tr.mkdir(parents=True, exist_ok=True)
        (tr / "call-2026-12-21.md").write_text("Raw words, local.\n", encoding="utf-8")
        tool(kim, "team", "sync", "crew")
        check("transcripts: local keeps a raw transcript off the shared repository",
              "call-2026-12-21" not in sh(kim / "workspaces/crew", "git", "ls-files")[1])
        rc, out = tool(kim, "team", "settings", "crew", "--transcripts", "shared")
        (tr / "call-2026-12-22.md").write_text("Raw words, shared.\n", encoding="utf-8")
        tool(kim, "team", "sync", "crew")
        tool(jo, "team", "sync", "crew")
        check("transcripts: shared sends a raw transcript to a teammate",
              (jo / "workspaces/crew/projects/pilot/meetings/transcripts/call-2026-12-22.md").exists(), out)
        tool(kim, "team", "settings", "crew", "--transcripts", "local")
        (tr / "call-2026-12-23.md").write_text("Raw words, local again.\n", encoding="utf-8")
        tool(kim, "team", "sync", "crew")
        tool(jo, "team", "sync", "crew")
        check("transcripts: back to local keeps new ones home, and the shared one stays",
              not (jo / "workspaces/crew/projects/pilot/meetings/transcripts/call-2026-12-23.md").exists() and
              (jo / "workspaces/crew/projects/pilot/meetings/transcripts/call-2026-12-22.md").exists())

        # ── a team that took the transcripts line out by hand, before the setting existed
        gi = kim / "workspaces/crew/.gitignore"
        team_md = kim / "workspaces/crew/team.md"
        team_md.write_text(re.sub(r"## Settings\n\n(- .*\n)+\n", "", read(team_md)), encoding="utf-8")
        gi.write_text("\n".join(l for l in read(gi).splitlines() if "meetings/transcripts" not in l
                                and "transcripts: shared" not in l) + "\n# Transcripts are shared\n", encoding="utf-8")
        tool(kim, "team", "sync", "crew")
        before = read(gi)
        (work / "README.md").write_text(read(work / "README.md") + "\nA new version.\n", encoding="utf-8")
        sh(work, "git", "commit", "-qam", "template, next version")
        sh(work, "git", "push", "-q", str(tmp / "template.git"), "main")
        rc, out = tool(kim, "repo", "update")
        (tr / "call-2026-12-24.md").write_text("Shared by the hand-edited .gitignore.\n", encoding="utf-8")
        rc2, out2 = tool(kim, "team", "sync", "crew")
        check("a hand-edited .gitignore (no transcripts line) survives repo.py update and team.py sync, and shares",
              rc == 0 and "Updated" in out and read(gi) == before and
              "call-2026-12-24" in sh(kim / "workspaces/crew", "git", "ls-files")[1], out + out2)

        # ── Lee joins from an older Marty that already has a workspace called crew
        lee = tmp / "lee"
        sh(tmp, "git", "clone", "-q", str(tmp / "template.git"), str(lee))
        tool(lee, "scaffold", "me", "--name", "Lee Ash")
        tool(lee, "scaffold", "workspace", "crew", "--name", "Crew", "--kind", "company")
        tool(lee, "scaffold", "project", "crew", "pilot", "--goal", "Lee's own pilot notes")
        _, out = tool(lee, "tasks", "add", "--to", "pilot", "Lee's own open task")
        lee_old = re.search(r"PIL-\d+", out).group(0)
        rc, out = tool(lee, "team", "join", str(tmp / "crew.git"), "crew")
        check("join refuses your own folder of the same name and points at set-aside", rc == 2 and "set-aside" in out, out)
        rc, out = tool(lee, "team", "set-aside", "crew", "--apply")
        rc2, out2 = tool(lee, "team", "join", str(tmp / "crew.git"), "crew")
        ident(lee / "workspaces/crew", "Lee Ash")
        moved_id = lee_old.replace("PIL-", "PILO-")
        rc3, out3 = tool(lee, "tasks", "move", moved_id, "--to", "crew/pilot")
        (lee / "workspaces/_archive").mkdir(exist_ok=True)
        shutil.move(str(lee / "workspaces/crew-old"), str(lee / "workspaces/_archive/crew-old"))
        rc4, out4 = tool(lee, "tasks", "list", "--owner", "me", "--workspace", "crew")
        rc5, out5 = tool(lee, "team", "sync", "crew")
        check("from an older Marty: set-aside, join, move the open task across, archive the old copy, sync",
              rc == rc2 == rc3 == rc5 == 0 and "Lee's own open task" in out4 and "pushed" in out5 and
              "Old thing" in read(lee / "workspaces/crew/projects/pilot/tasks/kim-park.md"),
              "\n".join((out, out2, out3, out4, out5)))

        # ── a second computer, and an update that sets a product edit aside
        kim2 = tmp / "kim2"
        sh(tmp, "git", "clone", "-q", str(tmp / "template.git"), str(kim2))
        rc, out = tool(kim2, "repo", "restore", str(tmp / "kim-me.git"))
        check("a second computer rebuilds from me/: me/ and every workspace it lists",
              rc == 0 and (kim2 / "workspaces/crew/team.md").exists(), out)
        (work / "SKILLS.md").write_text(read(work / "SKILLS.md") + "\nAnother version.\n", encoding="utf-8")
        sh(work, "git", "commit", "-qam", "template, a further version")
        sh(work, "git", "push", "-q", str(tmp / "template.git"), "main")
        (kim2 / "AGENTS.md").write_text(read(kim2 / "AGENTS.md") + "\nMy own tweak.\n", encoding="utf-8")
        rc, out = tool(kim2, "repo", "update")
        aside = list((kim2 / "me/_product-edits").glob("*/AGENTS.md"))
        check("update replaces the app and keeps an edited product file in me/_product-edits/",
              rc == 0 and aside and "My own tweak" in read(aside[0]) and "My own tweak" not in read(kim2 / "AGENTS.md"), out)

        # ── connectors
        tool(kim, "sources", "connector-add", "Linear", "--workspace", "crew", "--url", "https://mcp.linear.app/mcp",
             "--what", "engineering issues")
        tool(kim, "sources", "connector-add", "Microsoft 365", "--mine", "--how", "turn it on in your agent")
        rc, out = tool(kim, "sources", "connectors", "--agent", "codex")
        check("connectors: the team's list and yours, a display name as a slug, Codex's step for what's missing",
              rc == 0 and "MISSING linear" in out and "MISSING microsoft-365" in out and "codex mcp login linear" in out, out)

        # ── the app's commands are in sync for every agent
        rc, out = sh(kim, sys.executable, "tools/agents.py", "--check")
        check("agents.py --check: every agent's command wrappers match .agents/skills", rc == 0, out)
    finally:
        if keep:
            print(f"\nScratch folder kept: {tmp}")
        else:
            shutil.rmtree(tmp, ignore_errors=True)
    print(f"\n{sum(results)} passed, {len(results) - sum(results)} failed")
    return 0 if all(results) else 1


if __name__ == "__main__":
    sys.exit(main())
