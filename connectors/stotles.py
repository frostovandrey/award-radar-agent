"""Stotles connector: tender activity per supplier. Standard library only. Same output as tussell.

Row: {company, ch_number, est_bids_tussell (tenders entered, last 12 months), frameworks_held,
framework_expiry (earliest ISO date), source "stotles", as_of}. The field keeps the name est_bids_tussell
because signals.py reads that name for either tool.
Main route: --csv <Stotles export>. The column names below are best guesses at the export headers
(Stotles changes them by view): check them against a real export and extend ALIASES. Live (key STOTLES_API_KEY +
STOTLES_API_URL) does GET <url> with a bearer key and expects {"suppliers":[...]} or a list with the same
columns; endpoint and shape are assumptions to confirm against the Stotles API docs. No key, no --csv -> sample.
"""
import sys

from . import base
from .tussell import ALIASES as _T, fetch_with

NAME = "stotles"
KEY = "STOTLES_API_KEY"
URL_VAR = "STOTLES_API_URL"

ALIASES = {k: tuple(v) for k, v in _T.items()}
ALIASES["company"] += ("supplier legal name", "winner", "supplier organisation")
ALIASES["ch_number"] += ("supplier company number", "company registration number", "companies house reg number")
ALIASES["est_bids_tussell"] += ("tenders submitted (12m)", "bids last 12 months", "bids in last 12 months",
                                "tender submissions", "tender submissions (12m)", "tenders applied (12m)")
ALIASES["frameworks_held"] += ("active frameworks", "framework memberships", "frameworks (active)", "framework agreements")
ALIASES["framework_expiry"] += ("earliest framework expiry date", "framework expires", "next expiry",
                                "nearest framework end", "framework expiry date")


def fetch(sample=False, client=None, path=None):
    return fetch_with(NAME, ALIASES, KEY, URL_VAR, sample, client, path)


def main(argv=None):
    return base.cli(NAME, fetch, sys.argv[1:] if argv is None else argv, key=KEY, csv_ok=True)


if __name__ == "__main__":
    sys.exit(main())
