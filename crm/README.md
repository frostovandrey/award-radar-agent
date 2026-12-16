# crm/ - push the 50 ranked accounts into a CRM

Python 3 standard library only. Reads `../output/accounts.json`. Run from the repository folder.

## Setup (HubSpot)
1. HubSpot > Settings > Integrations > Service Keys > create a key (needs super admin).
   Legacy private apps can no longer be created.
2. Scopes: `crm.objects.companies.read/write`, `crm.objects.deals.read/write`, `crm.objects.owners.read`,
   `crm.schemas.companies.read/write`, plus the tasks scope (shown on the tasks API page; usually under contacts/engagements).
3. `copy crm\.env.example crm\.env`, paste the key after `HUBSPOT_TOKEN=`. The file is git-ignored.
4. Free tier allows 10 custom properties in total; this uses 6 (group `tender_signals`), none on deals.

## Commands
- `python crm/hubspot_sync.py` - dry run (default): prints counts, writes `out/hubspot-plan.json`. Sends nothing.
- `python crm/hubspot_sync.py --apply` - creates the group and properties, upserts companies, creates one deal and one task per company
  (task due = contract end minus 6 months, assigned to the matching BDR owner if one exists). Rerun is safe: ids in `out/ids.json`, so it updates.
  Tiers: A = top 10, B = 11-30, C = rest (`TIER_MAX_RANK` in `common.py`).
- `python crm/hubspot_sync.py --read-back` - lists customers and companies with open deals into `out/crm-exclusions.json`.
- `python crm/export_csv.py` - `out/salesforce-accounts.csv`, `salesforce-opportunities.csv`, `clay-accounts.csv`.
- `python crm/slack_digest.py --dry-run` - Block Kit JSON for top 5 and new movers; without `--dry-run` it posts only if `SLACK_WEBHOOK_URL` is set.
- `python -m unittest crm.test_hubspot_sync` - tests with a fake HTTP layer (no network).
