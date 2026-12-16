# Bid team size signals: free, public ways to estimate a UK supplier's bid writers

Researched 13.12.2026. Every number has its URL. [GUESS] = my assumption, not sourced. Confidence: H/M/L.
Note: web search summaries were used, not full primary reads, unless marked "read". Verify before relying on any number in outreach.

## 0. Key legal finding (read first)
Adzuna's terms say any use beyond personal job search/academic research, "including commercial analysis, data resale, sales prospecting and lead generation", needs Adzuna's written agreement. Free key = 14-day trial to validate coverage only; trial data may not be used "in aggregated form (such as vacancy counts)" for ongoing work without consent.
URL: https://developer.adzuna.com/docs/terms_of_service (read in full). Conclusion: Adzuna is NOT usable for a prospect-ranking tool without a licence. Confidence H.

## 1. Job ads (bid writer / manager / coordinator / proposal manager)

### 1a. Reed Jobseeker API
- Gives: live ads. Search `https://www.reed.co.uk/api/1.0/search?keywords=bid+writer&employerId=...`, detail `https://www.reed.co.uk/api/1.0/jobs/{id}`. Params: employerId, employerProfileId, keywords, locationName, postedByDirectEmployer, resultsToTake (max 100), resultsToSkip (paging). Auth: HTTP Basic, key as username, empty password. URL: https://www.reed.co.uk/developers/jobseeker (read).
- Cost: free key, self-serve sign-up. Rate limit: NOT stated on official page; one third-party site says 1,000/day (https://publicapi.dev/reed-api, L). Terms of use for the API: not found. Ask Reed or read terms shown at sign-up before commercial use. 
- Limit: returns LIVE ads only (no 12-month history). Counting over 12 months means running the query weekly and storing job ids (dedupe by jobId, count distinct ids per employer). Agencies post for clients: use postedByDirectEmployer=true. Hidden-salary ads omitted from results per the docs.
- Confidence: access H, rate limit L, legal fit for prospecting M-L (unverified).

### 1b. Adzuna API
- Free key (app_id + app_key), limits shown in your account; third-party figures conflict (25/min, 250/day, 1,000/month, all unverified): https://developer.adzuna.com/docs/terms_of_service ; https://jobspipe.dev/answers/how-to-use-adzuna-api . Blocked for this use, see section 0.

### 1c. Others
- Jooble: free key by form at https://jooble.org/api/about; commercial terms not found (L).
- Careerjet: free tier non-commercial, paid plan reported $150/month for 100k queries (https://apispine.com/careerjet, L).
- Find a job (gov.uk), Indeed, LinkedIn: no open API found; LinkedIn scraping is against its terms, do not use.
- Employer careers pages: public, manual; legal only for light, polite reading.

### 1d. How to count
- Distinct job ids per employer, titles matching bid|tender|proposal (writer, manager, coordinator, co-ordinator, executive, director), over a rolling 12 months. Ads repeat (re-posts): dedupe on employer + normalised title + location within 60 days [GUESS].
- Signal reading: 1 ad = hiring or replacing 1 person, so it shows growth/turnover, NOT total headcount. Use it as a floor and a "has a bid team" flag: employer with 0 ads in 12 months gives no information.

## 2. Bid volume and team size benchmarks
- Loopio/APMP-linked 2026 benchmark (survey of 1,533 professionals): average response team 8 people; ~166 RFPs a year per team (up from 153); enterprise 260, mid-market 164, SMB 79 RFPs/year; SMB teams average 4 people; 2021 report: enterprise 12, mid-market 8, SMB 4. Sources: https://link.loopio.com/hubfs/Content%20Pieces/FY26%20Trends%20Report/trends-report-2026-digital-Master.pdf ; https://www.nfold.com/wp-content/uploads/2026/03/Report_Loopio_-trends-report-2026.pdf ; https://loopio.com/blog/enterprise-rfp-benchmarks-stats/ (figures via search summary, not read in full; M). Caveat: mostly North American, mainly private-sector RFPs, "team" includes SMEs/contributors not only full-time writers. Not UK public-sector tenders.
- UK win rate: 47% UK in the Loopio benchmark (summaries, M): https://enable.consulting/resources/uk-bid-win-rate-benchmarks and https://vercor.ai/resources/proposal-ops/rfp-statistics-2026 (secondary).
- Win rate by size, UK public sector (Enable Consulting, own analysis of Contracts Finder/Find a Tender, method not disclosed, read): under 50 staff 25-35%, 50-250 staff 30-40%, 250+ 35-50%, professional services 45-55%. https://enable.consulting/resources/uk-bid-win-rate-benchmarks (M-L). This page does NOT give bids per year or team size.
- Bids per win: "6.2 bids per win" per Bidwell, original source untraced (L): https://bidwell.app/blog/winning-government-contracts
- UK profession size: Bid Solutions 2022 survey: 7,000 people in UK bid and proposal profession: https://bidsolutions.com/wp-content/uploads/2024/07/2022-Bid-Solutions-Salary-Survey-Final-040722.pdf (M). APMP UK ~3,000 affiliated members, c.60% titled Bid Manager/Director/Writer: https://www.apmpuk.co.uk/our-reach (M).
- NOT FOUND: any published figure for bids per bid writer per year in the UK, or team size by revenue. Gap. APMP/Bid Solutions/Strategic Proposals reports may hold it but are member-gated; worth asking whether AutogenAI has access. (The "British Bids" PDF in search results is about Business Improvement Districts: irrelevant.)

## 3. Companies House (free)
- REST API, free key. Default 600 requests per 5 minutes per key (429 over limit); higher on request, small increases only. https://developer.company-information.service.gov.uk/developer-guidelines ; https://developer-specs.company-information.service.gov.uk/guides/rateLimiting (H).
- Company profile fields (read): company_name, company_number, company_status, date_of_creation, sic_codes (array), accounts.last_accounts (type e.g. full/small/micro/dormant, period_end_on), accounts.next_accounts, confirmation_statement, registered_office_address, links to officers / PSC / filing_history / charges. NO employee count field, NO turnover. https://developer-specs.company-information.service.gov.uk/companies-house-public-data-api/resources/companyprofile (H).
- Employees and financials come from iXBRL accounts: Free Accounts Data Product (daily zips, monthly files kept 12 months): https://download.companieshouse.gov.uk/en_accountsdata.html . Tag "average number of employees" present in about 87% of filings per a third-party parser (L): https://apify.com/j0401/uk-company-accounts.md . Small/micro companies may file abridged accounts without turnover; Companies House licence is open data (check OGL at the page) [GUESS: OGL applies].
- Use: accounts type is itself a size proxy (micro/small/medium/full). Employees from iXBRL for companies over small thresholds.

## 4. Other public signals
- Find a Tender API (free, OCDS): https://www.find-tender.service.gov.uk/apidocumentation/1.0/GET-ocdsReleasePackages (read). Params limit<=100, cursor, updatedFrom/To, stages=planning|tender|award. No stated rate limit; honour 429/503 Retry-After. Auth not stated. Awards name winning suppliers: count wins per supplier over 12 months (H for access).
- Contracts Finder OCDS search (free): https://www.contractsfinder.service.gov.uk/Published/Notices/OCDS/Search . Covers lower value awards (threshold reports conflict: £12k per gov.uk vs £10k/£25k per OCP registry; L).
- Number of bids per tender: OCDS has tender.numberOfTenderers; UK Procurement Act regime now collects bids per tender. Average 4.7 bids with UK2/UK3 notices vs 3.8 without; single-bid lots fell from about 21% to about 16% by Feb 2026: https://open-contracting.org/2026/03/03/the-uk-procurement-act-one-year-on-what-does-the-data-tell-us/ (read; M). Bids are anonymous per supplier (only winners named) so it gives market competition, not a supplier's bid count. The OCP registry shows "count of tenderers: 0" for Find a Tender (may be unpopulated): https://data.open-contracting.org/en/publication/41 (L). Test on real releases.
- Key derived proxy: supplier wins in last 12 months (from awards) / win rate (section 2) = estimated bids. Wins are the only supplier-level bid volume that is public.
- Frameworks: framework supplier lists are in awards (supplier appears on a framework); call-off competitions raise bid volume [GUESS: weak signal].

## 5. Pricing for deal size
- AutogenAI: no public pricing; custom quote, demo first (https://www.responsive.io/glossary/compare/autogenai-pricing, vendor-competitor source; https://www.g2.com/products/autogenai/pricing). Third-party estimate (Inventive.ai, a competitor, unconfirmed): about $30,000+/year, 5-seat minimum, about $5,000-6,000 per seat/year, 10 seats about $50-60k, 25 seats about $125-150k; onboarding and custom language engine quoted separately: https://www.inventive.ai/blog-posts/autogen-ai-pricing (read; L). Replace with the real list price from AutogenAI.
- Loopio: vendor page entry $20,000/year with 10 seats; Vendr median contract about $24,318/year; about $1,440 per user/year effective (AutoRFP); Plus-tier standard users $1,500-2,500/year: https://www.vendr.com/buyer-guides/loopio ; https://autorfp.ai/blog/loopio-pricing (M-L).
- Responsive: custom; competitor page cites $299 per user/month tiered, Lite $80/user/month: https://www.responsive.io/glossary/compare/loopio-vs-responsive (L).
- BidScript: tiers priced per user/month, quote; BidSearch add-on £75/user/month: https://www.g2.com/products/bidscript/pricing (L). BidPal AI Standard $400/user/month: https://www.capterra.com/p/10037250/BidPal-AI/ (L). Altura, Thalamus, Tendium, Qvidian: no usable public price found.
- Reading: generative bid-writing tools sit around $5-6k per seat/year (AutogenAI estimate) vs about $1.5-3.6k/seat for response-library tools.

## 6. Recommended formulas (all coefficients sourced or flagged)

### Estimated bid writers
Step A, estimated bids per year B:
  B = wins_12m / win_rate
  wins_12m = count of award notices naming the supplier (Find a Tender + Contracts Finder, 12 months). win_rate = 0.30 (<50 staff), 0.35 (50-250), 0.42 (250+) from Enable (M-L); default 0.47 if size unknown (Loopio UK, M).
  Caveat: wins in awards include framework wins and multi-lot; dedupe by ocid.
Step B, bids handled per writer W: no UK source. Use Loopio numbers as a proxy: team of 8 handles 166 RFPs, so about 20 RFPs per team member per year; SMB 79/4 = about 20. [Derived from the Loopio numbers; but public tenders are heavier than RFPs (Loopio about 30-36 hours per bid, https://enable.consulting/resources/uk-bid-win-rate-benchmarks region unverified), so use W = 12 [GUESS] as the default and show a range 8-20.]
  estimated_writers_flow = B / W
Step C, floors and sanity from job ads (Reed): 
  ads_signal = max(1 if any bid-role ad in 12m, distinct bid-role ads in 12m) as a floor on team that exists or is growing. 
Step D, size cap from Companies House: cap by accounts type and employees: micro/small at most 3; use employees x 1-2% for bid roles in services firms [GUESS].
Final:
  estimated_bid_writers = round( min( max(B / W, ads_signal), cap ) ), minimum 1 only if wins_12m >= 1 or an ad exists, else 0.
Report as a range: low = B/20, high = B/8, central B/12.

### Deal size
  deal_value_per_year = seats x price_per_seat, with seats = max(5, estimated_bid_writers) (5-seat minimum per Inventive.ai, unconfirmed) and price_per_seat = £4,000-4,800/year [GUESS: $5,000-6,000 converted at about 0.8; replace with the AE's real price].
  Example: 10 writers x about £4,400 = about £44k/year; add one-off onboarding [unknown].
  Rank score = deal_value_per_year x P(winning bid-heavy buyer) where P is not estimable from these sources.

## 7. Open points
1. Ask the AE for the real list price per seat, seat minimum and the typical bid-team size of current customers: one data point beats every guess here.
2. Check Reed's API terms on sign-up; if they forbid prospecting, use only awards data plus Companies House (both open government data).
3. Find a Tender numberOfTenderers: test on 20 live notices.
