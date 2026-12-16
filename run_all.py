"""Award Radar Agent: the whole weekly pipeline in one command. Standard library only. Prints results only.

  python run_all.py                 SAMPLE mode (default when no keys or exports): fixtures only, no network,
                                    everything lands in connectors/out/sample/ and output/sample-enriched/
  python run_all.py --real          real mode: each tool runs from its export in connectors/in/<name>.csv
                                    or its API key (env or connectors/.env); a tool with neither is SKIPped
  python run_all.py --real --push   also push to HubSpot and post the Slack digest (needs keys)
  python run_all.py --tests         run every unit test first

Stages: inputs (7 connectors) -> headcount CSV -> score (fetch_and_score.py --headcount --signals)
        -> activation (HubSpot outcomes + sequence plan, Nooks call list, Slack digest) -> feedback (refit proposal, holdout).
Sample data never mixes with real outputs: the sample path writes only to the sample folders.
Commands and schedule: TECHNICAL.md.
"""
import argparse
import csv
import glob
import json
import os
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from connectors import base  # noqa: E402

INPUTS = ["clay", "salesnav", "lead_forensics", "intent", "tussell", "stotles", "reed_jobs"]
CSV_ONLY = {"salesnav", "intent"}           # no API: export file only
NO_CSV = {"reed_jobs"}                      # API only
SNAPSHOT = "2026-12-06T02:00"               # sample runs score the cached snapshot, so numbers repeat
RESULTS = []
SUMMARY = {}


def say(stage, status, detail=""):
    RESULTS.append((stage, status, str(detail)))
    print("%-22s %-5s %s" % (stage, status, detail))


def run(args, timeout=1800):
    """Run a step with the same Python; return (ok, last non-empty stdout line, all output)."""
    env = dict(os.environ, PYTHONIOENCODING="utf-8")
    p = subprocess.run([sys.executable] + args, cwd=HERE, capture_output=True, text=True, encoding="utf-8", timeout=timeout, env=env)
    lines = [l for l in p.stdout.splitlines() if l.strip()]
    err = [l for l in p.stderr.splitlines() if l.strip()]
    if len(lines) > 1 and lines[-1].strip() == "PASS":  # feedback.py ends with a bare PASS: show the line with numbers
        lines = lines[:-1]
    return p.returncode == 0, (lines[-1] if lines else (err[-1] if err else "")), p.stdout + p.stderr


def stage_tests():
    files = sorted(glob.glob(str(HERE / "test_*.py"))) + sorted(glob.glob(str(HERE / "connectors" / "test_*.py"))) + sorted(glob.glob(str(HERE / "crm" / "test_*.py")))
    mods = [Path(f).relative_to(HERE).with_suffix("").as_posix().replace("/", ".") for f in files]
    ok, _, out = run(["-m", "unittest"] + mods)
    ran = next((l for l in out.splitlines() if l.startswith("Ran ")), "Ran ? tests")
    say("tests", "PASS" if ok else "FAIL", ran + ("" if ok else " - rerun: python -m unittest -v"))
    return ok


def stage_inputs(sample):
    for name in INPUTS:
        mod = __import__("connectors." + name, fromlist=["KEY"])
        if sample:
            args = ["--sample"]
        else:
            export = HERE / "connectors" / "in" / ("%s.csv" % name)
            if export.exists() and name not in NO_CSV:
                args = ["--csv", str(export)]
            elif getattr(mod, "KEY", None) and base.env(mod.KEY) and name not in CSV_ONLY:
                args = []
            else:
                say("in: " + name, "SKIP", ("no %s" % mod.KEY) if name in NO_CSV else "no export in connectors/in/%s.csv and no key" % name)
                continue
        ok, line, _ = run(["-m", "connectors." + name] + args, timeout=600)
        say("in: " + name, "PASS" if ok else "FAIL", line.split(": ", 1)[-1])


