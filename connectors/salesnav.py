"""LinkedIn Sales Navigator connector, CSV only. Standard library only.

LinkedIn has no open API for Sales Navigator data, and scraping it breaks its terms, so there is no
live mode and no key. Export a lead or account list to CSV (company, title or bid_team_headcount,
optional ch_number, name, email, as_of) and run: python -m connectors.salesnav --csv <file>.
Output has the same shape as clay: {company, ch_number, bid_team_headcount, contacts, source, as_of}
with source "salesnav".
"""
import sys

from . import base
from .base import ConnectorError
from .clay import aggregate

NAME = "salesnav"
KEY = None


def fetch(sample=False, client=None, path=None):
    if path:
        return aggregate(base.read_csv(path), NAME)
    if sample:
        return aggregate(base.load_sample(NAME), NAME)
    raise ConnectorError("Sales Navigator has no API: use --csv <export> or --sample")


def main(argv=None):
    return base.cli(NAME, fetch, sys.argv[1:] if argv is None else argv, key=KEY, csv_ok=True)


if __name__ == "__main__":
    sys.exit(main())
