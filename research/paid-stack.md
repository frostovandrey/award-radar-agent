# Paid stack research (read 2026-12-13)

Confidence: [H] official page, [M] secondary, [L] guess. "Quote only" = no public price. Prices ex VAT unless stated.

## 1. Data, enrichment, intent

| Tool | Price | Source URL | Conf |
|---|---|---|---|
| Clay | Free $0 (100 data credits); Flex $50/mo; Launch $167/mo (15K actions, 2.5K data credits); Growth $446/mo (40K actions, 6K credits); Enterprise custom. FAQ on same page says Launch $185, Growth $495 (inconsistent). Annual ~10% off | https://www.clay.com/pricing | [H] |
| Apollo | Page shows no prices. Third-party: Basic $49, Professional $79, Organization $119 per user/mo billed annually (monthly billing higher) [guess] | https://www.apollo.io/pricing ; https://pipeline.zoominfo.com/sales/apollo-pricing | [L] |
| ZoomInfo | Quote only. [guess] ~$15,000/yr Professional (3 seats, 5K credits); Vendr median ~$31,875/yr | https://www.cognism.com/blog/zoominfo-pricing | [L] |
| Cognism | Quote only, annual contract. [guess] platform ~$15K + ~$1.5K/user (Standard); ~$25K + ~$2.5K/user (Pro, with phone-verified mobiles, Bombora intent). No GBP figure found | https://www.factors.ai/blog/cognism-pricing | [L] |
| Bombora Company Surge | Quote only. [guess] ~$25K-$30K/yr entry; Vendr median $24,750 (34 deals) | https://docket.io/resources/research/bombora-pricing | [L] |
| G2 Buyer Intent | Quote only, add-on to a G2 plan (Professional listed $599/mo or $6,000/yr yr 2). [guess] $10K-$60K/yr, median $55K | https://www.costbench.com/software/sales-intelligence/g2-buyer-intent/ ; https://sell.g2.com/plans | [L] |
| Lead Forensics | Quote only, annual, traffic-based. [guess] Essential ~$6K-$25K/yr; Automate ~$25K-$95K/yr | https://pipeline.zoominfo.com/sales/lead-forensics-pricing | [L] |
| LinkedIn Sales Navigator | Core US$119.99/mo or $1,079.88/yr; Advanced US$159.99/mo or $1,799.88/yr; Advanced Plus quote only. GBP shown on page (not captured) | https://business.linkedin.com/sales-solutions/compare-plans | [H] |

Data and routes:
- Clay: people search (Free 2,000 results/30 days; Flex 50,000), 150+ providers in waterfall. HubSpot "Sync and enrich CRM" and HTTP API only on Growth+. HubSpot listing: https://ecosystem.hubspot.com/marketplace/listing/clay ; guide https://www.clay.com/guides/how-to-enrich-hubspot-records [M]. Agent plugin (API/CLI/MCP) on all plans.
- Apollo: contacts + company data, 10,000 leads per one-click export; API on Custom plan only; lists HubSpot integration (plan tie unclear). https://www.apollo.io/pricing
- ZoomInfo / Cognism: contact + firmographic + intent; CRM sync and API are part of the quote. Cognism is strong on UK/EMEA mobiles (vendor claim, [M]).
- Bombora / G2: topic surge and buyer-intent at account level, no contact data; delivered via integrations/CSV, set per contract.
- Lead Forensics: website-visitor company ID; needs own site traffic, little use for cold prospecting.
- Sales Navigator: 50+ filters, Account IQ AI insights (Advanced), InMail 50/mo. HubSpot CRM Sync needs Advanced Plus plus HubSpot Sales Hub Pro+ and admin on both: https://knowledge.hubspot.com/integrations/connect-hubspot-and-linkedin-crm-sync [H]. Headcount-by-function filter and export caps NOT confirmed; no native bulk CSV export (LinkedIn bars scraping).

## 2. Tenders and procurement

| Tool | Price | Source URL | Conf |
|---|---|---|---|
| Stotles Sales Studio | Free £0 (tenders, pre-tenders); Basic £99/mo annual or £150/mo monthly (UK+IE tenders, awards, expiring contracts, MCP); Growth from £475/mo annual (buyer intent, decision-maker contacts, frameworks, spend, self-serve CRM integration); Expert custom | https://stotles.com/pricing | [H] |
| Stotles Bid Studio / End-to-end | Bid Growth from £495/mo; End-to-end Growth from £873/mo (annual, + VAT) | https://stotles.com/pricing | [H] |
| BiP Solutions Tracker | Page lists tiers (Iconiq, Logic, Dynamic, AnalyticIQ), no prices: quote only. Older tiers seen via search: £1,750 / £2,950 / £4,995 / £6,995 per yr [guess, stale] | https://www.trackerintelligence.com/pricing | [L] |
| Tussell | Quote only, annual. G-Cloud listing ~£11,400 per licence/yr [guess, undated] | https://www.tussell.com/faqs ; https://www.applytosupply.digitalmarketplace.service.gov.uk/g-cloud/services/430518247842905 | [L] |

