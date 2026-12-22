"""Shared helpers for the crm/ scripts (stdlib only)."""
import json
import os
import re
from pathlib import Path

HERE = Path(__file__).resolve().parent
DEMO = HERE.parent
def _profile_arg(argv):  # --profile <id> / --profile=<id>, default autogenai (output/ and crm/out/)
    for i, t in enumerate(argv):
        if t == "--profile" and i + 1 < len(argv): return argv[i + 1]
        if t.startswith("--profile="): return t.split("=", 1)[1]
    return "autogenai"
PROFILE = _profile_arg(__import__("sys").argv)
ACCOUNTS = DEMO / "output" / "accounts.json" if PROFILE == "autogenai" else DEMO / "output" / PROFILE / "accounts.json"
OUT = HERE / "out" if PROFILE == "autogenai" else HERE / "out" / PROFILE

# Tier thresholds on the 'priority' RANK (1 = best). A = top 10, B = 11-30, C = rest.
TIER_MAX_RANK = {"A": 10, "B": 30}


def load_accounts(path=ACCOUNTS):
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    accs = sorted(data["accounts"], key=lambda a: -float(a["priority"]))
    return mark_holdout(accs, Path(path).parent / "feedback" / "holdout.json")


def mark_holdout(accounts, holdout_file, today=None):
    """Set a['holdout'] = True for accounts in an unexpired holdout draw (feedback.py --draw-holdout).
    Holdout accounts get normal treatment: no signal task, deal, sequence or call-block entry."""
    import datetime as dt
    keys = set()
    try:
        h = json.loads(Path(holdout_file).read_text(encoding="utf-8"))
        if h.get("until", "") > (today or dt.date.today()).isoformat():
            for c in h.get("companies", []):
                keys.add(("name", c["company"].strip().lower()))
                if c.get("ch_number"):
                    keys.add(("ch", str(c["ch_number"])))
    except (OSError, ValueError):
        pass
    for a in accounts:
        nums = {str(x) for x in (a.get("ch_numbers") or [])} | ({str(a["ch_number"])} if a.get("ch_number") else set())
        a["holdout"] = bool(keys) and (("name", a["company"].strip().lower()) in keys or any(("ch", n) in keys for n in nums))
    return accounts


def tier_for(position):
    """position = 1-based place when sorted by priority."""
    if position <= TIER_MAX_RANK["A"]:
        return "A"
    if position <= TIER_MAX_RANK["B"]:
        return "B"
    return "C"


def env(name, env_file=HERE / ".env"):
    """Read a setting from the environment, else from crm/.env. Never print it."""
    v = os.environ.get(name)
    if v:
        return v.strip()
    try:
        for line in Path(env_file).read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            k, _, val = line.partition("=")
            if k.strip() == name:
                return val.strip().strip('"').strip("'") or None
    except OSError:
        pass
    return None


def write_json(path, obj):
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    Path(path).write_text(json.dumps(obj, indent=2, ensure_ascii=False), encoding="utf-8")


def norm(name):
    """Company name without its spelling: capitals, punctuation and legal form do not count (same rule as fetch_and_score.norm_name)."""
    n = re.sub(r"[^a-z0-9 ]+", " ", name.lower().replace("&", " and "))
    return re.sub(r"\s+|\b(ltd|limited|plc|llp)\b", "", n)


def slug(s):
    return re.sub(r"[^a-z0-9]+", "-", s.lower()).strip("-")
