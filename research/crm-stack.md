# CRM stack research (as of 13.12.2026)

Confidence tags: [H] read on official page, [M] official page plus my knowledge or secondary source, [L] unverified.
HubSpot docs now exist in two path styles: legacy `api.hubapi.com/crm/v3/...` (still works, shown below) and date-versioned `/crm/objects/2026-09/...` (same bodies). Use v3 paths; swap to dated paths later if needed.

## 1. HubSpot

### 1.1 Auth (important change)
- Legacy private apps: creation DISABLED Oct 26 2026 for existing accounts (Sept 28 2026 for new accounts). Existing ones keep working. [H]
  https://developers.hubspot.com/changelog/legacy-private-app-creation-sunset
- Replacement for in-account integrations: Service Keys. Create at Settings > Integrations > Service Keys (or Development > Keys > Service Keys). Needs Developer Tools access (super admin). Send as `Authorization: Bearer <key>`. A key only gets scopes the creating user has. No webhooks support, rotate with 7-day grace. Public beta per changelog, one blog says now generally available. [H/M]
  https://developers.hubspot.com/changelog/service-keys
- Free-account eligibility for Service Keys: NOT confirmed in official docs. [L] One secondary guide says all hubs and tiers. Test: log in to the free portal, look for the Service Keys page. Fallback: project-based app via HubSpot CLI (also free to build) or, if the account already has a legacy private app, use it.
- Token sanity check: `POST /oauth/v2/private-apps/get/access-token-info` (legacy private apps) [H].

### 1.2 Scopes (base set)
`crm.objects.companies.read`, `crm.objects.companies.write`, `crm.objects.deals.read`, `crm.objects.deals.write`, `crm.objects.owners.read`, `crm.schemas.companies.read/write`, `crm.schemas.deals.read/write` (property create), tasks use `crm.objects.contacts.write` historically (tasks scope sits under contacts/engagements; verify in the "Required Scopes" accordion of the tasks page, collapsed in my fetch). Scope names for owners/schemas [M]; tasks scope [L].

### 1.3 Property group and custom properties
- Group: `POST /crm/v3/properties/companies/groups` body `{"name":"prospect_scoring","label":"Prospect scoring","displayOrder":-1}` [M] (same for `deals`).
- Property: `POST /crm/v3/properties/companies` [H]
```json
{"groupName":"prospect_scoring","name":"ag_prospect_id","label":"AG prospect ID","type":"string","fieldType":"text","hasUniqueValue":true}
```
  Others: `ag_fit_score` (number/number), `ag_intent_score`, `ag_timing_score`, `ag_total_score`, `ag_tier` (enumeration/select with options A,B,C), `ag_why_now` (string/textarea), `ag_rank` (number). Up to 10 unique-ID properties per object [H].
- FREE TIER LIMIT: only 10 custom properties IN TOTAL (across contacts, companies, deals), and 1 pipeline per object type. [H] https://legal.hubspot.com/hubspot-product-and-services-catalog/free-tools
  Design for it: companies: `ag_rank`, `ag_tier`, `ag_total_score`, `ag_why_now` (4); optional unique id not needed, use the built-in `domain` (built-in, does not count). Deals: 1-2 max. Put fit/intent/timing breakdown into the why-now text or a task body instead. Check live numbers: `GET /crm/limits/2026-09/custom-properties` and `/pipelines` (docs list endpoints, no free numbers) [H].
- Custom unique properties, calculated properties, custom objects, association labels: Pro/Enterprise or restricted [M]; confirm hasUniqueValue works on free by trying it. [L]

