"""Slack Block Kit digest: top 5 accounts + new movers (vs out/last-digest.json).

  python crm/slack_digest.py --dry-run   print JSON
  python crm/slack_digest.py             post if SLACK_WEBHOOK_URL is set (env or crm/.env), else print JSON
"""
import argparse
import json
import sys
import urllib.request

try:
    from . import common
except ImportError:
    import common

STATE = common.OUT / "last-digest.json"


def build(accs, prev):
    ranks = {a["company"]: i for i, a in enumerate(accs, 1)}
    blocks = [{"type": "header", "text": {"type": "plain_text", "text": "Tender signals: top 5"}}]
    for i, a in enumerate(accs[:5], 1):
        blocks.append({"type": "section", "text": {"type": "mrkdwn", "text":
            "*%d. %s* (%s, %s)\n%s\nEst. GBP %s ARR, %s writers" % (
                i, a["company"], a["segment"], a["owner"], a["main_signal"], format(a["deal_gbp"], ","), a["est_writers"])}})
    movers = []
    for c, r in ranks.items():
        if prev and r <= 10 and (c not in prev or prev[c] - r >= 5):
            movers.append("%s (%s -> %d)" % (c, prev.get(c, "new"), r))
    blocks.append({"type": "divider"})
    blocks.append({"type": "section", "text": {"type": "mrkdwn", "text":
        "*New movers into the top 10*\n" + ("\n".join("- " + m for m in movers) if movers else "None since last digest.")}})
    return {"blocks": blocks}, ranks


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--profile", default="autogenai", help="seller profile id (default autogenai)")
    ap.add_argument("--dry-run", action="store_true")
    a = ap.parse_args(argv)
    accs = common.load_accounts()
    prev = json.loads(STATE.read_text()) if STATE.exists() else {}
    payload, ranks = build(accs, prev)
    url = common.env("SLACK_WEBHOOK_URL")
    if a.dry_run or not url:
        print(json.dumps(payload, indent=2))
        if not a.dry_run:
            print("SLACK_WEBHOOK_URL not set: nothing posted.", file=sys.stderr)
        return 0
    req = urllib.request.Request(url, json.dumps(payload).encode(), {"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=30) as r:
        ok = r.status == 200
    if ok:
        common.write_json(STATE, ranks)
    print("Posted." if ok else "Slack rejected the post.")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
