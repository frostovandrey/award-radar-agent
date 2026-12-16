"""Salesforce Accounts + Opportunities CSVs and a Clay/Apollo accounts CSV into crm/out/."""
import csv
import datetime as dt
import sys

try:
    from . import common
    from .hubspot_sync import task_due
except ImportError:
    import common
    from hubspot_sync import task_due


def write(name, header, rows):
    p = common.OUT / name
    p.parent.mkdir(parents=True, exist_ok=True)
    with open(p, "w", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f)
        w.writerow(header)
        w.writerows(rows)
    return p


def main():
    accs = common.load_accounts()
    today = dt.date.today()
    rows = []
    for pos, a in enumerate(accs, 1):
        rows.append((pos, a, common.tier_for(pos)))
    write("salesforce-accounts.csv",
          ["External_Id__c", "Name", "Industry", "Tender_Rank__c", "Tender_Tier__c", "Tender_Priority__c",
           "Est_Bid_Writers__c", "Est_Deal_GBP__c", "Tender_Why_Now__c", "Company_House_Number__c", "Owner_Label"],
          [[slug_id(a), a["company"], a["segment"], pos, t, a["priority"], a["est_writers"], a["deal_gbp"],
            a["why"], a["ch_number"], a["owner"]] for pos, a, t in rows])
    write("salesforce-opportunities.csv",
          ["Account_External_Id__c", "Name", "StageName", "Amount", "CloseDate", "CurrencyIsoCode", "Description"],
          [[slug_id(a), "Tender signal - " + a["company"], "Prospecting", a["deal_gbp"],
            (task_due(a, today) + dt.timedelta(days=90)).isoformat(), "GBP", a["main_signal"]] for pos, a, t in rows])
    write("clay-accounts.csv",
          ["Company Name", "Company Number", "Segment", "Owner", "Tier", "Rank", "Est Bid Writers",
           "Est Deal GBP", "Why Now", "Top Open Tender URL"],
          [[a["company"], a["ch_number"], a["segment"], a["owner"], t, pos, a["est_writers"], a["deal_gbp"],
            a["why"], (a.get("open_tenders") or [{}])[0].get("url", "")] for pos, a, t in rows])
    print("Wrote 3 CSVs (%d rows each) to crm/out/" % len(rows))
    return 0


def slug_id(a):
    return "TS-" + a["ch_number"] if a.get("ch_number") else "TS-" + common.slug(a["company"])


if __name__ == "__main__":
    sys.exit(main())