### 1.4 Batch upsert companies
`POST https://api.hubapi.com/crm/v3/objects/companies/batch/upsert` [H] https://developers.hubspot.com/docs/api-reference/legacy/crm/objects/companies/batch/upsert-companies
```json
{"inputs":[
 {"idProperty":"domain","id":"acme.co.uk","properties":{"name":"Acme Ltd","domain":"acme.co.uk","ag_rank":"1","ag_tier":"A","ag_total_score":"87","ag_why_now":"Hiring head of bids; won framework Nov 2026"}}
]}
```
- `id` holds the value of the `idProperty`. Response 200 or 207 (partial, with `errors`, `numErrors`); each result has `new: true/false`. Scope `crm.objects.companies.write` [M]. Max inputs per batch: not on the page; known as 100 [M]. Send 50 in one call.
- `domain` is HubSpot's primary dedupe key; use bare domain, no www or scheme [H].
- Properties must exist first; values as strings.

### 1.5 Deals and association
`POST /crm/v3/objects/deals` [H]
```json
{"properties":{"dealname":"Acme Ltd - AutogenAI","amount":"25000","pipeline":"default","dealstage":"appointmentscheduled","closedate":"2027-03-31T00:00:00Z"},
 "associations":[{"to":{"id":"COMPANY_ID"},"types":[{"associationCategory":"HUBSPOT_DEFINED","associationTypeId":341}]}]}
```
- Omit `pipeline` to get default. Stage internal IDs vary: read `GET /crm/v3/pipelines/deals` first (default stage ids usually `appointmentscheduled`, `qualifiedtobuy`, ... [M]). `amount` is built-in, not custom.
- Association type IDs (HUBSPOT_DEFINED): deal to company 341, company to deal 342, task to company 192, task to deal 216, task to contact 204 [H] https://developers.hubspot.com/docs/api-reference/legacy/crm/associations/associate-records/guide
- After-the-fact: `PUT /crm/v4/objects/deals/{dealId}/associations/default/companies/{companyId}` [M]. Dated form: `PUT /crm/objects/2026-09/{from}/{id}/associations/{toType}/{toId}/{typeId}` [H].
- Get company IDs: upsert response `results[].id`.

### 1.6 Owners and tasks
- List owners: `GET /crm/v3/owners` (dated: `/crm/owners/2026-09`), returns `results[].id,email,firstName,lastName,userId,archived`. Use `id` (not `userId`) for assignment [H]. Scope `crm.objects.owners.read` [M].
- Task: `POST /crm/v3/objects/tasks` [H]
```json
{"properties":{"hs_task_subject":"Call Acme: Why now - hiring head of bids","hs_task_body":"Fit 90 / Intent 70 / Timing 80","hs_timestamp":"2026-12-16T09:00:00Z","hs_task_status":"NOT_STARTED","hs_task_priority":"HIGH","hubspot_owner_id":"OWNER_ID"},
 "associations":[{"to":{"id":"COMPANY_ID"},"types":[{"associationCategory":"HUBSPOT_DEFINED","associationTypeId":192}]}]}
```
`hs_timestamp` required (due date). Status values NOT_STARTED, COMPLETED documented.

### 1.7 Search (find existing customers / open deals)
`POST /crm/v3/objects/companies/search` [H]
```json
{"filterGroups":[{"filters":[{"propertyName":"domain","operator":"IN","values":["a.co.uk","b.co.uk"]}]}],
 "properties":["name","domain","lifecyclestage","hs_is_target_account"],"limit":100}
```
- Customer filter: `lifecyclestage EQ customer`. Open deals: `POST /crm/v3/objects/deals/search` with `dealstage NOT_IN [closedwon, closedlost]` or `hs_is_closed EQ false` [M], or read company associations.
- Limits: 5 requests/sec per account, 200 per page, 10,000 results per query; filterGroups max 5 groups, 6 filters each, 18 total per current docs (older changelog said 25 total, check) [H] https://developers.hubspot.com/docs/api-reference/latest/crm/search-the-crm
- Alternative with no search: batch read `POST /crm/v3/objects/companies/batch/read` with `idProperty:"domain"` [H].

### 1.8 Rate limits
Free and Starter: 100 calls per 10 s per app, 250,000 per day per account [H] https://developers.hubspot.com/docs/api/usage-details . 50 companies = 1 upsert + ~50 deals + ~50 tasks (or use `/batch/create` for deals and tasks, 100 per batch [M]): trivially inside limits. Free CRM also: 2 users, 1 deal pipeline, tasks included.

