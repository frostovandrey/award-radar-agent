#!/usr/bin/env python3
"""Tick and tie for AI briefs, in two steps. Stdlib only.
1. Every number, date, amount and URL must exist in the company's record in accounts.json.
2. Facts must belong together: an amount, its date and its buyer, when written in one sentence, must come from the
   same contract; award and buyer counts must equal the record; links must point to the contracts the text names.
Not checked: whether the wording is fair, and what was bought (the title) beyond the buyer, amount and date."""
import argparse, json, re, sys, datetime as dt
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation
from pathlib import Path

HERE = Path(__file__).resolve().parent
MONTHS = {m: i for i, m in enumerate(
    "january february march april may june july august september october november december".split(), 1)}
MON_RE = "|".join(sorted(list(MONTHS) + [m[:3] for m in MONTHS] + ["sept"], key=len, reverse=True))
def mnum(s):
    s = s.lower().rstrip(".")
    return MONTHS.get(s) or next(v for k, v in MONTHS.items() if k.startswith(s[:3]))

ISO = re.compile(r"\b(\d{4})-(\d{2})-(\d{2})\b")
DMY = re.compile(rf"\b(\d{{1,2}})(?:st|nd|rd|th)?\s+({MON_RE})\.?,?\s+(\d{{4}})\b", re.I)
MDY = re.compile(rf"\b({MON_RE})\.?\s+(\d{{1,2}})(?:st|nd|rd|th)?,?\s+(\d{{4}})\b", re.I)
MY = re.compile(rf"\b({MON_RE})\.?,?\s+(\d{{4}})\b", re.I)
URL = re.compile(r"https?://[^\s,)\"'>\]]+")
SUF = r"(?:\s?(?:bn|billion|m|mn|million|k|thousand)\b)?"
MONEY = re.compile(rf"(?:GBP|£)\s?(\d[\d,]*(?:\.\d+)?){SUF}|(?<![\w.])(\d[\d,]*(?:\.\d+)?)\s?(?:bn|billion|million|mn|thousand|k)\b", re.I)
DM = re.compile(rf"\b(\d{{1,2}})(?:st|nd|rd|th)?\s+({MON_RE})\b(?!\s*,?\s*\d{{4}})", re.I)
MULT = {"bn": 10**9, "billion": 10**9, "m": 10**6, "mn": 10**6, "million": 10**6, "k": 10**3, "thousand": 10**3}
NUM = re.compile(r"(?<![\w.,])\d[\d,]*(?:\.\d+)?%?(?![\w])")
APPROX = re.compile(r"\b(?:about|approx\.?|approximately|around|roughly|nearly|almost|circa|c\.|over|under)\s*$", re.I)

def D(s):
    try: return Decimal(s.replace(",", "").rstrip("%"))
    except InvalidOperation: return None

def split_briefs(text):
    lines = text.splitlines()
    out, cur = [], None
    for i, ln in enumerate(lines, 1):
        m = re.match(r"##\s+(\d+)\.\s+(.+?)\s*$", ln)
        if m:
            cur = {"rank": int(m[1]), "company": m[2], "start": i, "lines": []}
            out.append(cur)
        if cur is not None:
            cur["lines"].append((i, ln))
    return out

def walk(o, nums, dates, urls, key=""):
    if isinstance(o, dict):
        for k, v in o.items(): walk(v, nums, dates, urls, k)
    elif isinstance(o, list):
        for v in o: walk(v, nums, dates, urls, key)
    elif isinstance(o, bool) or o is None: pass
    elif isinstance(o, (int, float)):
        nums.add(Decimal(repr(o)))
    elif isinstance(o, str):
        if o.startswith("http"): urls.add(o); return
        if key == "id": return
        for m in ISO.finditer(o):
            try: dates.add(dt.date(int(m[1]), int(m[2]), int(m[3])))
            except ValueError: pass
        rest = ISO.sub(" ", o)
        d = D(rest.strip()) if re.fullmatch(r"\s*[\d,]*\.?\d+\s*", rest) else None
        if d is not None: nums.add(d)
        else:
            for m in NUM.finditer(rest):
                d = D(m[0]);
                if d is not None: nums.add(d)

