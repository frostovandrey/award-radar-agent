# Seller profile: bid-consultancy (example, all numbers are guesses)

An outsourced bid-writing firm (writes tenders for clients that have no or too small a bid team). Second example to show the engine is seller-agnostic. [guess] marks anything not backed by a source.

## Read by code
- seller: Example Bid Consultancy | seller name used in output text
- size_basis: bids | deal = est_bids x outsourced_share x price_per_bid (keys in scoring.md)
- strategic_bonus: 0 | strategic suppliers have in-house teams, so flag only
- unit: bid | unit of sale

## Context
- **Product:** bid writing as a service, priced per bid. [guess]
- **Unit of sale:** one tender response written for the client. Price per bid GBP 3,500 [guess, small bids GBP 1.5-3k, large GBP 8k+]. 
- **Who buys:** suppliers that keep winning public tenders but have no big bid team: 1-3 writers or bids written by the sales director. Small and mid bands score higher; large teams do it in house. [guess]
- **Personas:** MD or commercial director in small suppliers, head of bids in mid-size ones. [guess]
- **Buying triggers:** growing tender activity (more awards this year than last), open tender in a CPV class they won in, framework refresh, bid peak that exceeds the team. [guess]
- **No customers list:** customers.md is empty, so lookalike weight is 0 and the ranking uses CPV, segment and timing rules only.
- **Exclusions:** see icp.md (same public-sector and Big Four exclusions).
