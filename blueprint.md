# Award Radar Agent: production blueprint (paid stack)

Status 14 December 2026: a plan for the paid tools. None of them was bought or tested. The free parts run for real, including the sync to a free HubSpot account. Prices are public list prices with URLs, or marked **[guess]**. Full price research with sources and dates: `research/paid-stack.md`. The app shows the same plan in its **Blueprint** tab.

## 1. Why a paid stack

Today the agent estimates a supplier's bid team from public award notices: weighted wins / win rate (0.40) / bids per writer (12) = writers = seats. Two of those numbers are guesses, framework call-offs inflate resellers, and private-sector bids are invisible. The deal amount, and a third of the priority score, rest on that estimate.

A paid stack replaces the guesses with observed data:

| Question | Today (free, built) | With paid stack |
|---|---|---|
| How many people write bids? | estimate from wins | **counted**: people with bid, tender or proposal titles (Clay, Sales Navigator) |
| How many bids a year? | wins / win rate | tender and framework history (Tussell or Stotles) |
| Are they buying now? | contract end, fresh award, live tender | + website visits (Lead Forensics), topic surge (Bombora / G2), bid-role job ads (Reed) |
| Who do we call? | role names in the brief | Head of Bids, Bid Director, bid managers with verified email and phone (Clay waterfall) |
| Did it work? | no feedback | HubSpot outcomes refit the weights, a holdout group proves uplift |

The estimate is not thrown away. It covers every supplier for free, so it stays as the **prior** and the **sanity check**.

## 2. Architecture

```
SOURCES                 ENRICHMENT                 ENGINE                          ACTIVATION
Find a Tender  ─┐       Clay (people, waterfall) ─┐  fetch_and_score.py             HubSpot (companies, deals,
Contracts Finder├──►    Sales Navigator          ├─► Fit x Timing x Size  ──────►    tasks, sequences)
Companies House │       Lead Forensics           │   enrichment.py (headcount)      Nooks (call lists)
Tussell/Stotles │       Bombora / G2 intent      │   briefs + verify               Slack digest
Reed job ads   ─┘                                ┘          ▲                              │
                                                            └──── feedback: outcomes ◄─────┘
```

Weekly run (Monday 05:00 UK):
1. Pull new notices (built, free). Pull Tussell or Stotles exports for the top 200 suppliers.
2. Score as today. The top 100 go to Clay for a people search (credits are spent on the top 100 only).
3. Clay returns a CSV; `enrichment.py` overrides the estimate where a headcount exists and flags gaps.
4. Intent and hiring add Timing points (new keys in `scoring.md`, weights start low).
5. Re-rank, write briefs and drafts, verify, push to HubSpot, Slack digest at 07:00.
6. Nooks builds call blocks from HubSpot tasks. Outcomes flow back to HubSpot.
7. Monthly: read closed deals, refit (section 6).

## 3. Each tool: role and exact field mapping

| Tool | Role | Reads | Writes to (field) | Route |
|---|---|---|---|---|
| Find a Tender, Contracts Finder | backbone (built) | awards, procedures, bids received, open tenders | `competitive_wins`, `est_bids`, `median_bids_received`, Timing points | public OCDS API, OGL |
| Companies House | join key and size cap (free, planned) | company number, employees band, accounts | `ch_number`; cap `writers <= employees x 0.05` **[guess]** | free API key |
| Tussell (or Stotles) | bid volume | tenders entered, frameworks held, contract expiries | `est_bids_tussell` replaces wins / win rate when present; `framework_expiry` (collected by the connector; into Timing: planned) | CSV export; API by quote |
| Clay | **real team size** + contacts | people at the company domain with titles matching `enrichment.py: BID_TITLE` | `bid_team_headcount`, `bid_team_source`, `bid_team_as_of`; contacts: Head of Bids, Bid Director, 2 bid managers, verified email and phone | CSV export (any plan); HubSpot sync and HTTP API on Growth |
| Sales Navigator | cross-check + BDR research | headcount by title search, Account IQ | `bid_team_headcount` when Clay has no row (entered by hand into the same CSV) | no bulk export; CRM sync on Advanced Plus |
| Lead Forensics | website intent | visiting companies, pages, dates | `site_visits_30d`, `pricing_page_visit` -> Timing | native HubSpot integration |
| Bombora / G2 | topic intent (optional) | surge on "bid management software", "proposal software", "tender writing" | `intent_surge` (0/1) -> Timing | CSV or HubSpot integration |
| Reed | hiring signal | live ads for bid writer, bid manager, bid coordinator | `hiring_bid_roles_90d` -> Timing; also a floor: `writers >= current team + open roles` | jobseeker API, terms to check |
| HubSpot | system of record | | companies: `tender_priority`, `tender_tier`, `tender_why_now`, `bid_team_headcount`, `bid_team_flag`; deal: `amount = seats x price`, `seats_estimated`; task due = contract end - 6 months | built (`crm/hubspot_sync.py`), Service Key |
| Nooks | dialer | HubSpot tasks for tier A/B | call outcome, connect, meeting booked -> HubSpot | native HubSpot sync |
| Slack | digest | | top 5, new tier A, movers, CHECK flags | incoming webhook (built) |