def allowed(rec):
    nums, dates, urls = set(), set(), set()
    walk(rec, nums, dates, urls)
    return nums, dates, urls

STOP = set("""council county city borough district department ministry office agency limited ltd plc llp
services service contract contracts framework frameworks public support national management provision
works project programme delivery digital technical advisor general other various supply supplies lot
the and for with from into this that their your""".split())
TOTAL_WORDS = re.compile(r"\b(?:public work|in total|overall|all told|in all)\b", re.I)

def names_of(c):
    """Words in a line that point to this contract: distinctive buyer/title words and the buyer acronym."""
    out = set()
    for f in ("buyer", "title"):
        for w in re.findall(r"[A-Za-z]+", c.get(f) or ""):
            if len(w) >= 5 and w.lower() not in STOP: out.add(w.lower())
    caps = [w for w in re.findall(r"[A-Za-z]+", c.get("buyer") or "") if w[0].isupper() and w.lower() not in ("and", "of", "for", "the")]
    if len(caps) >= 3: out.add("".join(w[0] for w in caps).lower())
    return out

def line_dates(line):
    """(month, day) pairs and (year, month) pairs written in a line, any format."""
    md, ym = set(), set()
    for m in ISO.finditer(line): md.add((int(m[2]), int(m[3]))); ym.add((int(m[1]), int(m[2])))
    for m in DMY.finditer(line): md.add((mnum(m[2]), int(m[1]))); ym.add((int(m[3]), mnum(m[2])))
    for m in MDY.finditer(line): md.add((mnum(m[1]), int(m[2]))); ym.add((int(m[3]), mnum(m[1])))
    for m in DM.finditer(line): md.add((mnum(m[2]), int(m[1])))
    for m in MY.finditer(line): ym.add((int(m[2]), mnum(m[1])))
    return md, ym

def same_amount(v, r, step=None):
    """True if amount r, rounded to the precision v is written in (step), is v. £6.9m has step 100,000; £505,000 has step 1."""
    if not r: return False
    r = Decimal(repr(r)); step = step or Decimal(1) if v == v.to_integral_value() else step or Decimal("0.01")
    return (r / step).quantize(Decimal(1), ROUND_HALF_UP) * step == v

def money_of(m):
    """(value, step) of a MONEY match."""
    body = m[1] or m[2]; v = D(body); dec = len(body.split(".")[1]) if "." in body else 0
    sm = re.search(r"(bn|billion|mn|million|m|thousand|k)$", m[0], re.I)
    mult = Decimal(MULT[sm[1].lower()]) if sm else Decimal(1)
    return v * mult, mult / (10 ** dec)

def _flat(s): return " ".join(w for w in re.findall(r"[a-z0-9]+", s.lower().replace("'", "").replace("\u2019", "")) if w not in ("of", "the", "for", "and"))

def buyer_named(buyer, text):
    """The text names this buyer: its first two words in order (Bank of England -> "bank england"), or its initials (DVSA)."""
    parts = re.split(r"\s+-\s+", buyer or "")
    if len(parts) > 1: return any(buyer_named(p, text) for p in parts)  # "DVSA - Driver and Vehicle Standards Agency"
    b = _flat(buyer or "").split()
    if not b: return False
    if f" {' '.join(b[:2])} " in f" {_flat(text)} ": return True
    caps = [w[0] for w in re.findall(r"[A-Za-z]+", buyer) if w[0].isupper() and w.lower() not in ("and", "of", "for", "the")]
    return len(caps) >= 3 and "".join(caps) in re.findall(r"[A-Z]+", text)

def sentences(line):
    """Sentences of a line. One with an amount but no date and no buyer ("£505,000, nice one.") joins the one before it."""
    out = []
    for s in re.split(r"(?<=[.?!])\s+(?=[A-Z£\"0-9])", line):
        if out and MONEY.search(s) and not re.search(MON_RE, s, re.I) and not ISO.search(s): out[-1] += " " + s
        else: out.append(s)
    return out

