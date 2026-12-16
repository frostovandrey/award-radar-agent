"""Readable page with the scoring rules. Every number is read from scoring.md each time it runs. Writes rules.html."""
import os, re
HERE = os.path.dirname(os.path.abspath(__file__))
raw = open(os.path.join(HERE, "profiles", "autogenai", "scoring.md"), encoding="utf-8").read()
v = {k: float(x) for k, x in re.findall(r"^- (\w+): ([\d.]+) \|", raw, re.M)}
n = lambda k: f"{v[k]:g}"
gbp = lambda k: f"£{v[k]/1e6:g}m" if v[k] >= 1e6 else f"£{v[k]/1e3:g}k"
COLS = [
 ("Why call now?", "Timing points", [
  ("retender_w_far", f"A contract ends in {n('retender_far_min_m')} to {n('retender_far_max_m')} months", "There's a date, and money to lose"),
  ("live_w", "An open tender in their category", "They may be writing a bid today"),
  ("award_w", "A fresh win", f"A good way to start a call. Loses half its points every {n('award_half_life_d')} days"),
  ("retender_w_near", f"A contract ends in under {n('retender_far_min_m')} months", "Often too late, the new tender is already out")]),
 ("Is it our kind of company?", "Fit points", [
  ("fit_w_awards", "Contracts won in a year", "More wins, more bids to write"),
  ("fit_w_lookalike", "Similar to AutogenAI customers", "Work, buyers, contract size, how often they win"),
  ("fit_w_value", "Total contract value", f"From {gbp('fit_value_floor')} up to {gbp('fit_value_ceiling')}"),
  ("fit_w_buyers", "Different buyers", "Each buyer asks different questions"),
  ("fit_w_uk", "UK address", "A small bonus")])]
rows = lambda items: "".join(f'<div class="r"><b>{n(k)}</b><div><strong>{t}</strong><small>{s}</small></div></div>' for k, t, s in items)
cols = "".join(f"<section><h2>{h}</h2><p class=q>{q}, up to</p>{rows(i)}</section>" for h, q, i in COLS)
page = f"""<!DOCTYPE html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><title>The rules</title>
<link href="https://fonts.googleapis.com/css2?family=Source+Serif+4:opsz,wght@8..60,600&family=Inter:wght@400;500;600&display=swap" rel="stylesheet"><style>
:root{{color-scheme:light dark;--bg:light-dark(#fff,#10191e);--ink:light-dark(#121212,#e9eef1);--muted:light-dark(#56616b,#9fb0ba);--slate:light-dark(#2e6f8e,#72b6d6);--panel:light-dark(#e3ecf0,#18303c);--red:light-dark(#e3120b,#ff5d52);--rule:light-dark(#d5dde2,#26363f)}}
*{{box-sizing:border-box;min-width:0}}body{{margin:0;background:var(--bg);color:var(--ink);font:16px/1.4 Inter,system-ui,sans-serif;padding:22px max(3vw,16px)}}main{{max-width:1500px;margin:auto}}
.tab{{width:44px;height:6px;background:var(--red);margin-bottom:12px}}h1,h2,.r>b{{font-family:"Source Serif 4",Georgia,serif;font-weight:600}}h1{{font-size:34px;line-height:1.1;margin:0 0 18px}}
.g{{display:grid;grid-template-columns:1fr 1fr .8fr;gap:20px 44px}}section{{border-top:2px solid var(--ink);padding-top:12px}}h2{{font-size:23px;margin:0}}.q{{margin:2px 0 6px;color:var(--muted);font-size:15px}}
.r{{display:flex;gap:16px;align-items:center;padding:8px 0;border-bottom:1px solid var(--rule)}}.r>b{{font-size:34px;line-height:1;width:46px;color:var(--slate);font-variant-numeric:tabular-nums}}strong{{display:block;font-weight:600}}small{{font-size:14px;color:var(--muted)}}
ul{{margin:8px 0 22px;padding-left:18px}}li{{margin:5px 0}}.n{{background:var(--panel);padding:14px 16px}}.n p{{margin:0 0 8px}}code{{font:15px Consolas,monospace}}mark{{background:none;color:var(--red);font-weight:700}}@media(max-width:900px){{.g{{grid-template-columns:1fr}}}}
</style></head><body><main><div class="tab"></div><h1>The rules</h1><div class="g">{cols}
<section><h2>Who we leave out</h2><ul><li>AutogenAI customers</li><li>Public bodies and the NHS</li><li>Universities and schools</li><li>Charities</li><li>The Big Four</li></ul>
<div class="n"><p><strong>To change a rule, change one number</strong></p><p>All the points live in a text file. This is the line for a fresh win:</p><code>award_w: <mark>{n('award_w')}</mark></code></div></section>
</div></main></body></html>"""
open(os.path.join(HERE, "rules.html"), "w", encoding="utf-8").write(page)
