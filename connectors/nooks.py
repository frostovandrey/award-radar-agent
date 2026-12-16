"""Nooks call blocks: tier A/B accounts x their Clay contacts -> a call list per BDR. Standard library only.

No API key: Nooks syncs natively from HubSpot, so this file is only the prioritised list plus, optionally,
a static HubSpot list "Tender signal - call block" that Nooks can pick up.

  python -m connectors.nooks [--sample]                      writes connectors/out[/sample]/nooks-call-list.csv
  python -m connectors.nooks --hubspot-list                  dry run: shows what the list would hold
  python -m connectors.nooks --hubspot-list --apply          creates the list (POST /crm/v3/lists/) and adds the companies

Company ids come from crm/out/ids.json (written by crm/hubspot_sync.py --apply); companies without an id are listed as skipped.
Columns: owner, company, contact, title, phone, email, why, priority. Sorted by owner, then priority (high first).
"""
import argparse
import csv
import sys

from . import base
from .base import ConnectorError
from . import hubspot as hsc

NAME = "nooks"
KEY = None
LIST_NAME = "Tender signal - call block"
COLUMNS = ["owner", "company", "contact", "title", "phone", "email", "why", "priority"]


def _owner_key(owner):
    """'BDR 10' sorts after 'BDR 2'."""
    head, _, tail = str(owner).rpartition(" ")
    return (head, int(tail) if tail.isdigit() else 0, str(owner))


def build_call_list(accounts, contacts):
    rows = []
    for a in accounts:
        if int(a.get("rank") or 10 ** 6) > hsc.TIER_B_MAX or a.get("holdout"):
            continue
        for c in hsc.contacts_for(a, contacts):
            rows.append({"owner": a.get("owner", ""), "company": a["company"], "contact": c.get("name", ""),
                         "title": c.get("title", ""), "phone": c.get("phone", ""), "email": c.get("email", ""),
                         "why": a.get("why", ""), "priority": a.get("priority", 0)})
    rows.sort(key=lambda r: (_owner_key(r["owner"]), -float(r["priority"] or 0), r["company"], r["contact"]))
    return rows


def write_call_list(rows, sample):
    p = (base.OUT / "sample" if sample else base.OUT) / "nooks-call-list.csv"
    p.parent.mkdir(parents=True, exist_ok=True)
    with open(p, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, COLUMNS)
        w.writeheader()
        w.writerows(rows)
    return p


def hubspot_list(client, companies, ids, apply=False):
    """Static company list. Dry run (default) only reports; apply creates it and adds the known company ids."""
    member_ids = [str(ids[c]) for c in companies if c in ids]
    skipped = [c for c in companies if c not in ids]
    out = {"name": LIST_NAME, "members": len(member_ids), "skipped_no_hubspot_id": skipped, "created": False, "list_id": None}
    if not apply:
        return out
    r = client.request("POST", "/crm/v3/lists/", {"name": LIST_NAME, "objectTypeId": "0-2", "processingType": "MANUAL"})[1]
    lid = str((r.get("list") or r).get("listId", ""))
    out.update(created=True, list_id=lid)
    for i in range(0, len(member_ids), 100):
        client.request("PUT", "/crm/v3/lists/%s/memberships/add" % lid, member_ids[i:i + 100])
    return out


def main(argv=None, client=None):
    ap = argparse.ArgumentParser(prog="python -m connectors.nooks")
    ap.add_argument("--sample", action="store_true", help="use output/sample-enriched and out/sample (no network)")
    ap.add_argument("--hubspot-list", action="store_true", help='plan the HubSpot list "%s" (dry run)' % LIST_NAME)
    ap.add_argument("--apply", action="store_true", help="with --hubspot-list: really create it")
    a = ap.parse_args(sys.argv[1:] if argv is None else argv)
    sample = a.sample
    try:
        rows = build_call_list(hsc.load_accounts(sample), hsc.load_contacts(sample))
    except ConnectorError as e:
        print("nooks: FAIL %s" % e)
        return 1
    p = write_call_list(rows, sample)
    note = ""
    if a.hubspot_list:
        from crm import hubspot_sync as hs
        companies = sorted({r["company"] for r in rows})
        client = client or hsc.make_client()
        if a.apply and (sample or client is None):
            print("nooks: FAIL --apply needs HUBSPOT_TOKEN and no --sample")
            return 1
        try:
            res = hubspot_list(client, companies, hs.load_ids().get("companies", {}), apply=a.apply)
        except (ConnectorError, hs.HubSpotError) as e:
            print("nooks: FAIL %s" % e)
            return 1
        note = "; hubspot list %s: %d companies, %d without id" % (
            "CREATED" if res["created"] else "dry run", res["members"], len(res["skipped_no_hubspot_id"]))
    print("nooks: %s %d call rows -> %s%s" % ("SAMPLE" if sample else "LIVE", len(rows), p.relative_to(base.DEMO).as_posix(), note))
    return 0


if __name__ == "__main__":
    sys.exit(main())