def tie_facts(b, rec):
    """Step 2. Returns [(line, claim, why)]."""
    bad, cited, urls, blk = [], [], [], ""
    pool = rec.get("notices", []) + rec.get("open_tenders", [])
    nm = rec.get("numbers") or {}
    for ln, line in b["lines"]:
        if ln == b["start"] or line.startswith(("Source data:", "Corpus")): continue
        if line.startswith("**"): blk = line.lower()
        for m in URL.finditer(line):
            u = m[0].rstrip("."); urls.append((ln, u)); label = line[:m.start()]
            if blk.startswith("**sources") and "," in label and not any(c.get("url") == u and buyer_named(c.get("buyer"), label) for c in pool):
                bad.append((ln, u, "link belongs to another buyer than its label says"))
        text = URL.sub(" ", line)
        for pat, key, what in ((r"\b(\d[\d,]*)\s+(?:contract\s+)?(?:awards|wins|contracts)\b", "awards_recent", "awards"),
                               (r"\b(\d[\d,]*)\s+(?:different\s+)?(?:public\s+)?buyers\b", "distinct_buyers", "buyers")):
            for m in re.finditer(pat, text):
                if key in nm and D(m[1]) != nm[key]: bad.append((ln, m[0], f"{what} must be {nm[key]}"))
        m = re.search(r"([\d.]+) months away", text)
        if m and "end_months" in nm and D(m[1]) != Decimal(str(nm["end_months"])): bad.append((ln, m[0], f"must be {nm['end_months']} months"))
        m = re.search(r"median number of bids.*? is ([\d.]+\d|\d)", text)
        if m and D(m[1]) != Decimal(str(rec.get("median_bids_received"))): bad.append((ln, m[0], f"median bids must be {rec.get('median_bids_received')}"))
        if re.search(r"[€$]\s?\d", text): bad.append((ln, text.strip()[:60], "amounts in the record are in pounds"))
        if blk.startswith("**bid team"): continue  # estimates, checked one by one in check_bidteam
        for s in sentences(text):
            money = [money_of(m) for m in MONEY.finditer(s)]
            if TOTAL_WORDS.search(s): money = [(v, st) for v, st in money if not same_amount(v, rec.get("total_value_gbp"), st)]
            full = {(int(m[1]), int(m[2]), int(m[3])) for m in ISO.finditer(s)} | {(int(m[3]), mnum(m[2]), int(m[1])) for m in DMY.finditer(s)} | {(int(m[3]), mnum(m[1]), int(m[2])) for m in MDY.finditer(s)}
            rest = DMY.sub(" ", MDY.sub(" ", ISO.sub(" ", s)))
            months = {(int(m[2]), mnum(m[1])) for m in MY.finditer(rest)}; days = {(mnum(m[2]), int(m[1])) for m in DM.finditer(rest)}
            if not money and not full and not months and not days: continue
            # an end date must be the end date, not the award date, and the other way round
            key = "end_date" if re.search(r"\bend(?:s|ing)?\b", s, re.I) else "deadline" if re.search(r"\bcloses?\b", s, re.I) else "date"
            def fits(c):
                m = ISO.match(str(c.get(key) or "")); y, mo, d = (int(m[1]), int(m[2]), int(m[3])) if m else (0, 0, 0)
                return all(same_amount(v, c.get("value"), st) for v, st in money) and full <= {(y, mo, d)} and months <= {(y, mo)} and days <= {(mo, d)}
            hit = [c for c in pool if fits(c)]; named = [c for c in hit if buyer_named(c.get("buyer"), s)]
            if not hit: bad.append((ln, s.strip()[:90], "amount and date do not belong to one contract"))
            elif not named: bad.append((ln, s.strip()[:90], f"buyer not named or wrong (record: {hit[0].get('buyer')})"))
            else: cited.append({c.get("url") for c in named})
    for ln, u in urls:
        if cited and not any(u in c for c in cited): bad.append((ln, u, "link is not a contract named in the text"))
    return bad

