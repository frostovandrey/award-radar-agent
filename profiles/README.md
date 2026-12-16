# Seller profiles: add a seller in 5 steps

The engine (`fetch_and_score.py`) holds no seller facts. Everything seller-specific is in `profiles/<id>/`. Run: `python fetch_and_score.py --offline --profile <id>`. Default `autogenai` writes to `output/`; any other id writes to `output/<id>/` (same files and field names, plus `meta.profile`).

1. Copy `profiles/bid-consultancy/` to `profiles/<id>/`.
2. `profile.md`: set `seller`, `size_basis` (`writers` = deal is seats x price per seat; `bids` = deal is est_bids x outsourced share x price per bid), `strategic_bonus` (fit points for Cabinet Office strategic suppliers, 0 = flag only). Write product, unit, personas, triggers as prose.
3. `scoring.md`: set price and unit keys (`bt_price_per_seat`, `bt_min_seats` for writers; `bt_price_per_bid`, `bt_outsourced_share`, `bt_units_full` for bids), fit weights, `band_mult_*` (priority multiplier per team band, 1 = off) and `fit_w_growth` (rising tender activity, 0 = off). Mark every guess.
4. `customers.md`: one `- Name: pattern, pattern` line per customer. Empty file = no lookalike, so `fit_w_lookalike` must be 0. `icp.md` (who to exclude) and `segments.md` (CPV prefix groups) are copied and edited the same way.
5. Run offline with `--as-of`, read the top 10 and the `why` text, adjust scoring.md, rerun.

Shared: `shared/strategic-suppliers.md` (gov.uk list, fetched 13.12.2026, 36 names; refresh by hand). Match is on normalised name, whole-token prefix. Flag `strategic_supplier` in accounts.json and in why.
Notes: `growth` needs two years of cached awards to mean anything; with one year it saturates for everyone. CRM scripts and `verify_briefs.py` read `output/` (default profile) only.
