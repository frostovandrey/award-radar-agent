# Scoring weights and thresholds: bid-consultancy (example, every number a guess copied from autogenai unless marked)

Edit a number, rerun `python fetch_and_score.py --offline`. Format: `- key: value | meaning`. Code reads only the value before the pipe.

## Fit (0-100, smooth curves, weights sum to 100)
- fit_w_awards: 25 | weight of award count over the full cached history (proxy for a standing bid team)
- fit_awards_half: 8 | award count at which that part reaches half its weight (saturating curve n/(n+half))
- fit_w_value: 20 | weight of total contract value won
- fit_value_floor: 100000 | GBP total at which the value part is 0 (log scale)
- fit_value_ceiling: 50000000 | GBP total at which the value part is full (log scale)
- fit_w_buyers: 15 | weight of the number of distinct buyers
- fit_buyers_half: 5 | distinct buyers at which that part reaches half its weight
- fit_w_lookalike: 0 | weight of the lookalike score (0-100) from icp_profile against known customers
- fit_w_uk: 5 | small bonus when the supplier has a UK address

## Timing (sum of signals, capped)
- timing_cap: 100 | maximum timing score
- retender_min_value: 100000 | GBP, smallest contract that counts as a re-tender signal
- retender_w_far: 40 | points when a contract ends in the far window
- retender_far_min_m: 6 | far window starts (months from now)
- retender_far_max_m: 18 | far window ends (months from now)
- retender_value_share: 0.5 | part of the re-tender points that depends on contract size (log scale from retender_min_value to retender_value_full)
- retender_value_full: 10000000 | GBP contract size that gets the full re-tender points
- retender_w_near: 15 | points when a contract ends in under far_min months
- award_w: 20 | points for a fresh award (single-supplier notice)
- award_w_framework: 10 | points for a fresh award on a framework (4+ suppliers)
- award_half_life_d: 60 | days after which the award signal halves
- live_w: 35 | points for an open tender in a CPV class the supplier already won in
- live_count_share: 0.5 | part of the live points that depends on how many open tenders match
- live_half: 3 | matching open tenders at which that part is half full
- live_cpv_digits: 5 | CPV digits that must match (3 = broad group, 5 = class, 8 = exact code)
- live_min_value: 100000 | GBP, open tenders below this value are ignored (unpriced tenders count)
- live_max_listed: 5 | open tenders kept per account in output

## Size (estimated bid volume -> outsourced bids -> deal value)
- bt_eff_full: 1.0 | bid effort of one win by open, restricted, competitive, negotiated or dialogue procedure (a full bid)
- bt_eff_calloff: 0.1 | effort of a framework or DPS call-off win (guess, replace with real data; reseller call-offs are mostly catalogue or price-only quotes, so they count for a tenth; services call-offs may merit 0.25)
- bt_eff_direct: 0 | effort of a direct award, single tender, catalogue purchase or award without prior publication (nobody wrote a bid); also the effort of a call-off or unknown win with only 1 bid received (never applied to open, restricted or competitive procedures)
- bt_eff_unknown: 0.25 | effort when the procedure is Other, Not specified or blank (guess; thousands of Contracts Finder awards are Other or Not specified, kept below a full bid and above a direct award)
- bt_win_rate: 0.40 | share of bids that win; est bids a year = effort-weighted wins in recent_months / this (guess, Enable UK benchmarks give 0.30-0.42, replace with customer data)
- bt_bids_per_writer: 12 | bids one bid writer handles a year (guess, no UK source; plausible range 8-20)
- bt_cap: 60 | most writers one supplier can get (sanity cap, guess)
- bt_min_seats: 1 | not used for the bids basis;  smallest seat purchase when the supplier has any writers (unconfirmed, Inventive.ai; replace with the real minimum)
- bt_price_per_seat: 4400 | GBP a seat a year (guess, replace with real price; market range GBP 4000-4800)
- bt_writers_full: 40 | writers that give the full size score of 100 (log scale from 1 writer = 0)
- bt_size_floor: 0.4 | share of fit x timing kept at size 0; priority = fit x timing / 100 x (floor + (1 - floor) x size / 100)
- Team bands (shown, not scored): small = 1-3 writers, land at the seat minimum; mid = 4-15, department rollout; large = 16 and more, enterprise, multi-team deal.
- median_bids_received (shown, not scored): median bids received over the supplier's own Find a Tender awards where the notice states it; blank if none states it. Context for how contested its bids are.

## Bids basis (size_basis: bids)
- bt_outsourced_share: 0.5 | share of the supplier's bids it would outsource (guess; small teams outsource more)
- bt_price_per_bid: 3500 | GBP per bid written (guess)
- bt_units_full: 40 | outsourced bids a year that give the full size score (log scale, guess)
- fit_w_growth: 15 | weight of growing tender activity: effort-weighted wins in the last 6m against the 6m before; paid only when recent > prior and recent >= 2 (guess)
- growth_half: 3 | surplus of recent over prior wins at which the growth part is half full (guess)
- nonsme_mult: 0.2 | priority multiplier when the supplier is flagged non-SME (OCDS details.scale = large); the lower of this and the band multiplier applies (guess)
- band_mult_none: 0.5 | multiplier on priority per team band (guess): no estimated team
- band_mult_small: 1.0 | 1-3 writers, no real bid team
- band_mult_mid: 0.7 | 4-15 writers
- band_mult_large: 0.2 | 16 and more writers, in-house machine

## Ranking
- framework_min_suppliers: 4 | suppliers on one notice at which it counts as a framework
- per_notice_cap: 2 | max accounts per signal notice in the top list
- top_n: 50 | rows in the ranked list
- default_days: 365 | scoring window in days when --days is not given (online and offline)
- bdr_count: 7 | number of BDRs in the Book of Business
- recent_months: 12 | window used for the "awards in Nm" text in why

## Paid-tool signals (signals.py, `--signals <folder>`; start low, raise only after the refit in feedback.py)
- sig_w_visits: 5 | Timing points at most for website visits in the last 30 days (Lead Forensics); saturating curve
- sig_visits_half: 5 | visits at which that part is half full
- sig_w_pricing: 5 | Timing points when someone from the company viewed the pricing page
- sig_w_intent: 5 | Timing points for a topic intent surge on bid or proposal software (Bombora / G2)
- sig_w_hiring: 10 | Timing points at most for live bid-writer or bid-manager job ads in 90 days (Reed); saturating curve
- fb_min_closed: 30 | fewest closed deals (holdout excluded) before feedback.py proposes any refit (guess)
- sig_hiring_half: 2 | open bid roles at which that part is half full
- sig_hiring_adds_seats: 0 | not used for the bids basis; 1 = open bid roles add to the team size (team after hiring), 0 = Timing only
- sig_use_tussell: 1 | 1 = bids a year from Tussell or Stotles replace the award-based estimate when no real headcount exists
