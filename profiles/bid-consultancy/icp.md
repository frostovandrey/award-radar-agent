# ICP exclusions

Supplier names matching any keyword below are dropped before scoring. One rule per line: `- rule_name: kw1, kw2`.
Matching is case-insensitive on whole words (a trailing "s" is allowed). The script also uses OCDS party fields (see fetch_and_score.py).

- public_body: council, borough, authority, ministry, department, police, fire and rescue
- nhs: nhs, trust, integrated care, clinical commissioning
- education: university, college, school, academy trust
- charity: charity, cic, foundation, hospice, community interest
- big_four: deloitte, pwc, pricewaterhousecoopers, pricewaterhouse coopers, price waterhouse, ernst and young, ernst young, ey, kpmg
Big Four (big_four): professional services firms with their own bid teams, unlikely buyers.