def tie_amount(v, line, rec, step=None):
    """Drafts: an amount must match (at the precision written) a contract that the same line names
    (buyer/title word, buyer acronym, or one of its dates), or the company total
    when the line says it is a total. Returns None if tied, else the reason."""
    words = {w.lower() for w in re.findall(r"[A-Za-z]+", line)}
    md, ym = line_dates(line)
    near = lambda r: same_amount(v, r, step)
    pool = rec.get("notices", []) + rec.get("open_tenders", [])
    # a full date in the line pins the contract: the amount must then belong to a contract with that date
    iso = lambda c, k: ISO.match(str(c.get(k) or ""))
    dated = [c for c in pool if any(m and (int(m[2]), int(m[3])) in md and (int(m[1]), int(m[2])) in ym
                                    for m in (iso(c, "date"), iso(c, "end_date"), iso(c, "deadline")))]
    hits = [c for c in dated or pool if near(c.get("value"))]
    for c in hits:
        if names_of(c) & words: return None
        for k in ("date", "end_date", "deadline"):
            m = ISO.match(str(c.get(k) or ""))
            if m:
                y, mo, d = int(m[1]), int(m[2]), int(m[3])
                if (mo, d) in md or (y, mo) in ym: return None
    if near(rec.get("total_value_gbp")) and TOTAL_WORDS.search(line): return None
    return "amount matches a contract not named in this line" if hits else "amount not in record"

def proof_ok(v, line, tok):
    """Drafts may quote an AutogenAI result from proof-points.json if the same line names that customer."""
    pf = HERE / "proof-points.json"
    if not pf.exists(): return False
    low = line.lower()
    for p in json.loads(pf.read_text(encoding="utf-8"))["points"]:
        if any(k in low for k in p["keywords"]) and v in {Decimal(str(x)) for x in p["numbers"]} and tok in NUM.findall(p["text"]): return True
    return False

def check_brief(b, rec, drafts=False):
    """returns (n_checked, [(line, claim, why)]). drafts=True also accepts human
    dates (day+month, or month+year for month-only) and money rounded the way it is written."""
    nums, dates, urls = allowed(rec)
    ym = {(d.year, d.month) for d in dates}
    md = {(d.month, d.day) for d in dates}
    n, bad = 0, []
    for ln, line in b["lines"]:
        if ln == b["start"] or line.startswith(("Source data:", "Corpus")): continue  # metadata lines, not claims
        s = line
        # company name: mask
        s = re.sub(re.escape(b["company"]), " ", s, flags=re.I)
        # URLs
        for m in URL.finditer(s):
            n += 1
            u = m[0].rstrip(".")
            if u not in urls: bad.append((ln, u, "URL not in record notices"))
        s = URL.sub(" ", s)
        # dates
        def date_hit(y, mo, d, txt):
            nonlocal n; n += 1
            try: v = dt.date(y, mo, d)
            except ValueError: bad.append((ln, txt, "invalid date")); return
            if v not in dates: bad.append((ln, txt, "date not in record"))
        def sub_iso(m): date_hit(int(m[1]), int(m[2]), int(m[3]), m[0]); return " "
        def sub_dmy(m): date_hit(int(m[3]), mnum(m[2]), int(m[1]), m[0]); return " "
        def sub_mdy(m): date_hit(int(m[3]), mnum(m[1]), int(m[2]), m[0]); return " "
        def sub_my(m):
            nonlocal n; n += 1
            if (int(m[2]), mnum(m[1])) not in ym: bad.append((ln, m[0], "month not in record dates"))
            return " "
        def sub_dm(m):
            nonlocal n; n += 1
            if (mnum(m[2]), int(m[1])) not in md: bad.append((ln, m[0], "day and month not in record dates"))
            return " "
        s = ISO.sub(sub_iso, s); s = DMY.sub(sub_dmy, s); s = MDY.sub(sub_mdy, s)
        if drafts: s = DM.sub(sub_dm, s)
        s = MY.sub(sub_my, s)
        # money
        def sub_money(m):
            nonlocal n; n += 1
            txt = m[0]
            if APPROX.search(s[:m.start()]) and not drafts:
                bad.append((ln, txt, "approximate wording")); return " "
            body = m[1] or m[2]
            has_suffix = bool(re.search(r"[a-z]$", txt, re.I)) and not txt.upper().endswith("GBP")
            if has_suffix and drafts:
                sm = re.search(r"(bn|billion|mn|million|m|thousand|k)$", txt, re.I)
                v = D(body)
                if v is None or not sm: bad.append((ln, txt, "amount not in record")); return " "
                v, step = money_of(m)
                why = tie_amount(v, line, rec, step)
                if why: bad.append((ln, txt, why))
                return " "
            if has_suffix:
                bad.append((ln, txt, "rounded/abbreviated amount")); return " "
            v = D(body)
            if v is not None and drafts and v >= 1000:  # plain GBP figure in a draft: tied to its contract
                why = tie_amount(v, line, rec)
                if why: bad.append((ln, txt, why))
                return " "
            if v is None or v not in nums: bad.append((ln, txt, "amount not in record"))
            return " "
        s = MONEY.sub(sub_money, s)
        # plain numbers / percentages
        for m in NUM.finditer(s):
            n += 1
            if APPROX.search(s[:m.start()]) and not drafts: bad.append((ln, m[0], "approximate wording")); continue
            v = D(m[0])
            if drafts and v is not None and proof_ok(v, line, m[0]): continue
            if v is None or v not in nums: bad.append((ln, m[0], "number not in record"))
    return n, bad

