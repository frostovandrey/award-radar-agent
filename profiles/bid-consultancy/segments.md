# Segments (by CPV prefix)

Edit the prefixes, rerun `python fetch_and_score.py --offline`. Format: `- Segment name: prefix, prefix | note`. A prefix is 2 or more CPV digits; the longest matching prefix wins. Anything unmatched is "Other".
An account gets the segment that holds the biggest share of its award rows (ties go to the larger contract value).

- IT/digital: 72, 48, 30, 64 | IT services, software, IT equipment, telecoms
- Construction/engineering: 45, 71, 77 | building works, architecture and engineering, grounds
- FM/outsourcing: 50, 70, 90, 55 | maintenance, real estate, cleaning and waste, catering
- Professional services: 79, 66, 73 | consulting, legal, audit, recruitment, financial services, research
- Care/employability: 85, 80, 98 | health and social care, training, other community services
- Transport: 60 | transport services