### The headcount rule (built, `enrichment.py`)
- CSV at account level (`company, ch_number, bid_team_headcount, source, as_of`) or people level (`company, ch_number, title, ...`: bid roles are counted, account managers, estimators and quantity surveyors are not).
- Match by Companies House number, then normalised name.
- Enriched count wins: `writers = min(cap, headcount)`, seats, deal, size, band and priority are recomputed; the estimate is kept as `writers_est_model`.
- Gap flag: ratio >= 2x either way **and** 3+ people apart, or 0 estimated with 3+ found -> `headcount_flag` "CHECK" in the why line and the Slack digest. A human decides (wrong company, group-level team, private-sector bid team).
- Run: `python fetch_and_score.py --offline --days 365 --as-of 2026-12-14T01:02 --headcount <csv>`. A file whose source says SAMPLE writes to `output/sample-enriched/` and never overwrites real outputs.
- Tests: `python -m unittest test_enrichment` (7 tests: title filter, both CSV shapes, CH and name match, override and re-rank, cap and minimum seats, gap flag, bad file).

## 4. Contacts and compliance

Personas: Head of Bids / Bid Director (buyer), bid managers (users, champions), Commercial or Operations Director (signs at small firms), IT security (large deals).

- **UK GDPR, legitimate interests.** B2B prospecting can rely on it after a written three-part test (purpose, necessity, balancing). Privacy notice at first contact, opt-out honoured at once. https://ico.org.uk/for-organisations/uk-gdpr-guidance-and-resources/lawful-basis/legitimate-interests/
- **PECR email.** Corporate subscribers (companies, LLPs, government) may get B2B email without consent, with an opt-out in every message. Sole traders and some partnerships need consent or soft opt-in, so the bid-consultancy profile (small firms) must check legal form. https://ico.org.uk/for-organisations/direct-marketing-and-privacy-and-electronic-communications/guide-to-pecr/electronic-and-telephone-marketing/electronic-mail-marketing/
- **Calls.** Screen numbers against TPS and CTPS and an own do-not-call list before Nooks dials. https://ico.org.uk/for-organisations/direct-marketing-and-privacy-and-electronic-communications/guide-to-pecr/electronic-and-telephone-marketing/telephone-marketing/
- **Licences.** LinkedIn data is not scraped or bulk-exported; Sales Navigator counts are typed in or come through Clay's own permitted sources. Tussell and Stotles data are for internal use under their licence. Public notices are OGL.
- **Retention.** People data lives in HubSpot only. Clay CSVs are deleted after import (`crm/out/` is git-ignored). Contacts with no activity for 12 months are removed **[guess, set with DPO]**.

## 5. Costs (one team of 3 BDRs, a year)

FX $1 = £0.79 **[guess]**. Only Clay, Stotles, Sales Navigator and HubSpot publish prices; the rest are third-party figures, order of magnitude only.

| Tool | Plan | £ a year | Basis | Source |
|---|---|---|---|---|
| Clay | Growth, $446/mo billed yearly | ~4,200 | official | https://www.clay.com/pricing |
| Sales Navigator | Advanced x 3, $159.99/user/mo | ~4,550 | official | https://business.linkedin.com/sales-solutions/compare-plans |
| Tussell | 1 licence | ~11,400 | **[guess]** G-Cloud listing | https://www.tussell.com/faqs |
| or Stotles | Sales Studio Growth, from £475/mo | ~5,700 | official | https://stotles.com/pricing |
| Lead Forensics | entry tier | ~12,000 | **[guess]** $6-25k range | https://pipeline.zoominfo.com/sales/lead-forensics-pricing |
| Nooks | 3 users, ~$4-5k each | ~10,700 | **[guess]**; a 5-seat minimum would make it ~17,800 | https://www.nooks.ai/pricing |
| HubSpot Sales Hub Pro | 3 seats, £77/seat/mo | ~2,800 (+1,310 onboarding, year 1) | official | https://www.hubspot.com/pricing/sales?currencyCode=GBP |
| Bombora or G2 intent | optional | 8,000-47,000 | **[guess]** | https://docket.io/resources/research/bombora-pricing |
| Reed API, Slack webhooks, Companies House | | 0 | free; Reed terms for prospecting unconfirmed | https://www.reed.co.uk/developers/jobseeker |
| **Base stack** (Tussell, no intent) | | **~46,000** | | |