def stage_headcount(sample):
    """Clay rows win over Sales Navigator rows for the same company. Writes an account-level CSV for enrichment.py."""
    folder = base.OUT / "sample" if sample else base.OUT
    rows = {}
    for name in ("salesnav", "clay"):  # clay last, so it overwrites
        p = folder / ("%s.json" % name)
        if not p.exists():
            continue
        for r in json.loads(p.read_text(encoding="utf-8")).get("rows", []):
            if r.get("bid_team_headcount") in (None, ""):
                continue
            key = (r.get("ch_number") or r["company"]).strip().upper()
            rows[key] = {"company": r["company"], "ch_number": r.get("ch_number", ""), "bid_team_headcount": r["bid_team_headcount"],
                         "source": "SAMPLE" if sample else (r.get("source") or name), "as_of": r.get("as_of", "")}
    if not rows:
        say("headcount", "SKIP", "no Clay or Sales Navigator rows")
        return None
    out = folder / "headcount.csv"
    with open(out, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=["company", "ch_number", "bid_team_headcount", "source", "as_of"])
        w.writeheader()
        w.writerows(rows.values())
    say("headcount", "PASS", "%d companies -> %s" % (len(rows), out.relative_to(HERE).as_posix()))
    return out


def stage_score(sample, headcount, offline, as_of, profile):
    if offline and not list((HERE / "cache").glob("*.gz")):
        if sample and (HERE / "output" / "sample-enriched" / "accounts.json").exists():
            say("score", "SKIP", "no cache/ in a fresh clone: later stages use the saved output/sample-enriched/accounts.json")
            return True
        say("score", "FAIL", "no cache/: run once without --offline to fetch public notices (first run takes about an hour)")
        return False
    folder = base.OUT / "sample" if sample else base.OUT
    args = ["fetch_and_score.py", "--profile", profile, "--days", "365"]
    if offline:
        args.append("--offline")
    if as_of:
        args += ["--as-of", as_of]
    if headcount:
        args += ["--headcount", str(headcount)]
    import signals as SIG
    has_signals = any((folder / ("%s.json" % n)).exists() for n in SIG.SOURCES)
    if has_signals:
        args += ["--signals", str(folder)]
    if sample and not (headcount or has_signals):  # without SAMPLE inputs the scorer would write the real output/
        say("score", "FAIL", "SAMPLE mode found no sample inputs; refusing to write output/")
        return False
    ok, _, out = run(args, timeout=5400)
    keep = [l for l in out.splitlines() if l.startswith(("headcount import", "signals import", "top-"))]
    say("score", "PASS" if ok else "FAIL", " | ".join(keep) if ok else out.strip().splitlines()[-1:])
    return ok


def accounts_summary(sample):
    p = HERE / "output" / ("sample-enriched" if sample else "") / "accounts.json"
    try:
        a = json.loads(p.read_text(encoding="utf-8"))["accounts"]
    except (OSError, ValueError, KeyError):
        return
    top = ", ".join(x["company"] for x in a[:3])
    flags = sum(1 for x in a if x.get("headcount_flag"))
    sig = sum(1 for x in a if x.get("signals"))
    SUMMARY["ranked"] = dict(accounts=len(a), writers=sum(x["est_writers"] for x in a), deal_gbp=sum(x["deal_gbp"] for x in a),
                             top3=[x["company"] for x in a[:3]], check_flags=flags, with_signals=sig)
    say("ranked", "PASS", "%d accounts, %d writers, GBP %s; top 3: %s; CHECK flags %d; with signals %d"
        % (len(a), sum(x["est_writers"] for x in a), format(sum(x["deal_gbp"] for x in a), ","), top, flags, sig))


