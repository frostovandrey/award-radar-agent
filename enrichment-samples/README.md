# enrichment-samples/ - SAMPLE files only

Every number and title here is MADE UP to show the file shape. None of it comes from Clay, Sales Navigator or any paid tool.
People rows carry job titles only, no names.

- `SAMPLE-headcount-accounts.csv`: account level, one row per company with `bid_team_headcount`.
- `SAMPLE-clay-people.csv`: people level, one row per person a Clay or Sales Navigator search found; `enrichment.py` counts bid roles per company.

Run: `python fetch_and_score.py --offline --days 365 --as-of 2026-12-06T02:00 --headcount enrichment-samples/SAMPLE-headcount-accounts.csv`.
Because the source says SAMPLE, results go to `output/sample-enriched/` and never overwrite the real outputs.
Match order: Companies House number, then normalised company name. Real exports contain personal data: keep them in `crm/out/` (git-ignored), never in this folder.