def check_draft_format(b):
    """Format rules for one outreach draft. Returns [(line, claim, why)]."""
    bad, sect, secs = [], None, {}
    for ln, line in b["lines"]:
        m = re.match(r"###\s+(.+?)\s*$", line)
        if m:
            sect = m[1].lower(); secs[sect] = []; continue
        if sect is not None: secs[sect].append((ln, line))
    def find(prefix):
        return next((v for k, v in secs.items() if k.startswith(prefix)), None)
    email = find("email")
    if email is None: bad.append((b["start"], "### Email", "section missing"))
    else:
        body = [l for _, l in email if l.strip() and not l.strip().lower().startswith("subject:")]
        if not any(l.strip().lower().startswith("subject:") for _, l in email):
            bad.append((email[0][0] if email else b["start"], "Subject:", "subject line missing"))
        words = len(" ".join(body).split())
        if words == 0: bad.append((b["start"], "email body", "empty"))
        elif words > 120: bad.append((b["start"], f"{words} words", "email body over 120 words"))
    li = find("linkedin")
    if li is None: bad.append((b["start"], "### LinkedIn note", "section missing"))
    else:
        txt = " ".join(l.strip() for _, l in li if l.strip())
        if not txt: bad.append((b["start"], "LinkedIn note", "empty"))
        elif len(txt) > 200: bad.append((b["start"], f"{len(txt)} chars", "LinkedIn note over 200 characters"))
    co = find("call openers")
    if co is None: bad.append((b["start"], "### Call openers", "section missing"))
    else:
        bl = [l.strip() for _, l in co if l.strip().startswith("-")]
        roles = ["head of bids", "commercial director", "ceo"]
        ok = len(bl) == 3 and all(re.match(rf'-\s*{r}:\s*".+"\s*$', x, re.I) for r, x in zip(roles, bl))
        if not ok: bad.append((b["start"], f"{len(bl)} bullets", 'need exactly 3: - Head of Bids: "...", - Commercial Director: "...", - CEO: "..."'))
    alltext = [l.strip() for _, l in b["lines"]]
    if not any(re.match(r"Source:\s*https?://", l) for l in alltext):
        bad.append((b["start"], "Source:", "Source line with URL missing"))
    if not any(re.match(r"Compliance:\s*\S", l) for l in alltext):
        bad.append((b["start"], "Compliance:", "Compliance line missing"))
    return bad

def check_bidteam(b, rec):
    """Bid team block: wins by procedure, weighted wins, bids, writers, seats and deal must equal the record exactly and be marked est."""
    bad, blk, on = [], [], False
    for ln, line in b["lines"]:
        if line.startswith("**"): on = line.lower().startswith("**bid team and deal size")
        elif on and line.strip().startswith("-"): blk.append((ln, line.strip()))
    if not rec.get("est_writers") and not rec.get("seats"): return bad
    if not blk: return [(b["start"], "Bid team and deal size", "block missing")]
    wb = rec.get("wins_breakdown") or {}
    def nz(x): return Decimal(repr(x)).normalize() if x is not None else None
    want = {
        "bid writers (est.)": (nz(rec.get("est_writers")), False),
        "seats (est.)": (nz(rec.get("seats")), False),
        "value per year (est.)": (nz(rec.get("deal_gbp")), True),
        "weighted wins (est.)": (nz(rec.get("competitive_wins")), False),
        "bids submitted (est.)": (nz(rec.get("est_bids")), False),
    }
    for label, (v, money) in want.items():
        hit = [(ln, l) for ln, l in blk if l.lower().lstrip("- ").startswith(label)]
        if not hit: bad.append((b["start"], label, "line missing or not marked (est.)")); continue
        ln, l = hit[0]
        m = re.search(r"(?:£|GBP)?\s?(\d[\d,]*(?:\.\d+)?)", l.split(":", 1)[1] if ":" in l else "")
        got = D(m[1]).normalize() if m else None
        if got != v: bad.append((ln, l, f"{label} must equal record value {v}"))
    hit = [(ln, l) for ln, l in blk if l.lower().lstrip("- ").startswith("wins by procedure")]
    if not hit: bad.append((b["start"], "wins by procedure", "line missing"))
    else:
        ln, l = hit[0]
        got = [int(x) for x in re.findall(r"\b(\d+)\b", l.split(":", 1)[1])]
        exp = [wb.get(k) for k in ("full", "calloff", "direct", "unknown")]
        if got != exp: bad.append((ln, l, f"wins by procedure must be {exp} (open, call-off, direct, not stated)"))
    return bad

