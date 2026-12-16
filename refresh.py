"""Refresh the agent in one step. Standard library only. Prints results only.

  python refresh.py           fetch new public notices (incremental, no key) -> rescore -> rebuild dashboard
                              -> check briefs against the new data
  python refresh.py --publish after the briefs are rewritten: no download, check the briefs, rebuild the dashboard,
                              then HubSpot and git push. Publishes nothing if the check fails
  python refresh.py --push    refresh, and publish in the same run if the briefs still pass: also apply the HubSpot sync (needs HUBSPOT_TOKEN in crm/.env) and, when this
                              folder is its own git repo, commit and push the refreshed outputs

Stages: run_all.py --real (fetch + score + holdout + HubSpot dry-run plan) -> top 3 check -> app/build.py
        (and docs/index.html for GitHub Pages when docs/ exists) -> verify_briefs.py -> optional push.
If the top 3 changed, the briefs and outreach drafts are stale: ask Claude to "rewrite the briefs"
(skills/tender-signal-brief), then run python verify_briefs.py. Exit code: 0 all fresh, 2 briefs stale, 1 a stage failed.
"""
import argparse
import json
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
OUT = HERE / "output"


def say(stage, status, detail=""):
    print("%-10s %-5s %s" % (stage, status, detail), flush=True)


def run(args, timeout=5400):
    r = subprocess.run([sys.executable, "-X", "utf8"] + args, cwd=HERE, capture_output=True, text=True,
                       encoding="utf-8", errors="replace", timeout=timeout)
    lines = [l for l in (r.stdout + r.stderr).splitlines() if l.strip()]
    return r.returncode == 0, lines


def norm(name):
    return re.sub(r"\b(plc|ltd|limited|llp|uk|group)\b|[^a-z0-9]", "", name.lower())


def top3():
    try:
        d = json.loads((OUT / "accounts.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return [], {}
    return [a["company"] for a in d["accounts"][:3]], d.get("meta", {})


def brief_companies():
    p = OUT / "briefs.md"
    if not p.exists():
        return []
    return re.findall(r"^## \d+\.\s+(.+)$", p.read_text(encoding="utf-8"), flags=re.M)[:3]


def git(*args):
    return subprocess.run(["git"] + list(args), cwd=HERE, capture_output=True, text=True)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--push", action="store_true", help="apply the HubSpot sync and git push (only with the owner's OK)")
    ap.add_argument("--publish", action="store_true", help="publish rewritten briefs without a new download (only with the owner's OK)")
    ap.add_argument("--profile", default="autogenai")
    a = ap.parse_args(argv)
    if a.profile != "autogenai":
        global OUT
        OUT = HERE / "output" / a.profile
    start = time.time()
    old_top, old_meta = top3()
    print("Refresh - data before: newest notice %s" % (old_meta.get("newest") or "none")[:10])

    if not a.publish:
        ok, lines = run(["run_all.py", "--real", "--profile", a.profile])
        keep = [l for l in lines if l.startswith(("score", "ranked", "holdout", "RESULT"))]
        say("pipeline", "PASS" if ok else "FAIL", " | ".join(keep)[:400] if keep else (lines[-1:] or [""])[0])
        if not ok:
            return 1

    new_top, meta = top3()
    say("data", "PASS", "newest notice %s, oldest %s" % ((meta.get("newest") or "")[:10], (meta.get("oldest") or "")[:10]))
    if "capped" in meta.get("run", ""):
        say("data", "FAIL", "page limit hit, some notices were not read: do not publish these outputs")
        return 1
    moved = [c for c in new_top if norm(c) not in {norm(x) for x in old_top}]
    say("top 3", "PASS", ", ".join(new_top) + ("  (new: %s)" % ", ".join(moved) if moved else "  (unchanged)"))

    ok, lines = run(["app/build.py"])
    say("dashboard", "PASS" if ok else "FAIL", (lines[-1:] or [""])[0][:200])
    if not ok:
        return 1
    moved_top = {norm(c) for c in new_top} != {norm(c) for c in brief_companies()}
    ok, lines = run(["verify_briefs.py", "--profile", a.profile])
    stale = moved_top or not ok
    if (HERE / "docs").is_dir():  # docs/ is the public page: it only ever gets a dashboard whose briefs passed
        if not stale:
            shutil.copyfile(HERE / "app" / "index.html", HERE / "docs" / "index.html")
        say("pages", "SKIP" if stale else "PASS", "docs/ left as it was: briefs do not match the new data" if stale else "docs/index.html updated")
    # new data moves the 12-month numbers, so briefs go stale even when the top 3 stays
    if stale:
        arch = OUT / "archive"
        arch.mkdir(exist_ok=True)
        tag = (old_meta.get("newest") or "old")[:10]
        for f in ("briefs.md", "outreach-drafts.md"):
            if (OUT / f).exists() and not (arch / f.replace(".md", "-%s.md" % tag)).exists():
                shutil.copyfile(OUT / f, arch / f.replace(".md", "-%s.md" % tag))
    say("briefs", "STALE" if stale else "PASS",
        ("%s: ask Claude to rewrite the briefs and drafts (skills/tender-signal-brief), then python refresh.py --publish; old copies in output/archive/"
         % ("top 3 changed" if moved_top else "numbers moved")) if stale else (lines[-1:] or [""])[0][:200])

    failed = False
    if a.push or a.publish:
        if ok and not stale:
            r, lines = run(["crm/hubspot_sync.py", "--apply", "--profile", a.profile], timeout=900)
            no_key = any("HUBSPOT_TOKEN not set" in l for l in lines)
            failed = not r and not no_key
            say("hubspot", "PASS" if r else "SKIP" if no_key else "FAIL", (lines[-1:] or [""])[0][:200])
        else:
            say("hubspot", "SKIP", "briefs not verified: fix them first")
        if stale or not ok:
            say("git", "SKIP", "briefs do not match the new data: rewrite and verify them, then push")
        elif failed:
            say("git", "SKIP", "HubSpot sync failed: fix it, then run python refresh.py --publish again")
        elif (HERE / ".git").exists():
            git("add", "-A")
            if git("diff", "--cached", "--quiet").returncode:
                git("commit", "-m", "Refresh %s" % time.strftime("%Y-%m-%d"))
                p = git("push")
                failed = p.returncode != 0
                say("git", "PASS" if p.returncode == 0 else "FAIL", (p.stderr or p.stdout).strip().splitlines()[-1:] or "pushed")
            else:
                say("git", "SKIP", "nothing changed")
        else:
            say("git", "SKIP", "this folder is not its own git repo (push from the public copy)")

    print("RESULT: %s in %d s" % ("BRIEFS STALE" if stale else "PASS" if ok and not failed else "FAIL", time.time() - start))
    return 2 if stale else 0 if ok and not failed else 1


if __name__ == "__main__":
    sys.exit(main())
