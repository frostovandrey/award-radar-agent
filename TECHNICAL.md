# Technical notes

For anyone who wants to run or change the agent. The short story is in the [README](README.md). "BDR" below means business development representative, the salesperson who makes the first call.

## Commands

Standard library only, Python 3.12 or later. No installs, no keys for the public data.

| Command | What it does |
|---|---|
| `python refresh.py` | Fetches new notices, rescores, rebuilds the dashboard, checks the briefs. Exit code 0 = fresh, 2 = briefs need rewriting, 1 = a stage failed |
| `python refresh.py --check` | After the briefs are rewritten: no download, checks them, rebuilds the dashboard, publishes nothing |
| `python refresh.py --offline --as-of 2027-01-22` | Rehearsal of another day on the saved notices. Use a copy of the folder: it rewrites `output/` |
| `python refresh.py --publish` | After the briefs are rewritten: no download, checks them, rebuilds the dashboard, then applies the HubSpot sync and pushes to GitHub. Publishes nothing if the check fails |
| `python refresh.py --push` | Refresh and publish in one go. Rarely useful, because new data usually makes the briefs stale |
| `python run_all.py --tests` | Every test, then the whole pipeline on SAMPLE data. No network, no keys |
| `python run_all.py --real` | Uses real exports in `connectors/in/` and keys in `connectors/.env`; a tool with neither is skipped |
| `python brief_facts.py` | Picks the few contracts and figures a brief needs into `output/brief-facts.json` (about 7 KB instead of 900 KB). Claude runs it before writing |
| `python verify_briefs.py` | Ties each amount, date, buyer and link in the briefs and drafts to one contract, and the counts, band and similar companies to the record. Also checks the shape: all sections, compliance pending, opt-out line, no email addresses |
| `python verify_briefs.py --tamper-demo` | Changes one amount and one date, and shows the check failing. It exits with code 1 on purpose |
| `python crm/hubspot_sync.py` | Dry run of the HubSpot sync. Add `--apply` to write. Setup: [`crm/README.md`](crm/README.md) |
| `python feedback.py --sample` | Proposes new weights from closed deals. A diff to read, never applied on its own |

After the first online run, the notices are saved in `cache/` and you can score without a network:

```
python fetch_and_score.py --offline --days 365 --as-of 2026-12-22T12:00
```

`--as-of` fixes the scoring time, so the same saved notices always give the same ranking. `cache/` is not in this repository, so a fresh clone needs one online run first. Other useful options: `--days 30` (shorter window), `--min-value 250000` (smallest contract that counts as a re-tender signal, default 100,000).

## When the numbers move

New notices change the 12-month totals, so a refresh nearly always leaves the briefs out of date, even when the top 3 stay the same. `refresh.py` then prints `BRIEFS STALE` and stops short of publishing. Claude rewrites the briefs with [`skills/tender-signal-brief`](skills/tender-signal-brief/SKILL.md), a person reads them, and `python refresh.py --publish` checks and publishes them. The whole month in one phrase to Claude, "run the monthly update": [`skills/monthly-update`](skills/monthly-update/SKILL.md). The public page in `docs/` only changes when the briefs pass.

If a government site is down, the run stops before it touches `output/`. The same happens when a site sends pages in a circle or stops too early and smaller questions do not help, or when a second run starts while one is going. If one site has been silent for over 7 days, the run fails and nothing can be published. `--publish` measures those 7 days from today, and refuses when the two sellers were scored on different runs.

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
| `brief_facts.py` | Makes the small facts file Claude writes from |
| `verify_briefs.py` | The number and format check |
| `signals.py`, `enrichment.py` | Add paid signals and real team sizes when there are exports |
| `feedback.py` | Control group, and the weight proposal from closed deals |
| `connectors/` | One module per tool: Clay, Sales Navigator, Lead Forensics, Bombora/G2, Tussell, Stotles, Reed, HubSpot, Nooks, Slack |
| `crm/` | HubSpot sync, CSV exports, Slack digest |
| `profiles/<seller>/` | Everything about one seller: weights (`scoring.md`), customers, exclusions (`icp.md`), segments |
| `skills/tender-signal-brief/` | The instructions Claude follows for briefs and drafts |
| `skills/monthly-update/` | The monthly routine, from download to report |
| `test_*.py` | Tests. `test_stress.py` is the bad days: site down, going in circles or stopping early, damaged file, missing days, hostile text in a notice |
| `proof-points.json` | AutogenAI's own published results that drafts may quote, with sources |
| `output/` | Ranked accounts, briefs, drafts, BDR lists. `output/bid-consultancy/` is the second seller, `output/sample-enriched/` is the made-up sample run |
| `app/`, `docs/` | The dashboard. `app/build.py` fills `template.html` with the data; `docs/` is the copy GitHub Pages serves |
| `research/` | Source notes behind the assumptions and tool prices |

