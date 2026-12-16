# Seller profile: AutogenAI

Built from public sources on 13 December 2026. [3P] = third-party figure, unconfirmed. Lines `- key: value | note` are read by code; the rest is context for the BDR and the brief writer. Numbers for price and seat minimum live in `scoring.md` (bt_price_per_seat, bt_min_seats), one place only.

## Read by code
- seller: AutogenAI | seller name used in output text
- size_basis: writers | writers = deal is seats x price per seat; bids = deal is est_bids x outsourced_share x price per bid
- strategic_bonus: 5 | points added to fit when the supplier is on the Cabinet Office strategic suppliers list (profiles/shared/strategic-suppliers.md). Reason: vendor says about half of the 39 strategic suppliers already use it. 0 = flag only
- unit: bid-writer seat | unit of sale

## Context
- **Product:** AI proposal and bid writing platform, full lifecycle, writes new narrative to evaluation criteria, compliance and security focus.
- **Unit of sale:** annual per-seat licence for bid/proposal writers (and reviewers), enterprise contract, demo-led. Seat count tracks bid-team size.
- **Price per seat (best evidence):** about GBP 4,000-4,800 a year [3P, +/-40%]. Seat minimum about 5 [3P]. Entry deal about $25-30k a year. Values used by code: scoring.md.
- **Personas:** champion = Head of Bids / Bid Director / Bid Manager / Capture Director / Proposal Manager; economic buyer = Commercial Director / Growth Director / CEO or MD (smaller firms); security or IT review in US; procurement for enterprise.
- **Buying triggers:** high-volume or large tender, new framework wins or recompetes, win-rate or cost-per-bid pressure, flat headcount with rising bid volume, new head of bids, shadow ChatGPT/Copilot use, loss debrief on missed requirements, Procurement Act 2023 notice growth.
- **Sources of signal:** Find a Tender and Contracts Finder awards and open tenders (OCDS), Companies House, vendor customer page (customers.md).
- **Exclusions:** see icp.md (public bodies, NHS, education, charities, Big Four) and customers.md (existing logos). Fewer than 3 bid writers and no tender pipeline fit poorly.
