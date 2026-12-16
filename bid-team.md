# Bid team size: how the agent estimates seats

AI bid-writing tools are sold per seat, one seat per person who writes bids. A supplier with 20 bid writers is worth about four times one with 5, so team size is one of the three axes in the ranking (Fit, Timing, Size). The weights and assumptions live in `scoring.md` and can be changed without touching code.

## The chain

1. **Wins in the last 12 months.** Award notices on Find a Tender and Contracts Finder, counted per supplier.
2. **Weighted by how the contract was won.** A written bid only counts in full when the tender was competitive. Weights are in `scoring.md`:
   - open, restricted or negotiated competition: 1.0
   - call-off from a framework or DPS: 0.1, because most are catalogue orders or price-only quotes
   - direct award, single tender, catalogue purchase: 0
   - procedure not stated: 0.25

   A call-off or unstated procedure where Find a Tender shows only one bid received counts as direct.
3. **Bids submitted.** Weighted wins divided by a win rate. Default 0.40. Published UK figures run from 30-35% for firms under 250 staff to about 42% for larger ones, and one benchmark puts the UK overall at 47%. Sources are in `research/bid-team-signals.md`.
4. **Bid writers.** Bids divided by bids handled per writer per year. Default 12. No UK survey gives this figure, so it is an assumption, with a working range of 8 to 20. It is capped at 60.
5. **Seats.** The number of writers, with a 5-seat minimum (a vendor-style minimum, unconfirmed).
6. **Deal value per year.** Seats times the price per seat. The default of £4,400 is a guess built from competitor price estimates. Put the real list price here.
7. **Size score (0-100).** On a log scale, so the jump from 1 writer to 5 counts as much as the jump from 8 to 40.

**Priority = Fit x Timing / 100 x (0.4 + 0.6 x Size / 100).** A perfect-fit company with a contract about to expire still ranks low if it has one bid writer.

## Context shown next to the estimate

- **Competition:** Find a Tender awards record how many bids each tender received. The median for the supplier's own awards shows how crowded its market is. A crowded market means more losing bids, so more writing work per win.
- **Hiring (connector built, sample data only):** job ads for bid writers or bid managers mean the team is growing or stretched. That is a floor on team size and a strong reason to call.
- **Company size (planned):** Companies House accounts (number of employees) cap the estimate for small firms.

## Scenarios by band

| Band | Writers (est.) | What the deal looks like | How the BDR plays it |
|---|---|---|---|
| Small | 1-3 | Seat minimum, about £22k a year | Land: one pilot bid, quick time-to-value, the owner signs |
| Mid | 4-15 | Department rollout, £22k-66k | Head of bids is the buyer. Show hours saved per bid and win rate |
| Large | 16+ | Enterprise, several bid teams, £70k+ | Multi-threaded: bid director, ops and IT security. Start with one team, then expand |

## Known limits

- Wins count notices, so one framework place counts as one win even though it can lead to many call-offs.
- Private-sector bids are invisible in public data, so the estimate is a floor for companies that also sell to the private sector.
- Bids per writer differs a lot between a 10-page and a 300-page bid. That is why it sits in `scoring.md`, where a real figure can replace it.
- One real number from the sales team, such as the typical seat count of current customers, beats every assumption here.