Alternatives for contact data: Apollo ($49-119/user/mo **[guess]**), ZoomInfo (~$15k+ **[guess]**), Cognism (~$16.5k+ for 1 user **[guess]**, strong on UK mobiles). Clay can call these as waterfall providers, so pick one only if Clay's built-in credits run short.

Cheapest useful version: Clay + Stotles + HubSpot Pro, about £13k a year. That alone fixes team size and bid volume.

## 6. Feedback loop and proof

- **Read back** monthly from HubSpot: closed won/lost, `seats_sold`, amount, close date, loss reason, meetings per account.
- **Refit** when there are enough outcomes (start at 30 closed deals **[guess]**):
  - seat price = median `amount / seats_sold`;
  - bids per writer = median of `est_bids / bid_team_headcount` over enriched accounts;
  - weights: logistic regression of won vs lost on Fit parts, Timing parts and Size; changes go into `scoring.md` as a reviewed commit, never automatically.
- **Estimate error** by band: `headcount / writers_est_model`. If the median ratio drifts from 1, the free estimate is corrected for accounts Clay never covers.
- **Holdout.** Each run, 20% of tier A/B accounts, drawn at random within each band, get normal (not signal-led) treatment for 90 days. Compare meeting rate, pipeline and win rate. Without a holdout, a good quarter proves nothing.

## 7. Operations

- **Schedule.** Weekly scoring and enrichment (cron on a small VM or GitHub Actions), Lead Forensics daily through HubSpot, monthly refit, quarterly price and licence review.
- **Security.** Keys in a secrets store (Actions secrets, Azure Key Vault or 1Password), never in code; one Service Key per system with least scopes; rotation every 90 days; `crm/.env` git-ignored for local runs.
- **Ownership.** GTM engineer / RevOps: pipeline, imports, HubSpot schema, keys. BDR lead: tiers, call blocks, bad-account feedback. Sales leadership: seat price, targets, holdout. Legal / DPO: legitimate interest assessment, retention, licences.
- **KPIs.** Meetings per BDR a week (vs holdout), pipeline £ from tier A/B, win rate and cycle time vs cold accounts, estimate error per band, share of top 50 with a real headcount.

## 8. Rollout 30 / 60 / 90

| Days | Goal | Done when |
|---|---|---|
| 1-30 | Foundations | Clay, Sales Navigator, Tussell or Stotles contracted; HubSpot Pro properties and pipeline; weekly headcount import on real Clay CSV; holdout drawn |
| 31-60 | Activation | Nooks call blocks from tasks; Lead Forensics and intent in Timing; sequences per persona from verified drafts; Slack digest with CHECK flags |
| 61-90 | Proof | meetings and pipeline vs holdout; first refit of seat price and bids per writer; tools that moved no KPI dropped; scale or stop decision |

## 9. ROI example (all inputs are guesses)

3 BDRs work 150 accounts a quarter. Meeting rate 3% from a cold list vs 8% signal-led; 50% of meetings become opportunities; 25% win rate; deal £22,000 a year (median of the current top 50, estimated). Extra deals = 150 x 4 x (8% - 3%) x 50% x 25% = 3.75 a year = **£82,500 new ARR** against a £46,000 stack: £1.8 of ARR per £1 in year one, more as ARR renews. The app's ROI block lets anyone change each input. The holdout, not this sum, is the proof.

## 10. Risks

| Risk | Effect | Mitigation |
|---|---|---|
| Title search misses people (e.g. "Pre-sales Writer", "Work Winning Lead") | headcount too low | title list in `enrichment.py`, reviewed against 20 known teams; gap flag |
| Wrong company match (group vs UK entity) | headcount too high | CH number first; CHECK flag; human review of tier A |
| Thin outcomes, early refit overfits | bad weights | 30-deal floor, reviewed commits, holdout |
| Licence breach (LinkedIn, Tussell) | account loss, legal | no scraping or bulk export; DPO sign-off |
| Prices change, many are quotes | budget wrong | quarterly review; start with the £13k minimum stack |
| Intent noise | false urgency | low starting weights; intent adds Timing, never Fit |