## 2. Salesforce Data Import Wizard (CSV)
- Accounts: only `Account Name` required [M]. Useful: `Website`, `Industry`, `Description`, `Billing Country`, plus custom fields created beforehand. Wizard matches accounts on Name+Site only for new imports [M]. Limit 50,000 records per import [H].
- Opportunities: `Opportunity Name`, `Close Date`, `Stage`, `Account Name` (to link) [H]. Plus `Amount`, `Next Step`, `Description`.
- Custom fields (Fit, Intent, Timing, Tier, Why now) must be created in Setup first. Sources: https://help.salesforce.com/s/articleView?id=sf.import_wizard_requirements.htm , https://trailhead.salesforce.com/en/content/learn/modules/lex_implementation_data_management/lex_implementation_data_import

## 3. Clay and Apollo
- Apollo: account CSV needs at least one of `Account Name`, `Account Website (Domain)`; best both; domain bare, no www. Duplicates checked on domain. Needs permission to bulk import. Enrichment on import is paid-only; plain import on free plan not confirmed [L]. https://knowledge.apollo.io/hc/en-us/articles/4409154067981
- Clay: import CSV as a new table; pick the domain column as input for enrichment. No required header name found [M]. Free plan has monthly credit cap; check. https://university.clay.com/fr/docs/csv-import-overview
- Simple export columns for both: `company_name,domain,rank,tier,total_score,why_now`.

## 4. Slack incoming webhook
`POST <webhook URL>`, `Content-Type: application/json`. Limits: 50 blocks, header text 150 chars, section up to 10 fields. URL is a secret, keep out of git. https://docs.slack.dev/messaging/sending-messages-using-incoming-webhooks/
```json
{"text":"Prospect digest: 50 accounts, 12 tier A",
 "blocks":[
  {"type":"header","text":{"type":"plain_text","text":"Top prospects - 13 Dec"}},
  {"type":"section","text":{"type":"mrkdwn","text":"*1. Acme Ltd* (A, 87)\nWhy now: hiring head of bids"}},
  {"type":"section","fields":[{"type":"mrkdwn","text":"*Fit*\n90"},{"type":"mrkdwn","text":"*Timing*\n80"}]},
  {"type":"divider"},
  {"type":"context","elements":[{"type":"mrkdwn","text":"Pushed to HubSpot: 50 companies, 12 deals, 12 tasks"}]}
 ]}
```
Keep `text` as fallback for notifications.

## 5. Scoring best practice (4 sources)
- Score fit and intent/momentum separately, then tier; do not collapse into one opaque number. Example weights 40% fit, 30% intent, 30% engagement; vendor-specific, not a standard. https://www.factors.ai/blog/account-scoring-guide
- Tier A strong fit plus active intent (fast, personal outreach); B good fit, low or unknown intent; C moderate fit, automated nurture; disqualify poor fit. Size tiers to team capacity. https://salesmotion.io/blog/account-segmentation-guide , https://tomba.io/blog/account-segmentation
- Timing decays: refresh intent and engagement weekly, fit monthly; old signals count less. https://tomba.io/blog/account-prioritization
- Do not over-weight third-party intent; track win rate and cycle length by tier to validate. https://www.lemlist.com/blog/account-scoring , https://leadscorehub.com/articles/account-scoring.html
- "Why now" field: one line naming the trigger (hire, funding, tender, news) with a date; put in the CRM and the task subject. Source claims here are my synthesis, no source mandates the exact field [L].

## Open checks before coding
1. Does the free portal show Service Keys? 2. Does `hasUniqueValue` property creation work on free (not needed if using `domain`)? 3. Exact scope list in tasks and owners "Required Scopes" accordions. 4. Default deal stage ids via `GET /crm/v3/pipelines/deals`.