def stage_activation(sample, push, profile):
    flag = ["--sample"] if sample else []
    steps = [("hubspot", ["-m", "connectors.hubspot"] + flag), ("nooks", ["-m", "connectors.nooks"] + flag),
             ("slack", ["-m", "connectors.slack"] + flag)]
    if not sample:
        steps.insert(0, ("hubspot sync", ["crm/hubspot_sync.py", "--profile", profile] + (["--apply"] if push else [])))
        if not push:
            steps[-1] = ("slack", ["-m", "connectors.slack", "--dry-run"])  # real digest, never posted
        else:
            steps[-1] = ("slack", ["-m", "connectors.slack", "--post"])
    for name, args in steps:
        if not sample and name == "hubspot" and not base.env("HUBSPOT_TOKEN"):
            say("out: " + name, "SKIP", "HUBSPOT_TOKEN not set: no outcomes read, no sequence plan")
            continue
        if not sample and name == "nooks" and not (base.OUT / "clay.json").exists():
            say("out: " + name, "SKIP", "no Clay contacts yet (connectors/out/clay.json)")
            continue
        if not sample and name == "hubspot sync" and push and not base.env("HUBSPOT_TOKEN"):
            say("out: " + name, "SKIP", "HUBSPOT_TOKEN not set")
            continue
        ok, line, _ = run(args, timeout=900)
        say("out: " + name, "PASS" if ok else "FAIL", line[:160])


def stage_feedback(sample, profile):
    flag = ["--sample"] if sample else []
    if not sample and not (base.OUT / "outcomes.json").exists():
        say("feedback", "SKIP", "no connectors/out/outcomes.json yet (HubSpot read-back)")
    else:
        ok, line, out = run(["feedback.py", "--profile", profile] + flag)
        say("feedback", "PASS" if ok else "FAIL", line[:160])
        SUMMARY["feedback"] = [l for l in out.splitlines() if l.strip() and l.strip() != "PASS"]


def stage_holdout(sample, profile):
    flag = ["--sample"] if sample else []
    ok, line, _ = run(["feedback.py", "--profile", profile, "--draw-holdout"] + flag)
    say("holdout", "PASS" if ok else "FAIL", line[:160])


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--real", action="store_true", help="real exports and keys instead of SAMPLE fixtures")
    ap.add_argument("--push", action="store_true", help="with --real: push to HubSpot and post to Slack")
    ap.add_argument("--offline", action="store_true", help="score from cache/ without fetching (always on in SAMPLE mode)")
    ap.add_argument("--as-of", default=None, help="score as of this UTC time (SAMPLE mode default %s)" % SNAPSHOT)
    ap.add_argument("--profile", default="autogenai")
    ap.add_argument("--tests", action="store_true", help="run all unit tests first")
    a = ap.parse_args(argv)
    sample = not a.real
    if a.push and sample:
        ap.error("--push needs --real")
    print("Award Radar Agent run - %s mode%s" % ("SAMPLE" if sample else "REAL", " + push" if a.push else ""))
    if a.tests and not stage_tests():
        return 1
    stage_inputs(sample)
    hc = stage_headcount(sample)
    if stage_score(sample, hc, a.offline or sample, a.as_of or (SNAPSHOT if sample else None), a.profile):
        accounts_summary(sample)
        stage_holdout(sample, a.profile)  # before activation: holdout accounts get no signal-led treatment
        stage_activation(sample, a.push, a.profile)
        stage_feedback(sample, a.profile)
    fails = [s for s, st, _ in RESULTS if st == "FAIL"]
    skips = sum(1 for _, st, _ in RESULTS if st == "SKIP")
    print("RESULT: %s (%d stages, %d fail, %d skip)" % ("FAIL" if fails else "PASS", len(RESULTS), len(fails), skips))
    import datetime as dt
    SUMMARY.update(mode="SAMPLE" if sample else "REAL", run=dt.datetime.now().strftime("%Y-%m-%d %H:%M"), result="FAIL" if fails else "PASS",
                   stages=[dict(stage=s, status=st, detail=d) for s, st, d in RESULTS])
    sp = (base.OUT / "sample" if sample else base.OUT) / "run-summary.json"
    sp.parent.mkdir(parents=True, exist_ok=True)
    sp.write_text(json.dumps(SUMMARY, indent=2, ensure_ascii=False), encoding="utf-8")
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())
