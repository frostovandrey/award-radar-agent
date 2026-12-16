"""Intent connector: Bombora or G2 buyer-intent CSV export, no key, no live mode. Standard library only.

CSV columns: company, topic, score [, ch_number, source, as_of]; one row per company and topic.
Row out: {company, ch_number, intent_surge 0/1, topics, source, as_of}.
intent_surge = 1 when any topic is one of SURGE_TOPICS with score >= SURGE_SCORE (60).
"""
import datetime as dt
import sys

from . import base
from .base import ConnectorError, to_int

NAME = "intent"
KEY = None
SURGE_TOPICS = ("bid management software", "proposal software", "tender writing")
SURGE_SCORE = 60


def aggregate(rows, today=None):
    today = today or dt.date.today().isoformat()
    acc = {}
    for r in rows:
        company = r.get("company", "")
        if not company:
            continue
        e = acc.setdefault(r.get("ch_number") or company.lower(),
                           {"company": company, "ch_number": r.get("ch_number", ""), "surge": 0, "topics": [],
                            "source": r.get("source") or NAME, "as_of": ""})
        if r.get("source", "").upper().startswith("SAMPLE"):
            e["source"] = "SAMPLE"
        topic = r.get("topic", "").lower()
        if topic and topic not in e["topics"]:
            e["topics"].append(topic)
        if topic in SURGE_TOPICS and to_int(r.get("score")) >= SURGE_SCORE:
            e["surge"] = 1
        e["as_of"] = max(e["as_of"], r.get("as_of", ""))
    return [{"company": e["company"], "ch_number": e["ch_number"], "intent_surge": e["surge"], "topics": e["topics"],
             "source": e["source"], "as_of": e["as_of"] or today} for e in acc.values()]


def fetch(sample=False, client=None, path=None):
    if path:
        return aggregate(base.read_csv(path))
    if sample:
        return aggregate(base.load_sample(NAME))
    raise ConnectorError("intent data is a CSV export: use --csv <file> or --sample")


def main(argv=None):
    return base.cli(NAME, fetch, sys.argv[1:] if argv is None else argv, key=KEY, csv_ok=True)


if __name__ == "__main__":
    sys.exit(main())
