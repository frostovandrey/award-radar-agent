# Award Radar Agent

**An AI sales agent that tells a sales team which companies to call this week, why now, and roughly what the deal is worth. Every contract fact links back to a public notice.**

[![tests](https://github.com/frostovandrey/award-radar-agent/actions/workflows/tests.yml/badge.svg)](https://github.com/frostovandrey/award-radar-agent/actions/workflows/tests.yml)

**[Open the live dashboard](https://frostovandrey.github.io/award-radar-agent/)** (nothing to install)

![Dashboard overview: accounts plotted by fit and timing, with the top five to call this week](app/screenshots/overview-dark.png)

## The problem

Companies that sell to the UK government write bids all year. Anyone selling them bid-writing software or help needs to know who writes the most bids, and when the next big one is due. Sales teams usually start from a bought list that says neither.

The government publishes the answer for free: every week, thousands of notices say who won which contract, for how much, and when it ends. Nobody in sales has time to read them. This agent does.

I used [AutogenAI](https://www.autogenai.com), which sells AI bid-writing software, as the example seller. A second profile (a bid-writing consultancy) shows that the same engine works for another business.

## What it does

```mermaid
flowchart LR
    A["1. Read<br/>12 months of public<br/>contract notices"] --> B["2. Clean<br/>merge duplicates, drop<br/>non-buyers and customers"]
    B --> C["3. Score<br/>fit, timing and<br/>bid-team size"]
    C --> D["4. Write<br/>Claude drafts a brief<br/>and an email"]
    D --> E["5. Check<br/>a script ties amounts,<br/>dates, buyers and links"]
    E --> F["6. Approve<br/>a person reads it,<br/>then HubSpot"]
```

1. **Read.** Two official UK sites, Find a Tender and Contracts Finder. Free, no key needed.
2. **Clean.** Existing customers come out too, along with councils, NHS bodies, schools and charities.
3. **Score.** Three questions: does it look like a customer, is something happening now, and how big is its bid team? The best 50 make the list.
4. **Write.** I ask Claude to write a one-page brief and outreach drafts for the top 3. It follows [written instructions](skills/tender-signal-brief/SKILL.md).
5. **Check.** A plain Python script ties each amount, date, buyer and link to the same contract. If they don't belong together, the draft fails.
6. **Approve.** The agent never contacts anyone. Once I approve, companies, deals and tasks go to HubSpot, the sales team's customer database.

## What the last published run found

Data up to 21 December 2026:

| | |
|---|---|
| Suppliers scanned | 15,711 |
| Accounts ranked | 50, split evenly across 7 salespeople |
| Top 3 | Softcat, Phoenix Software, WSP UK |
| Estimated value of the 50 | about £1.3m a year (a model built on assumptions, see below) |
| Pushed to my own HubSpot (run of 14 December) | 44 companies, 44 deals, 44 tasks. The other 6 are left out on purpose, so that a sales team could compare results with and without the agent |

Click any account in the dashboard to see why it ranks where it does:

![Account view for Softcat: the reason to call, score breakdown and bid-team estimate](app/screenshots/drawer.png)

## How I built it with AI

I come from audit, not software engineering. I built this with Claude Code: I set the goal, the rules and the checks, and Claude wrote most of the code.

- **AI does the language, code does the numbers.** Claude writes the briefs. Scoring and checking are ordinary Python that gives the same answer every time.
- **I don't trust a figure I can't trace.** That is the audit habit behind step 5.
- **A second AI reviews the first.** Before publishing, a separate Claude recalculated two of the top three from the raw notices and tried to break everything else. Most of the fixes below came from reviews like that.

### What went wrong, and what I changed

| What went wrong | What changed | Result |
|---|---|---|
| The number check had gaps. A reviewer swapped a buyer's name and the draft still passed | Amount, date, buyer and link must now come from one contract | A test now plants 53 errors on every change, and all 53 must be caught |
| Big resellers looked too big. Each small order under an existing agreement counted as a quarter of a full bid | Those orders now count for a tenth | Softcat's estimated bid team fell from about 30 people to 18 in that run |
| Two firms were counted as one. A wrong company number typed by a buyer gave Phoenix Software more than 100 awards that belong to Bytes Software Services | A company's number is now the one most of its notices use | Phoenix Software fell from 425 awards to 315 on the same data |
| Some notices were missing and nothing said so. The government sites sometimes stop halfway through an answer | An answer that looks cut short is asked again in smaller pieces, and working days without a single notice are reported | About 850 missing notices found, out of 48,000. The top 3 stayed the same |
| The automatic refresh published new numbers next to old briefs | Nothing is published until the briefs pass the check | The public dashboard and its briefs match |
| Re-running the HubSpot sync reopened tasks a salesperson had finished | The sync checks each task first, and compares the contract, not the wording | Finished work stays finished |
| If a government site was down, the run still looked successful | The run now stops and keeps the last good results | No old data dressed up as new |

## What is real and what is not

- **Real:** the public data, ranking, briefs, number check, dashboard and HubSpot sync.
- **Built, tested on made-up data only:** connectors for paid tools such as Clay, Sales Navigator and Lead Forensics. I have no paid accounts, so those files are marked SAMPLE.
- **Estimates:** bid-team size and deal value. They rest on assumptions (a 40% win rate, 12 bids per writer a year, £4,400 a year for each software user), each listed in [`scoring.md`](profiles/autogenai/scoring.md) and easy to change.
- **Not proven yet:** that calling these accounts wins more deals. That needs a real sales team.

More detail: [known limits](TECHNICAL.md#known-limits).

## Try it

You need Python 3.12 or later. Nothing else to install.

```
git clone https://github.com/frostovandrey/award-radar-agent.git
cd award-radar-agent
python verify_briefs.py                 # check every number in the briefs
python verify_briefs.py --tamper-demo   # change a number and watch the check fail
python run_all.py --tests               # all tests, then the pipeline on sample data
```

To pull fresh government data, run `python refresh.py`. The first run takes about an hour, later ones about a minute. New data usually makes the briefs out of date, and the script says so.

## Where to look next

| If you want | Open |
|---|---|
| The briefs and outreach drafts | [`output/briefs.md`](output/briefs.md), [`output/outreach-drafts.md`](output/outreach-drafts.md) |
| How bid-team size is estimated | [`bid-team.md`](bid-team.md) |
| The plan for a company to run it, with costs | [`blueprint.md`](blueprint.md) |
| Commands, file map and limits | [`TECHNICAL.md`](TECHNICAL.md) |

## About

Built by Andrii Morozov, London. Find me on [LinkedIn](https://www.linkedin.com/in/andrii-morozov-uk).

This is an independent portfolio project. I don't work for AutogenAI, and neither AutogenAI nor the companies listed had any part in it. The outreach drafts are examples written from a salesperson's point of view, and none were sent.

Contains public sector information licensed under the [Open Government Licence v3.0](https://www.nationalarchives.gov.uk/doc/open-government-licence/version/3/). Code: [MIT](LICENSE).
