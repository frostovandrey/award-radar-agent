# Technical notes

For anyone who wants to run or change the agent. The short story is in the [README](README.md). "BDR" below means business development representative, the salesperson who makes the first call.

## Commands

Standard library only, Python 3.12 or later. No installs, no keys for the public data.

| Command | What it does |
|---|---|
| `python refresh.py` | Fetches new notices, rescores, rebuilds the dashboard, checks the briefs. Exit code 0 = fresh, 2 = briefs need rewriting, 1 = a stage failed |
| `python refresh.py --publish` | After the briefs are rewritten: no download, checks them, rebuilds the dashboard, then applies the HubSpot sync and pushes to GitHub. Publishes nothing if the check fails |
| `python refresh.py --push` | Refresh and publish in one go. Rarely useful, because new data usually makes the briefs stale |
| `python run_all.py --tests` | Every test, then the whole pipeline on SAMPLE data. No network, no keys |
| `python run_all.py --real` | Uses real exports in `connectors/in/` and keys in `connectors/.env`; a tool with neither is skipped |
| `python verify_briefs.py` | Ties each amount, date, buyer and link in the briefs and drafts to one contract, and the award and buyer counts to the record |
| `python verify_briefs.py --tamper-demo` | Changes one amount and one date, and shows the check failing. It exits with code 1 on purpose |
| `python crm/hubspot_sync.py` | Dry run of the HubSpot sync. Add `--apply` to write. Setup: [`crm/README.md`](crm/README.md) |
| `python feedback.py --sample` | Proposes new weights from closed deals. A diff to read, never applied on its own |

After the first online run, the notices are saved in `cache/` and you can score without a network:

```
python fetch_and_score.py --offline --days 365 --as-of 2026-12-14T01:02
```

`--as-of` fixes the scoring time, so the same saved notices always give the same ranking. `cache/` is not in this repository, so a fresh clone needs one online run first. Other useful options: `--days 30` (shorter window), `--min-value 250000` (smallest contract that counts as a re-tender signal, default 100,000).

## When the numbers move

New notices change the 12-month totals, so a refresh nearly always leaves the briefs out of date, even when the top 3 stay the same. `refresh.py` then prints `BRIEFS STALE` and stops short of publishing. Claude rewrites the briefs with [`skills/tender-signal-brief`](skills/tender-signal-brief/SKILL.md), a person reads them, and `python refresh.py --publish` checks and publishes them. The public page in `docs/` only changes when the briefs pass.

If a government site is down, the run stops before it touches `output/`.

The GitHub workflow **refresh** (started by hand) does the fetch and scoring in the cloud and attaches the result as a download. It never commits. The **tests** workflow runs on every push.

To run it weekly on your own machine, schedule `python refresh.py` with Task Scheduler or cron for Monday 05:00.

## Keys and exports

Put keys in `connectors/.env` (git-ignored; template `connectors/.env.example`) or in the scheduler's secret store. A tool with no key and no export file is skipped, never faked. Exports that have no API (Sales Navigator, Bombora/G2, or a Clay/Tussell CSV) go into `connectors/in/<tool>.csv`.

## File map

| File | What it is |
|---|---|
| `refresh.py` | One-step refresh |
| `run_all.py` | The full pipeline with all connectors |
| `fetch_and_score.py` | Filter, merge, score, rank, split into BDR lists |
| `data_layer.py` | Downloads notices and keeps the local cache |
| `icp_profile.py` | Learns what a typical customer looks like from known customers' contracts |
| `verify_briefs.py` | The number check |
| `signals.py`, `enrichment.py` | Add paid signals and real team sizes when there are exports |
| `feedback.py` | Control group, and the weight proposal from closed deals |
| `connectors/` | One module per tool: Clay, Sales Navigator, Lead Forensics, Bombora/G2, Tussell, Stotles, Reed, HubSpot, Nooks, Slack |
| `crm/` | HubSpot sync, CSV exports, Slack digest |
| `profiles/<seller>/` | Everything about one seller: weights (`scoring.md`), customers, exclusions (`icp.md`), segments |
| `skills/tender-signal-brief/` | The instructions Claude follows |
| `proof-points.json` | AutogenAI's own published results that drafts may quote, with sources |
| `output/` | Ranked accounts, briefs, drafts, BDR lists. `output/bid-consultancy/` is the second seller, `output/sample-enriched/` is the made-up sample run |
| `app/`, `docs/` | The dashboard. `app/build.py` fills `template.html` with the data; `docs/` is the copy GitHub Pages serves |
| `research/` | Source notes behind the assumptions and tool prices |

## Known limits

- The ICP rules are keywords plus OCDS fields. They can miss a public body or keep one they should drop. Buyer types are also set by keyword, so a few buyers are misfiled.
- The customer list stands in for a CRM. It came from a logo wall. 7 of the 23 customers have no awards in the window, and customers' private-sector and overseas work is invisible. Some prospects may already be customers or in a live sequence.
- Only public-sector awards are visible.
- A few awards are published on both sites and still count twice (1 of WSP's awards).
- Only awards published in the last 12 months are read, so older contracts that end soon are missed.
- Some firms are split, because they hold two Companies House numbers or a buyer added words to the name. Example: 42 awards sit under "SOFTCAT LTD - FCA", so Softcat's 547 awards should be 589 and its estimate 19 writers, not 18. The ranking has not been corrected for this.
- `output/accounts.json` lists every notice for the top 3 only. For the other accounts it keeps the newest 8 and the one behind the main signal.
- Fit cannot see bid-team size or headcount, since tender data does not have them. Lookalike is a CPV, buyer type, value and frequency match, nothing more.
- Contracts Finder search stops at about 1,700 results per query, so the script asks for 7-day slices and joins them.
- The re-tender signal only counts contracts of GBP 100,000 or more. That cut-off is my assumption (`--min-value`).
- Award date is the publish date of the notice, not the signing date.
- Weights are assumptions. They need review with a sales team.
- Briefs and drafts are written by Claude following the skill, then checked by the script. The check proves that amounts, dates, buyers and links belong together. It does not check the description of what was bought, a mention of the wrong supplier, or the order of numbers in a quoted case study, or whether the message is any good, so a person still has to read them.

## Seller profiles and flags
- `--profile <id>` (default autogenai): `fetch_and_score.py`, `verify_briefs.py` and the `crm/` scripts read and write `output/` for autogenai and `output/<id>/` (CRM: `crm/out/<id>/`) for others. Setup: `profiles/README.md`.
- `nonsme_mult` (scoring.md, default 1): priority multiplier for suppliers judged non-SME; unknown SME status gets `band_mult_mid`. SME = at least 60% of the supplier's flagged notices say sme (OCDS details.scale), and it is not a strategic supplier, not more "large" than "sme" notices in the last 12 months, and has 150 or fewer awards in 12 months.
- `growth_half` (scoring.md, default 5): surplus of weighted wins in the last 6 months over the 6 before at which the growth part of fit is half full. Paid only when recent > prior and recent >= 2; weight `fit_w_growth` (default 0).

## Monthly and quarterly

- Monthly: `python feedback.py` reads closed deals and writes a proposed `scoring.md` diff to `output/feedback/`. A person reviews and commits it; nothing changes the weights on its own.
- Holdout: `feedback.py --draw-holdout` draws 20% of tier A/B accounts per band and keeps that draw for 90 days (later runs reuse it until it expires). Those accounts get normal, not signal-led, treatment so the lift can be measured.
- Quarterly: check prices and licences in `research/paid-stack.md`, rotate keys (90 days).