def verify(briefs_path, data_path, quiet=False, drafts=False):
    text = Path(briefs_path).read_text(encoding="utf-8")
    data = json.loads(Path(data_path).read_text(encoding="utf-8"))
    recs = {a["rank"]: a for a in data["accounts"]}
    results = []
    want, got = list(range(1, min(3, len(recs)) + 1)), [b["rank"] for b in split_briefs(text)]
    if got != want or len(re.findall(r"(?m)^##\s", text)) != len(want):
        results.append(("headings", False, 0, [(1, str(got), f"need exactly one '## N. Company' section for each rank in {want}")]))
    for b in split_briefs(text):
        label = f'{b["rank"]}. {b["company"]}'
        src = None
        for _, ln in b["lines"]:
            m = re.match(r"Source data:\s*output/accounts\.json,\s*rank\s+(\d+)\s*$", ln.strip())
            if m: src = int(m[1]); break
        if src is None or src not in recs:
            results.append((label, False, 0, [(b["start"], "Source data line", "missing or rank not in data")]))
            continue
        n, bad = check_brief(b, recs[src], drafts)
        seen = {ln for ln, _, _ in bad}
        bad += [x for x in tie_facts(b, recs[src]) if x[0] not in seen]  # one reason per line is enough
        if drafts: bad += check_draft_format(b)
        else: bad += check_bidteam(b, recs[src])
        if recs[src]["company"].lower() != b["company"].lower():
            bad.append((b["start"], b["company"], f'heading differs from record company "{recs[src]["company"]}" (rank {src})'))
        results.append((label, not bad, n, bad))
    if not quiet:
        for label, ok, n, bad in results:
            if ok: print(f"PASS  {label} ({n} claims checked)")
            else:
                print(f"FAIL  {label}")
                for ln, claim, why in bad: print(f"      line {ln}: {claim!r} - {why}")
        f = sum(1 for r in results if not r[1])
        print(f"SUMMARY: {len(results)-f} passed, {f} failed, {len(results)} {'drafts' if drafts else 'briefs'}")
    return results

def tamper(src, dst):
    text = Path(src).read_text(encoding="utf-8")
    parts = re.split(r"(?m)^(?=## \d+\. )", text)
    idx = next(i for i, p in enumerate(parts) if p.startswith("## 1."))
    b1 = parts[idx]
    m = re.search(r"(?:GBP|£)\s?(\d[\d,]*(?:\.\d+)?)", b1)
    val = D(m[1]); rep = f"£{val/Decimal(10**6):.1f}m"
    b1 = b1[:m.start()] + rep + b1[m.end():]
    m = ISO.search(b1); dm = DMY.search(b1)
    if dm and (not m or dm.start() < m.start()):  # brief written as "2 December 2026": move it one day, same style
        d = dt.date(int(dm[3]), mnum(dm[2]), int(dm[1])) + dt.timedelta(days=1)
        rep_d = f"{d.day} {d.strftime('%B')} {d.year}"; m = dm
    else:
        d = dt.date(int(m[1]), int(m[2]), int(m[3])) + dt.timedelta(days=1); rep_d = d.isoformat()
    b1 = b1[:m.start()] + rep_d + b1[m.end():]
    parts[idx] = b1
    Path(dst).write_text("".join(parts), encoding="utf-8")
    print(f"tampered brief 1: £{val:,} -> {rep}; date {m[0]} -> {rep_d}")