## Known limits

- The ICP rules are keywords plus OCDS fields. They can miss a public body or keep one they should drop. Buyer types are also set by keyword, so a few buyers are misfiled.
- The customer list stands in for a CRM. It came from a logo wall. 7 of the 23 customers have no awards in the window, and customers' private-sector and overseas work is invisible. Some prospects may already be customers or in a live sequence.
- Only public-sector awards are visible.
- A few awards still count twice: published on both sites, or twice on Contracts Finder (Softcat about 14 of 610, WSP about 5 of 151). Two spellings of one buyer count as two buyers.
- Only the work types listed under `FAMILIES` in `fetch_and_score.py` are read. Research and consultancy (code 73), finance and some others are left out, about 40 WSP notices for example.
- Estimated writers are rounded up to a whole person.
- Only awards published in the last 12 months are read, so older contracts that end soon are missed.
- One company is one account: words a buyer added after "Ltd" are dropped, and one wrong Companies House number no longer moves a firm's awards. The name shown is the spelling most notices use. Still wrong: an award where the buyer typed another company's number next to a rare name (1 of Softcat's 610). Still apart: an award with both a wrong number and a longer name, and group companies with their own names.
- `output/accounts.json` lists every notice for the top 3 only. For the other accounts it keeps the newest 8 and the one behind the main signal.
- Fit cannot see bid-team size or headcount, since tender data does not have them. Lookalike is a CPV, buyer type, value and frequency match, nothing more.
- Both sites can end an answer after a full page of 100 without saying that there is more. So the script asks for one week at a time, and every answer that ends on a full page or goes round in circles is asked again in halves, down to one second. An answer cut short in any other way would not be noticed. A single notice can also slip away where two pages meet: 3 of about 48,000 when two full downloads were compared on 22 December 2026.
- Contracts Finder has no notices for 24 and 25 November 2026, also when asked for each day alone. A refresh names such days in a warning.
- The re-tender signal only counts contracts of GBP 100,000 or more. That cut-off is my assumption (`--min-value`).
- The date of an award is the day its notice was published. The award itself is often older (on Contracts Finder half of them by more than 3 weeks), so briefs say "published on".
- Weights are assumptions. They need review with a sales team.
- Briefs and drafts are written by Claude following the skill, then checked by the script. The check proves that amounts, dates, buyers and links belong together. It does not check the description of what was bought, a mention of the wrong supplier, the order of numbers in a quoted case study, a person's name inside a sentence, an end date described in unusual words, or whether the message is any good, so a person still has to read them.

## Seller profiles and flags
- `--profile <id>` (default autogenai): `fetch_and_score.py`, `verify_briefs.py` and the `crm/` scripts read and write `output/` for autogenai and `output/<id>/` (CRM: `crm/out/<id>/`) for others. Setup: `profiles/README.md`.
- `nonsme_mult` (scoring.md, default 1): priority multiplier for suppliers judged non-SME; unknown SME status gets `band_mult_mid`. SME = at least 60% of the supplier's flagged notices say sme (OCDS details.scale), and it is not a strategic supplier, not more "large" than "sme" notices in the last 12 months, and has 150 or fewer awards in 12 months.
- `growth_half` (scoring.md, default 5): surplus of weighted wins in the last 6 months over the 6 before at which the growth part of fit is half full. Paid only when recent > prior and recent >= 2; weight `fit_w_growth` (default 0).

## Monthly and quarterly

- Monthly: `python feedback.py` reads closed deals and writes a proposed `scoring.md` diff to `output/feedback/`. A person reviews and commits it; nothing changes the weights on its own.
- Holdout: `feedback.py --draw-holdout` draws 20% of tier A/B accounts per band and keeps that draw for 90 days (later runs reuse it until it expires). Those accounts get normal, not signal-led, treatment so the lift can be measured.
- Quarterly: check prices and licences in `research/paid-stack.md`, rotate keys (90 days).