Data and routes:
- Stotles: awards, expiring contracts, buyer/supplier profiles, decision-maker contacts (Growth). HubSpot not named; CRM integration "self-serve" on Growth. No public API; MCP access from Basic.
- Tracker: open API only on analytIQ tier; MCP on Dynamic and up.
- Tussell: contract and spend data across central, local, NHS; delivered by annual subscription; export/API by quote.

## 3. CRM, dialer, alerts, jobs

| Tool | Price | Source URL | Conf |
|---|---|---|---|
| HubSpot Sales Hub Professional | £77/mo per seat (shown; £85 also shown, billing basis unclear); required one-time onboarding £1,310 | https://www.hubspot.com/pricing/sales?currencyCode=GBP | [H] |
| HubSpot Marketing Hub Professional | USD only captured: $800/mo annual or $890/mo monthly, 2,000 contacts, 3 core seats, extra core seats from $45/mo, onboarding $3,000. GBP not read | https://www.hubspot.com/pricing/marketing | [H] USD |
| Nooks | Quote only. [guess] $4,000-$5,000 per user/yr, ~5 seat minimum (sources repeat each other) | https://www.nooks.ai/pricing ; https://justcall.io/hub/cost/nooks-pricing/ | [L] |
| Reed API (Jobseeker) | Key by sign-up, no price or limits stated on page | https://www.reed.co.uk/developers/jobseeker | [H] |
| Slack incoming webhooks | Free; no plan restriction found, ~1 msg/sec | https://docs.slack.dev/apis/web-api/rate-limits | [M] |

Notes:
- HubSpot Sales Hub Pro: 5,000 sequences per account, 500 sequence emails/user/day (USD page). Custom property cap NOT public per tier; read per account (Data Management > Data Model > Limits) or via GET https://api.hubapi.com/crm/limits/2026-03/custom-properties ; docs https://knowledge.hubspot.com/data-management/track-crm-data-limits . Often quoted as 1,000 per object on Pro [L, unverified].
- Nooks: AI dialer, bi-directional HubSpot sync (HubSpot confirmed in FAQ), signal-based dialing. https://www.nooks.ai/pricing
- Reed: search endpoint (max 100 results per call) + job details endpoint. Useful as a hiring signal (company posting roles). Terms on commercial or prospecting use NOT found; ask Reed or read the terms shown at key sign-up before use. Recruiter API default 2,000 requests/hr (https://www.reed.co.uk/developers/recruiter) [M].

## 4. Compliance (UK)

| Topic | One line | ICO URL | Conf |
|---|---|---|---|
| UK GDPR legitimate interests | Three-part test (purpose, necessity, balancing) with a B2B contacts section; page updated 23 Mar 2026. Record an LIA, give a privacy notice, honour opt-out | https://ico.org.uk/for-organisations/uk-gdpr-guidance-and-resources/lawful-basis/legitimate-interests/ | [H] |
| PECR email | Corporate bodies (companies, LLPs, Scottish partnerships, government): may email without consent; keep suppression list. Individuals, sole traders, some partnerships: consent or soft opt-in only | https://ico.org.uk/for-organisations/direct-marketing-and-privacy-and-electronic-communications/guide-to-pecr/electronic-and-telephone-marketing/electronic-mail-marketing/ | [H] |
| PECR calls, TPS/CTPS | Screen B2B numbers against TPS and CTPS plus own do-not-call list; call only if not registered, no objection, or consent | https://ico.org.uk/for-organisations/direct-marketing-and-privacy-and-electronic-communications/guide-to-pecr/electronic-and-telephone-marketing/telephone-marketing/ | [M] fetched copy undated, guidance under review (Data (Use and Access) Act) |

## Caveats

- Third-party ZoomInfo/Cognism/Bombora/G2 figures are USD, mostly from competitors or resellers. Treat as order of magnitude. Only Clay, Stotles, Sales Navigator and HubSpot prices are official.
- Clay's own page contradicts itself (Launch $167 vs $185, Growth $446 vs $495) and Clay HubSpot sync needs Growth ($446+/mo).
- Sales Navigator HubSpot sync needs Advanced Plus (quote only) plus Sales Hub Pro. Do not budget for the sync until quoted.
- HubSpot GBP price is from a single fetch (£77/£85 ambiguous); Marketing Hub GBP and the custom property cap are unconfirmed.
- Tracker public tiers have changed; the old £1,750-£6,995 range is stale. Ask BiP for a current quote.
- Reed API terms for prospecting use were not found. Do not scrape or bulk-store Reed data until read.
