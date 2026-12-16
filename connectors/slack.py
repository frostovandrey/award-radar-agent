"""Slack digest: crm/slack_digest.build blocks + "CHECK flags" + "New signals". Standard library only.

  python -m connectors.slack [--sample]    prints one JSON summary line; posts only when SLACK_WEBHOOK_URL is set and not --sample

Key SLACK_WEBHOOK_URL (secret: never printed; errors are scrubbed). The account order is by priority, as in the CRM digest.
CHECK flags = accounts whose headcount_flag is set (the imported headcount disagrees with the estimate).
New signals = accounts whose signals.timing_points > 0 (website visits, pricing page, intent surge).
"""
import argparse
import json
import sys
import urllib.error
import urllib.request

from . import base
from .base import ConnectorError
from . import hubspot as hsc

from crm import common as crm_common, slack_digest

NAME = "slack"
KEY = "SLACK_WEBHOOK_URL"
MAX_LINES = 10  # a Slack text block is capped at 3000 characters


def _section(title, lines):
    body = "\n".join("- " + l for l in lines[:MAX_LINES])
    if len(lines) > MAX_LINES:
        body += "\n- ... and %d more" % (len(lines) - MAX_LINES)
    return {"type": "section", "text": {"type": "mrkdwn", "text": "*%s*\n%s" % (title, body or "None.")}}


def build(accounts, prev=None):
    """(payload, ranks, summary). Accounts are re-sorted by priority like crm.common.load_accounts."""
    accs = sorted(accounts, key=lambda a: -float(a["priority"]))
    payload, ranks = slack_digest.build(accs, prev or {})
    flags = ["%s: %s" % (a["company"], a["headcount_flag"]) for a in accs if a.get("headcount_flag")]
    sigs = []
    for a in accs:
        s = a.get("signals") or {}
        if float(s.get("timing_points") or 0) > 0:
            bits = []
            if s.get("site_visits_30d"):
                bits.append("%d site visits" % int(s["site_visits_30d"]))
            if s.get("pricing_page_visit"):
                bits.append("pricing page")
            if s.get("intent_surge"):
                bits.append("intent surge")
            sigs.append("%s (+%.1f timing pts%s)" % (a["company"], float(s["timing_points"]), ", " + ", ".join(bits) if bits else ""))
    payload["blocks"] += [{"type": "divider"}, _section("CHECK flags (headcount)", flags), _section("New signals", sigs)]
    return payload, ranks, {"blocks": len(payload["blocks"]), "check_flags": len(flags), "new_signals": len(sigs)}


def _urllib_post(url, payload):
    req = urllib.request.Request(url, json.dumps(payload).encode(), {"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            return r.status
    except urllib.error.HTTPError as e:
        return e.code


def post(payload, url, transport=None):
    """transport(url, payload) -> HTTP status. Raises ConnectorError without the URL."""
    try:
        status = (transport or _urllib_post)(url, payload)
    except (urllib.error.URLError, OSError) as e:
        raise ConnectorError("slack: could not reach the webhook (%s)" % type(e).__name__) from None
    if status != 200:
        raise ConnectorError("slack: webhook answered HTTP %s" % status)


def main(argv=None, transport=None):
    ap = argparse.ArgumentParser(prog="python -m connectors.slack")
    ap.add_argument("--sample", action="store_true", help="use output/sample-enriched; never posts")
    ap.add_argument("--dry-run", action="store_true", help="build from the real accounts but never post (the default)")
    ap.add_argument("--post", action="store_true", help="really post to SLACK_WEBHOOK_URL")
    a = ap.parse_args(sys.argv[1:] if argv is None else argv)
    url = base.env(KEY)
    live = bool(url) and a.post and not a.sample and not a.dry_run
    try:
        prev = {}
        if live and slack_digest.STATE.exists():
            prev = json.loads(slack_digest.STATE.read_text(encoding="utf-8"))
        payload, ranks, summary = build(hsc.load_accounts(a.sample), prev)
        summary["mode"] = "LIVE" if live else "SAMPLE" if a.sample else "NO KEY (not posted)" if not url else "DRY RUN (not posted)"
        if live:
            post(payload, url, transport)
            crm_common.write_json(slack_digest.STATE, ranks)
            summary["posted"] = True
    except ConnectorError as e:
        print("slack: FAIL %s" % str(e).replace(url or "\0", "***"))
        return 1
    print(json.dumps(dict(slack=summary), sort_keys=True))
    return 0


if __name__ == "__main__":
    sys.exit(main())
