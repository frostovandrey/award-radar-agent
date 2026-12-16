# Reverse-engineered ICP (from known AutogenAI customers' awards)

**A typical AutogenAI customer in this data wins contracts with a median value of £555,194 (middle half £119,462 to £3,719,162) mostly in CPV division 71 (23% of rows) from other buyers (23%), about 1.2 awards per month.**

- Data window: 2025-12-15 to 2026-12-13 (11.9 months), 58032 award rows from Find a Tender and Contracts Finder (cached).
- Customer rows: N = 397. Existing customers found in data: 16 (Arriva Group, Atkins, CMP, Fujitsu, HGS (Hinduja Global Solutions), Jacobs, Kyndryl, Mitie, Robertson Group, Salesforce, Serco, Siemens, Specsavers, SureServe, Transport UK, Twin Training).
- Customer list: `profiles/autogenai/customers.md` (public logo wall, whole-word name match). Currency is taken as stated (assumed GBP). Awards counted once per supplier, buyer, title, value, CPV.
- Honesty: Only public-sector awards show here; customers' private-sector and overseas work is invisible, and the customer list came from a logo wall (not a CRM).

## 1. CPV divisions (2-digit)

Rows with a CPV code: 397 of 397.

| Division | Rows | Share | Examples |
|---|---|---|---|
| 71 | 92 | 23% | [Atkins / Cambridgeshire and Peterborough Combined](https://www.find-tender.service.gov.uk/Notice/117774-2026); [Jacobs / Tees Valley Combined Authority](https://www.contractsfinder.service.gov.uk/Notice/bb2529cf-0cd4-447d-86d4-ad1048902eff); [Mitie / ESSEX COUNTY COUNCIL](https://www.contractsfinder.service.gov.uk/Notice/e3e67d42-1bef-49c2-972c-5965e3ba5883) |
| 50 | 38 | 10% | [Siemens / NHS Wales Shared Services Partnership-Pr](https://www.find-tender.service.gov.uk/Notice/112443-2026); [SureServe / The City of Edinburgh Council](https://www.find-tender.service.gov.uk/Notice/107732-2026); [Atkins / Sellafield Ltd](https://www.contractsfinder.service.gov.uk/Notice/a180d0e8-01e8-4d3c-841c-2b148456e556) |
| 45 | 38 | 10% | [SureServe / Citizen Housing Group Ltd](https://www.find-tender.service.gov.uk/Notice/117260-2026); [Atkins / Homes England (the name adopted by the H](https://www.contractsfinder.service.gov.uk/Notice/fe2cb2fa-e405-4a0e-b6ad-7577b75698e3); [Siemens / Northumbria Healthcare NHS Foundation Tr](https://www.contractsfinder.service.gov.uk/Notice/367cab24-1e33-4477-9e6a-3d7210cfeab0) |
| 60 | 34 | 9% | [Transport UK / LONDON BUS SERVICES LIMITED](https://www.find-tender.service.gov.uk/Notice/115472-2026); [Arriva Group / Leicestershire County Council](https://www.find-tender.service.gov.uk/Notice/112753-2026); [Mitie / Scottish Government](https://www.find-tender.service.gov.uk/Notice/103827-2026) |
| 85 | 34 | 9% | [Specsavers / Department of Health and Social Care (DH](https://www.contractsfinder.service.gov.uk/Notice/088d5ea1-f901-411d-bda4-2447cb2dc972); [Siemens / HealthTrust Europe LLP (HTE) acting on b](https://www.find-tender.service.gov.uk/Notice/058054-2026); [Serco / Department for Work & Pensions](https://www.find-tender.service.gov.uk/Notice/033162-2026) |
| 72 | 31 | 8% | [Serco / Cabinet Office](https://www.contractsfinder.service.gov.uk/Notice/be3ff077-6e88-4fcd-901a-5971cdae00d3); [Atkins / South Gloucestershire Council](https://www.contractsfinder.service.gov.uk/Notice/6fa58b93-7259-441b-a899-06fe22e12593); [Jacobs / South Gloucestershire Council](https://www.contractsfinder.service.gov.uk/Notice/06165d82-a520-46eb-8efd-52907cc32762) |
| 98 | 30 | 8% | [Atkins / Sellafield Ltd](https://www.contractsfinder.service.gov.uk/Notice/0a3e9e59-516d-479e-8025-6755668d34c0); [Atkins / Sellafield Ltd](https://www.contractsfinder.service.gov.uk/Notice/562ed829-2bd2-48c7-877d-bc4fbc4abaef); [Atkins / Sellafield Ltd](https://www.contractsfinder.service.gov.uk/Notice/e9e059be-3e3f-4af2-bc45-6340984b1cad) |
| 79 | 22 | 6% | [CMP / UK SHARED BUSINESS SERVICES LIMITED](https://www.contractsfinder.service.gov.uk/Notice/d2895d59-9953-4f00-898e-c54bdf212d19); [Jacobs / West Midlands Combined Authority](https://www.find-tender.service.gov.uk/Notice/112935-2026); [Mitie / Civil Nuclear Police Authority (CNPA)  /](https://www.contractsfinder.service.gov.uk/Notice/1295b34e-ee9d-411d-9c06-0ee01ab08db1) |
| 90 | 16 | 4% | [Atkins / The Royal Parks Ltd](https://www.contractsfinder.service.gov.uk/Notice/cdbfa005-4f32-4856-9e78-c1016aaa6240); [Mitie / SOUTH WESTERN RAILWAY LIMITED](https://www.find-tender.service.gov.uk/Notice/106195-2026); [SureServe / Amplius Living](https://www.contractsfinder.service.gov.uk/Notice/f87d4e06-e085-4a55-8e83-ecaef6447ebf) |
| 73 | 13 | 3% | [Jacobs / DfTc - Department for Transport](https://www.contractsfinder.service.gov.uk/Notice/11bf3140-cab4-4ef2-9ddf-c4d72473dd3f); [Atkins / Sellafield](https://www.contractsfinder.service.gov.uk/Notice/471a80f3-47f3-4193-9886-cf8cb317d4fe); [Siemens / The Common Services Agency (more commonl](https://www.find-tender.service.gov.uk/Notice/058092-2026) |

## 2. CPV groups (3-digit)

| Group | Rows | Share | Examples |
|---|---|---|---|
| 713 | 53 | 13% | [Atkins / Cambridgeshire and Peterborough Combined](https://www.find-tender.service.gov.uk/Notice/117774-2026); [Jacobs / Tees Valley Combined Authority](https://www.contractsfinder.service.gov.uk/Notice/bb2529cf-0cd4-447d-86d4-ad1048902eff); [Mitie / ESSEX COUNTY COUNCIL](https://www.contractsfinder.service.gov.uk/Notice/e3e67d42-1bef-49c2-972c-5965e3ba5883) |
| 601 | 33 | 8% | [Transport UK / LONDON BUS SERVICES LIMITED](https://www.find-tender.service.gov.uk/Notice/115472-2026); [Arriva Group / Leicestershire County Council](https://www.find-tender.service.gov.uk/Notice/112753-2026); [Mitie / Scottish Government](https://www.find-tender.service.gov.uk/Notice/103827-2026) |
| 851 | 31 | 8% | [Specsavers / Department of Health and Social Care (DH](https://www.contractsfinder.service.gov.uk/Notice/088d5ea1-f901-411d-bda4-2447cb2dc972); [Siemens / HealthTrust Europe LLP (HTE) acting on b](https://www.find-tender.service.gov.uk/Notice/058054-2026); [Specsavers / The Pensions Regulator](https://www.contractsfinder.service.gov.uk/Notice/db971c14-45dc-41d7-9a15-d53755f780e3) |
| 983 | 30 | 8% | [Atkins / Sellafield Ltd](https://www.contractsfinder.service.gov.uk/Notice/0a3e9e59-516d-479e-8025-6755668d34c0); [Atkins / Sellafield Ltd](https://www.contractsfinder.service.gov.uk/Notice/562ed829-2bd2-48c7-877d-bc4fbc4abaef); [Atkins / Sellafield Ltd](https://www.contractsfinder.service.gov.uk/Notice/e9e059be-3e3f-4af2-bc45-6340984b1cad) |
| 722 | 20 | 5% | [Serco / Cabinet Office](https://www.contractsfinder.service.gov.uk/Notice/be3ff077-6e88-4fcd-901a-5971cdae00d3); [Atkins / South Gloucestershire Council](https://www.contractsfinder.service.gov.uk/Notice/6fa58b93-7259-441b-a899-06fe22e12593); [Jacobs / South Gloucestershire Council](https://www.contractsfinder.service.gov.uk/Notice/06165d82-a520-46eb-8efd-52907cc32762) |
| 715 | 17 | 4% | [Atkins / A2R](https://www.contractsfinder.service.gov.uk/Notice/7a43d2d0-2271-49f3-a389-194093f9c454); [Jacobs / Defra](https://www.contractsfinder.service.gov.uk/Notice/65f3102c-3775-4020-8027-4bcbac0ccdf7); [Jacobs / Environment Agency](https://www.contractsfinder.service.gov.uk/Notice/76ca2771-d70b-4b79-ba65-c80529337aa2) |
| 452 | 15 | 4% | [Siemens / Northumbria Healthcare NHS Foundation Tr](https://www.contractsfinder.service.gov.uk/Notice/367cab24-1e33-4477-9e6a-3d7210cfeab0); [SureServe / Welland Procurement](https://www.contractsfinder.service.gov.uk/Notice/179d6d8c-2b98-4dc3-b966-74bf7601e816); [Jacobs / Environment Agency](https://www.contractsfinder.service.gov.uk/Notice/93a325e9-e2c0-402c-85ec-cd2bd3a950d9) |
| 710 | 15 | 4% | [Atkins / Cumberland Council](https://www.contractsfinder.service.gov.uk/Notice/b9d039eb-cb57-459b-9bc7-f32793774a28); [Jacobs / KENT COUNTY COUNCIL](https://www.contractsfinder.service.gov.uk/Notice/1051a259-4680-4489-8216-ca802cd25cc7); [Jacobs / KENT COUNTY COUNCIL](https://www.contractsfinder.service.gov.uk/Notice/7b20996c-e55c-4033-960e-e790cfa23160) |
| 500 | 14 | 4% | [Siemens / NHS Wales Shared Services Partnership-Pr](https://www.find-tender.service.gov.uk/Notice/112443-2026); [SureServe / London Borough of Bromley](https://www.find-tender.service.gov.uk/Notice/106599-2026); [Atkins / Sellafield Ltd](https://www.contractsfinder.service.gov.uk/Notice/a180d0e8-01e8-4d3c-841c-2b148456e556) |
| 504 | 12 | 3% | [Siemens / The Royal Free London NHS Foundation Tru](https://www.contractsfinder.service.gov.uk/Notice/d9dc25db-5e4a-4ab8-ad54-d6520f8a3dda); [SureServe / THE CAMBRIDGE HOUSING SOCIETY LIMITED](https://www.contractsfinder.service.gov.uk/Notice/16d21b3b-5b7c-4b4e-82d7-3c570e567e7c); [Siemens / Leeds Teaching Hospitals NHS Trust](https://www.contractsfinder.service.gov.uk/Notice/06325918-bd7a-4051-85e1-a11b6d32b94f) |
| 450 | 11 | 3% | [SureServe / Harlow Council](https://www.find-tender.service.gov.uk/Notice/111353-2026); [Atkins / Homes England (the name adopted by the H](https://www.contractsfinder.service.gov.uk/Notice/fe2cb2fa-e405-4a0e-b6ad-7577b75698e3); [Mitie / Ministry of Defence](https://www.contractsfinder.service.gov.uk/Notice/a895d5e8-8f7c-48d8-b19f-1c115b809d78) |
| 331 | 8 | 2% | [Siemens / NHS Tayside](https://www.find-tender.service.gov.uk/Notice/112548-2026); [Siemens / University Hospitals Sussex NHS Foundati](https://www.contractsfinder.service.gov.uk/Notice/5fd23f44-e210-4e08-af1e-a754f16d7148); [Siemens / Northumbria Healthcare NHS Foundation Tr](https://www.contractsfinder.service.gov.uk/Notice/a4281f04-98d8-4ff2-83be-db47508131af) |

## 3. Buyer types

Rules, first match wins: (1) buyer name keywords (NHS/health words; defence; council/borough/police/fire = local authority; university/college/school = education; housing; water/energy/rail/transport words = utilities/transport; ministry/department/agency words = central government); (2) OCDS buyer COFOG code 07 health, 02 defence, 09 education, 06 housing; (3) TED buyer type: regional authority = local authority, ministry or national agency = central government, utility activity = utilities/transport; (4) other. Keyword rules are crude, a few buyers will be misfiled.

| Buyer type | Rows | Share | Examples |
|---|---|---|---|
| central government | 57 | 14% | [Serco / Cabinet Office](https://www.contractsfinder.service.gov.uk/Notice/be3ff077-6e88-4fcd-901a-5971cdae00d3); [Fujitsu / Home Office](https://www.contractsfinder.service.gov.uk/Notice/50aceec8-66d3-40f1-b7e5-c5538ee7f455); [Jacobs / Environment Agency](https://www.contractsfinder.service.gov.uk/Notice/43255e6e-7f1a-42af-8dd7-ce9eed046387) |
| local authority | 90 | 23% | [Atkins / Cambridgeshire and Peterborough Combined](https://www.find-tender.service.gov.uk/Notice/117774-2026); [Jacobs / Tees Valley Combined Authority](https://www.contractsfinder.service.gov.uk/Notice/bb2529cf-0cd4-447d-86d4-ad1048902eff); [Arriva Group / Leicestershire County Council](https://www.find-tender.service.gov.uk/Notice/112753-2026) |
| NHS/health | 53 | 13% | [Specsavers / Department of Health and Social Care (DH](https://www.contractsfinder.service.gov.uk/Notice/088d5ea1-f901-411d-bda4-2447cb2dc972); [Siemens / NHS Tayside](https://www.find-tender.service.gov.uk/Notice/112548-2026); [Atkins / Chelsea and Westminster Hospital NHS Fou](https://www.contractsfinder.service.gov.uk/Notice/748ddd21-0a2b-4cc8-80fa-acd9264e6d86) |
| defence | 10 | 3% | [Atkins / Defence Science and Technology Laborator](https://www.contractsfinder.service.gov.uk/Notice/abed7a04-0fe5-48db-bb1e-deec4b51899a); [Mitie / Ministry of Defence](https://www.contractsfinder.service.gov.uk/Notice/a895d5e8-8f7c-48d8-b19f-1c115b809d78); [Serco / Ministry of Defence](https://www.contractsfinder.service.gov.uk/Notice/e9bfee5f-c68f-406d-a709-2c4e6a876198) |
| education | 19 | 5% | [Salesforce / STUDENT LOANS COMPANY](https://www.find-tender.service.gov.uk/Notice/090014-2026); [Mitie / Hopwood Hall College](https://www.contractsfinder.service.gov.uk/Notice/913c2c92-b5f2-4e2a-9fc3-67237cd1ea48); [Fujitsu / the Education Authority](https://www.find-tender.service.gov.uk/Notice/081908-2026) |
| housing | 18 | 5% | [SureServe / Citizen Housing Group Ltd](https://www.find-tender.service.gov.uk/Notice/117260-2026); [Atkins / Homes England (the name adopted by the H](https://www.contractsfinder.service.gov.uk/Notice/fe2cb2fa-e405-4a0e-b6ad-7577b75698e3); [Mitie / Housing Solutions](https://www.contractsfinder.service.gov.uk/Notice/233f7085-dcd6-4828-8b96-db9d64ab7faf) |
| utilities/transport | 59 | 15% | [Transport UK / LONDON BUS SERVICES LIMITED](https://www.find-tender.service.gov.uk/Notice/115472-2026); [Siemens / SCOTTISH POWER UK PLC](https://www.find-tender.service.gov.uk/Notice/113541-2026); [Jacobs / DfTc - Department for Transport](https://www.contractsfinder.service.gov.uk/Notice/11bf3140-cab4-4ef2-9ddf-c4d72473dd3f) |
| other | 91 | 23% | [CMP / UK SHARED BUSINESS SERVICES LIMITED](https://www.contractsfinder.service.gov.uk/Notice/d2895d59-9953-4f00-898e-c54bdf212d19); [Atkins / The Royal Parks Ltd](https://www.contractsfinder.service.gov.uk/Notice/cdbfa005-4f32-4856-9e78-c1016aaa6240); [Specsavers / Intellectual Property Office](https://www.contractsfinder.service.gov.uk/Notice/706292bf-f600-4fe5-bab3-e5a1b36b1c81) |

## 4. Contract value

Notices with a value: 380; with no value: 16.

| Statistic | Value | Example |
|---|---|---|
| min | £1 | [Specsavers / NHS BRISTOL, NORTH SOMERSET AND SOUTH GL](https://www.find-tender.service.gov.uk/Notice/105113-2026) (nearest notice, £0) |
| p25 | £119,462 | [Siemens / The Common Services Agency (more commonl](https://www.find-tender.service.gov.uk/Notice/058092-2026) (nearest notice, £117,846) |
| median | £555,194 | [Atkins / Sellafield Ltd](https://www.contractsfinder.service.gov.uk/Notice/3bc06971-cce8-456e-8a6d-815c205b2b6b) (nearest notice, £550,387) |
| p75 | £3,719,162 | [Mitie / University of Portsmouth Higher Educatio](https://www.find-tender.service.gov.uk/Notice/043115-2026) (nearest notice, £3,715,655) |
| max | £5,800,000,000 | [Serco / NHS London Procurement Partnership (Host](https://www.contractsfinder.service.gov.uk/Notice/163a0e3b-4151-4071-9387-550089c6705a) (nearest notice, £5,800,000,000) |

## 5. Per customer

Awards per month = rows / 11.9 months of data. Customers with under 3 rows are thin.

| Customer | Awards | Awards/month | Distinct buyers | Top CPV groups | Months with awards | Example |
|---|---|---|---|---|---|---|
| Atkins | 120 | 10.06 | 51 | 983 (30), 713 (28), 710 (11) | 13 | [Atkins / Cambridgeshire and Peterborough Combined](https://www.find-tender.service.gov.uk/Notice/117774-2026) |
| Jacobs | 63 | 5.28 | 22 | 713 (24), 715 (8), 732 (5) | 13 | [Jacobs / Tees Valley Combined Authority](https://www.contractsfinder.service.gov.uk/Notice/bb2529cf-0cd4-447d-86d4-ad1048902eff) |
| Siemens | 41 | 3.44 | 29 | 504 (11), 331 (8), 500 (6) | 13 | [Siemens / SCOTTISH POWER UK PLC](https://www.find-tender.service.gov.uk/Notice/113541-2026) |
| Mitie | 40 | 3.35 | 33 | 797 (7), 799 (5), 909 (5) | 12 | [Mitie / SOUTH WESTERN RAILWAY LIMITED](https://www.find-tender.service.gov.uk/Notice/106195-2026) |
| SureServe | 33 | 2.77 | 25 | 500 (6), 453 (6), 507 (5) | 10 | [SureServe / Citizen Housing Group Ltd](https://www.find-tender.service.gov.uk/Notice/117260-2026) |
| Specsavers | 30 | 2.52 | 27 | 851 (28), 850 (1), 337 (1) | 11 | [Specsavers / Department of Health and Social Care (DH](https://www.contractsfinder.service.gov.uk/Notice/088d5ea1-f901-411d-bda4-2447cb2dc972) |
| Arriva Group | 19 | 1.59 | 6 | 601 (14), 502 (2), 340 (2) | 9 | [Arriva Group / Leicestershire County Council](https://www.find-tender.service.gov.uk/Notice/112753-2026) |
| Transport UK | 17 | 1.43 | 2 | 601 (17) | 8 | [Transport UK / LONDON BUS SERVICES LIMITED](https://www.find-tender.service.gov.uk/Notice/115472-2026) |
| Serco | 12 | 1.01 | 10 | 850 (2), 502 (2), 722 (2) | 8 | [Serco / Cabinet Office](https://www.contractsfinder.service.gov.uk/Notice/be3ff077-6e88-4fcd-901a-5971cdae00d3) |
| Salesforce | 8 | 0.67 | 7 | 480 (3), 722 (2), 485 (2) | 7 | [Salesforce / OFCOM](https://www.contractsfinder.service.gov.uk/Notice/426a3fcd-7243-4223-9591-72b2438301ab) |
| Fujitsu | 6 | 0.50 | 4 | 722 (2), 302 (1), 723 (1) | 6 | [Fujitsu / Home Office](https://www.contractsfinder.service.gov.uk/Notice/50aceec8-66d3-40f1-b7e5-c5538ee7f455) |
| Kyndryl | 3 | 0.25 | 3 | 720 (2), 722 (1) | 3 | [Kyndryl / The Insolvency Service](https://www.find-tender.service.gov.uk/Notice/098307-2026) |
| Robertson Group (thin) | 2 | 0.17 | 2 | 452 (1), 450 (1) | 1 | [Robertson Group / The City of Edinburgh Council](https://www.find-tender.service.gov.uk/Notice/017867-2026) |
| CMP (thin) | 1 | 0.08 | 1 | 791 (1) | 1 | [CMP / UK SHARED BUSINESS SERVICES LIMITED](https://www.contractsfinder.service.gov.uk/Notice/d2895d59-9953-4f00-898e-c54bdf212d19) |
| HGS (Hinduja Global Solutions) (thin) | 1 | 0.08 | 1 | 640 (1) | 1 | [HGS (Hinduja Global Solutions) / DESNZ & DSIT Group Commercial](https://www.find-tender.service.gov.uk/Notice/004274-2026) |
| Twin Training (thin) | 1 | 0.08 | 1 | 800 (1) | 1 | [Twin Training / Kent County Council](https://www.find-tender.service.gov.uk/Notice/029074-2026) |

Customers on the list with no awards in this window: MTC Australia, oOh! Media, Youth Projects, MEGT, LMAC Group, Sketch Consulting, Salentis International.

## 6. How the lookalike score works

0-100 = 40% CPV similarity (overlap of the supplier's 3-digit and 2-digit CPV mix with the customers', 60/40) + 25% buyer-type overlap + 20% value band (supplier median value against the customers' p25-p75, falling off with distance) + 15% award frequency (supplier awards per month against the median customer, full marks at or above it). The text names the customers whose own CPV mix is closest (customers with 3+ rows only).