def tamper_drafts(src, dst, factor=Decimal("1.5")):
    """Change one amount in draft 1 by far more than 5% (fallback: one ISO date +1 day)."""
    text = Path(src).read_text(encoding="utf-8")
    parts = re.split(r"(?m)^(?=## \d+\. )", text)
    idx = next(i for i, p in enumerate(parts) if p.startswith("## 1."))
    b1 = parts[idx]
    m = MONEY.search(b1)
    if m:
        body = D(m[1] or m[2]); txt = m[0]
        new = body * factor
        if re.search(r"[a-z]$", txt, re.I) and not txt.upper().endswith("GBP"):
            rep = txt[:(m.start(1) if m[1] else m.start(2)) - m.start()] + f"{new:.1f}" + re.search(r"[a-z]+$", txt, re.I)[0]
        else: rep = txt.replace(m[1] or m[2], f"{int(new):,}")
        what = f"{txt} -> {rep}"
    else:
        m = ISO.search(b1)
        d = dt.date(int(m[1]), int(m[2]), int(m[3])) + dt.timedelta(days=1)
        rep = d.isoformat(); what = f"date {m[0]} -> {rep}"
    parts[idx] = b1[:m.start()] + rep + b1[m.end():]
    Path(dst).write_text("".join(parts), encoding="utf-8")
    print(f"tampered draft 1: {what}")

def main():
    try: sys.stdout.reconfigure(encoding="utf-8")
    except Exception: pass
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--profile", default="autogenai", help="seller profile id: files come from output/ (autogenai) or output/<id>/")
    pre, _ = ap.parse_known_args(); od = HERE / "output" if pre.profile == "autogenai" else HERE / "output" / pre.profile
    ap.add_argument("--briefs", default=str(od / "briefs.md"))
    ap.add_argument("--data", default=str(od / "accounts.json"))
    ap.add_argument("--drafts", default=str(od / "outreach-drafts.md"))
    ap.add_argument("--tamper-demo", action="store_true")
    a = ap.parse_args()
    have_drafts = Path(a.drafts).exists()
    if a.tamper_demo:
        t = HERE / "output" / "briefs-tampered.md"
        tamper(a.briefs, t)
        print(f"\n== original: {a.briefs}"); r1 = verify(a.briefs, a.data)
        print(f"\n== tampered: {t}"); r2 = verify(t, a.data)
        print(f"\nOriginal: {'PASSED' if all(r[1] for r in r1) else 'FAILED'}. Tampered: {'PASSED' if all(r[1] for r in r2) else 'FAILED'}.")
        r3 = []
        if have_drafts:
            td = HERE / "output" / "outreach-drafts-tampered.md"
            # the wrong amount must not land, by chance, within 5% of another amount in the record
            for f in ("1.5", "2.7", "3.9", "6.3", "0.37", "0.21"):
                tamper_drafts(a.drafts, td, Decimal(f))
                if not all(r[1] for r in verify(td, a.data, quiet=True, drafts=True)): break
            print(f"\n== drafts original: {a.drafts}"); d1 = verify(a.drafts, a.data, drafts=True)
            print(f"\n== drafts tampered: {td}"); d2 = verify(td, a.data, drafts=True)
            print(f"\nDrafts original: {'PASSED' if all(r[1] for r in d1) else 'FAILED'}. Drafts tampered: {'PASSED' if all(r[1] for r in d2) else 'FAILED'}.")
            r3 = d1 + d2
        else: print(f"\nNote: no drafts file at {a.drafts}, draft tamper demo skipped.")
        sys.exit(1 if any(not r[1] for r in r1 + r2 + r3) else 0)
    r = verify(a.briefs, a.data)
    if have_drafts:
        print(f"\n== drafts: {a.drafts}"); r += verify(a.drafts, a.data, drafts=True)
    else: print(f"\nFAIL  no drafts file at {a.drafts}"); sys.exit(1)
    sys.exit(1 if any(not x[1] for x in r) else 0)

if __name__ == "__main__":
    main()
