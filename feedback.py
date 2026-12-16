"""Feedback loop (blueprint section 6): refit seat price, bids per writer and signal weights from CRM outcomes.
Standard library only. NEVER writes scoring.md: it writes a proposed diff and a report for a reviewed commit.
  python feedback.py --sample                 outcomes from connectors/samples/SAMPLE-outcomes.csv
  python feedback.py [--outcomes file.csv]    default: connectors/out/outcomes.json (key "rows")
  python feedback.py ... --draw-holdout [--seed N]   draw the 20% holdout per band from accounts.json
"""
import argparse, csv, datetime, difflib, json, math, os, random, re, statistics, sys

import seller_profile as SP

HERE = os.path.dirname(os.path.abspath(__file__))
SAMPLE_CSV = os.path.join(HERE, "connectors", "samples", "SAMPLE-outcomes.csv")
DEFAULT_JSON = os.path.join(HERE, "connectors", "out", "outcomes.json")
FEATURES = ["fit", "timing", "size", "site_visits_30d", "intent_surge", "hiring_bid_roles_90d"]
SIGNAL_KEYS = {"site_visits_30d": "sig_w_visits", "intent_surge": "sig_w_intent", "hiring_bid_roles_90d": "sig_w_hiring"}
ITERS, LR, L2 = 2000, 0.1, 0.1
MIN_CLOSED_DEFAULT = 30
HOLDOUT_SHARE, HOLDOUT_DAYS, MAX_RANK = 0.2, 90, 30


def num(v):
    try:
        return None if v is None or str(v).strip() == "" else float(v)
    except ValueError:
        return None


def load_rows(path):
    if path.lower().endswith(".json"):
        with open(path, encoding="utf-8") as f:
            return json.load(f)["rows"]
    with open(path, encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


def is_holdout(r):
    return str(r.get("holdout", "")).strip().lower() in ("1", "true", "yes")


def split_rows(rows):
    """(closed non-holdout rows used for weights, closed holdout rows, all rows)."""
    closed = [r for r in rows if str(r.get("outcome", "")).strip().lower() in ("won", "lost")]
    return [r for r in closed if not is_holdout(r)], [r for r in closed if is_holdout(r)]


def med(xs):
    return statistics.median(xs) if xs else None


def seat_price(fit_rows):
    xs = [num(r["amount_gbp"]) / num(r["seats_sold"]) for r in fit_rows
          if r["outcome"] == "won" and (num(r.get("seats_sold")) or 0) > 0 and num(r.get("amount_gbp")) is not None]
    return med(xs)


def bids_per_writer(rows):
    xs = [num(r["est_bids"]) / num(r["bid_team_headcount"]) for r in rows
          if (num(r.get("bid_team_headcount")) or 0) > 0 and num(r.get("est_bids")) is not None]
    return med(xs)


def estimate_error(rows):
    by = {}
    for r in rows:
        h, w = num(r.get("bid_team_headcount")), num(r.get("writers_est_model"))
        if h and h > 0 and w and w > 0:
            by.setdefault(r.get("band") or "?", []).append(h / w)
    return {b: (med(v), len(v)) for b, v in sorted(by.items())}


def logistic(fit_rows):
    """Standardised logistic regression, batch gradient descent, L2 on weights, fixed iterations. -> {feature: coef}."""
    n = len(fit_rows)
    X = [[num(r.get(f)) or 0.0 for f in FEATURES] for r in fit_rows]
    y = [1.0 if r["outcome"] == "won" else 0.0 for r in fit_rows]
    k = len(FEATURES)
    mu = [sum(x[j] for x in X) / n for j in range(k)]
    sd = [math.sqrt(sum((x[j] - mu[j]) ** 2 for x in X) / n) or 1.0 for j in range(k)]
    Z = [[(x[j] - mu[j]) / sd[j] for j in range(k)] for x in X]
    w, b = [0.0] * k, 0.0
    for _ in range(ITERS):
        gw, gb = [L2 * wj for wj in w], 0.0
        for z, t in zip(Z, y):
            s = b + sum(wj * zj for wj, zj in zip(w, z))
            p = 1 / (1 + math.exp(-max(-30, min(30, s))))
            e = (p - t) / n
            gb += e
            for j in range(k):
                gw[j] += e * z[j]
        w = [wj - LR * g for wj, g in zip(w, gw)]
        b -= LR * gb
    return dict(zip(FEATURES, w))


def holdout_lift(closed_fit, closed_hold, rows):
    def stats(group_closed, group_all):
        n = len(group_closed)
        won = sum(1 for r in group_closed if r["outcome"] == "won")
        meet = sum(num(r.get("meetings")) or 0 for r in group_all)
        return {"closed": n, "won": won, "win_rate": won / n if n else None,
                "accounts": len(group_all), "meetings_per_account": meet / len(group_all) if group_all else None}
    return (stats(closed_fit, [r for r in rows if not is_holdout(r)]),
            stats(closed_hold, [r for r in rows if is_holdout(r)]))


def round_to(x, step):
    return round(x / step) * step


def read_scoring_lines(path):
    with open(path, encoding="utf-8", newline="") as f:
        return re.findall(r"[^\n]*\n|[^\n]+", f.read())


def scoring_value(lines, key, default=None):
    for ln in lines:
        m = re.match(r"\s*-\s*" + re.escape(key) + r"\s*:\s*(-?[\d.]+)\s*(?:\||$)", ln)
        if m:
            return float(m.group(1))
    return default


def propose(lines, res):
    """{key: new value} by the documented rules; only keys present in scoring.md."""
    new = {}
    if res["seat_price"] is not None:
        new["bt_price_per_seat"] = int(round_to(res["seat_price"], 100))
    if res["bids_per_writer"] is not None:
        new["bt_bids_per_writer"] = round(res["bids_per_writer"], 1)
    for feat, key in SIGNAL_KEYS.items():
        cur = scoring_value(lines, key)
        if cur is None or feat not in res["coefs"]:
            continue
        factor = max(0.5, min(2.0, 1 + res["coefs"][feat]))
        new[key] = round_to(cur * factor, 0.5)
    return {k: v for k, v in new.items() if scoring_value(lines, k) is not None}


def fmt(v):
    return str(int(v)) if float(v) == int(v) else str(v)


def apply_proposal(lines, new):
    out = []
    for ln in lines:
        m = re.match(r"(\s*-\s*)([A-Za-z0-9_]+)(\s*:\s*)(-?[\d.]+)(.*)", ln, re.S)
        if m and m.group(2) in new:
            ln = m.group(1) + m.group(2) + m.group(3) + fmt(new[m.group(2)]) + m.group(5)
        out.append(ln)
    return out


def analyse(rows, min_closed):
    fit_rows, hold_rows = split_rows(rows)
    res = {"closed_fit": len(fit_rows), "closed_holdout": len(hold_rows), "min_closed": min_closed,
           "enough": len(fit_rows) >= min_closed}
    res["lift"] = holdout_lift(fit_rows, hold_rows, rows)
    res["error"] = estimate_error(rows)
    res["seat_price"] = res["bids_per_writer"] = None
    res["coefs"] = {}
    if res["enough"]:
        res["seat_price"] = seat_price(fit_rows)
        res["bids_per_writer"] = bids_per_writer([r for r in rows if not is_holdout(r)])
        res["coefs"] = logistic(fit_rows)
    return res


def pct(x):
    return "n/a" if x is None else f"{x * 100:.0f}%"


def lines_summary(res, proposal, cur):
    L = [f"closed rows used for fit: {res['closed_fit']} (holdout closed rows excluded: {res['closed_holdout']}, minimum {res['min_closed']})"]
    if not res["enough"]:
        L.append(f"not enough outcomes: {res['closed_fit']} closed < {res['min_closed']}; no proposal")
    else:
        sp_, bw = res['seat_price'], res['bids_per_writer']
        L.append("seat price: " + ("no won deal with seats" if sp_ is None else f"GBP {sp_:.0f}") + f" (now {cur.get('bt_price_per_seat')}) -> proposed {proposal.get('bt_price_per_seat', 'unchanged')}")
        L.append("bids per writer: " + ("no accounts with a real headcount" if bw is None else f"{bw:.2f}") + f" (now {cur.get('bt_bids_per_writer')}) -> proposed {proposal.get('bt_bids_per_writer', 'unchanged')}")
        for f in FEATURES:
            k = SIGNAL_KEYS.get(f)
            extra = f" -> {k} {cur.get(k)} to {proposal.get(k)}" if k and k in proposal else ""
            L.append(f"coef {f}: {res['coefs'][f]:+.3f}{extra}")
    for b, (m, n) in res["error"].items():
        L.append(f"estimate error {b}: median headcount/model {m:.2f} (n={n})")
    t, h = res["lift"]
    L.append(f"holdout lift win rate: treated {pct(t['win_rate'])} (n={t['closed']}) vs holdout {pct(h['win_rate'])} (n={h['closed']})")
    mt = "n/a" if t["meetings_per_account"] is None else f"{t['meetings_per_account']:.2f}"
    mh = "n/a" if h["meetings_per_account"] is None else f"{h['meetings_per_account']:.2f}"
    L.append(f"holdout lift meetings per account: treated {mt} (n={t['accounts']}) vs holdout {mh} (n={h['accounts']})")
    return L


def run_refit(args, out):
    path = SAMPLE_CSV if args.sample else (args.outcomes or DEFAULT_JSON)
    if not os.path.exists(path):
        raise SystemExit(f"no outcomes file: {path}")
    rows = load_rows(path)
    sp = SP.path("scoring.md")
    lines = read_scoring_lines(sp)
    min_closed = int(scoring_value(lines, "fb_min_closed", MIN_CLOSED_DEFAULT))
    res = analyse(rows, min_closed)
    proposal = propose(lines, res) if res["enough"] else {}
    cur = {k: scoring_value(lines, k) for k in ["bt_price_per_seat", "bt_bids_per_writer"] + list(SIGNAL_KEYS.values())}
    summary = lines_summary(res, proposal, cur)
    if SP.size_basis() == "bids" and res["enough"]:  # deal = bids a year x share outsourced x price per bid: refit the bid price, not a seat price
        proposal.pop("bt_price_per_seat", None)
        share = scoring_value(lines, "bt_outsourced_share", 0.5) or 0.5
        vals = [float(r["amount_gbp"]) / (float(r["est_bids"]) * share) for r in rows
                if r.get("outcome") == "won" and not is_holdout(r) and r.get("amount_gbp") not in ("", None) and float(r.get("est_bids") or 0) > 0]
        ppb, now = (statistics.median(vals) if vals else None), scoring_value(lines, "bt_price_per_bid")
        if ppb is not None and now is not None:
            proposal["bt_price_per_bid"] = int(round_to(ppb, 50))
        summary = [l for l in summary if not l.startswith("seat price")]
        summary.insert(1, "price per bid: " + ("no won deal with bids" if ppb is None else f"GBP {ppb:.0f}") + f" (now {now}) -> proposed {proposal.get('bt_price_per_bid', 'unchanged')}")
    fdir = os.path.join(out, "feedback")
    os.makedirs(fdir, exist_ok=True)
    diff_path = os.path.join(fdir, "scoring-proposed.diff")
    rel = os.path.relpath(sp, HERE).replace(os.sep, "/")
    diff = "".join(difflib.unified_diff(lines, apply_proposal(lines, proposal), "a/" + rel, "b/" + rel)) if proposal else ""
    with open(diff_path, "w", encoding="utf-8", newline="") as f:
        f.write(diff)
    rep = ["# Feedback report", "", f"Profile: {SP.profile_id()}. Input: {os.path.basename(path)}. Run: {datetime.date.today()}.", ""]
    rep += ["- " + s for s in summary]
    rep += ["", "Proposed diff: `scoring-proposed.diff`. This run never edits scoring.md; apply it as a reviewed commit." if proposal
            else "No proposal written (empty diff)."]
    with open(os.path.join(fdir, "feedback-report.md"), "w", encoding="utf-8") as f:
        f.write("\n".join(rep) + "\n")
    for s in summary:
        print(s)
    print("PASS" if res["enough"] else "not enough outcomes")
    return res


def draw_holdout(accounts, seed, today=None):
    today = today or datetime.date.today()
    pool = sorted((a for a in accounts if 1 <= int(a.get("rank") or 10 ** 6) <= MAX_RANK), key=lambda a: int(a["rank"]))
    bands = {}
    for a in pool:
        bands.setdefault(a.get("band") or "?", []).append(a)
    rng = random.Random(seed)
    chosen = []
    for b in sorted(bands):
        grp = bands[b]
        k = round(HOLDOUT_SHARE * len(grp))
        if len(grp) >= 3:
            k = max(1, k)
        for a in rng.sample(grp, min(k, len(grp))):
            chosen.append({"company": a["company"], "ch_number": a.get("ch_number", ""), "band": b, "rank": int(a["rank"])})
    chosen.sort(key=lambda c: c["rank"])
    return {"as_of": today.isoformat(), "until": (today + datetime.timedelta(days=HOLDOUT_DAYS)).isoformat(),
            "seed": seed, "companies": chosen}


def run_holdout(args, out):
    p = os.path.join(out, "accounts.json")
    if not os.path.exists(p):
        raise SystemExit(f"no accounts file: {p}")
    with open(p, encoding="utf-8") as f:
        accounts = json.load(f)["accounts"]
    fdir = os.path.join(out, "feedback")
    os.makedirs(fdir, exist_ok=True)
    hp = os.path.join(fdir, "holdout.json")
    if os.path.exists(hp) and not getattr(args, "redraw", False):  # a draw holds for 90 days: keep it until it expires
        with open(hp, encoding="utf-8") as f:
            old = json.load(f)
        if old.get("until", "") > datetime.date.today().isoformat():
            print(f"holdout: kept {len(old['companies'])} accounts drawn {old['as_of']} until {old['until']} (use --redraw to replace)")
            print("PASS")
            return
    data = draw_holdout(accounts, args.seed)
    with open(hp, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2, ensure_ascii=False)
    by = {}
    for c in data["companies"]:
        by[c["band"]] = by.get(c["band"], 0) + 1
    print(f"holdout: {len(data['companies'])} accounts drawn (seed {args.seed}), until {data['until']}: " +
          ", ".join(f"{b} {n}" for b, n in sorted(by.items())))
    print("PASS")


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--sample", action="store_true")
    ap.add_argument("--outcomes")
    ap.add_argument("--profile", default="autogenai")
    ap.add_argument("--draw-holdout", action="store_true")
    ap.add_argument("--redraw", action="store_true", help="with --draw-holdout: replace a holdout that has not expired")
    ap.add_argument("--seed", type=int, default=1)
    args = ap.parse_args(argv)
    SP.set_profile(args.profile)
    out = os.path.join(SP.out_dir(), "sample-enriched") if args.sample else SP.out_dir()
    if args.draw_holdout:
        run_holdout(args, out)
    else:
        run_refit(args, out)


if __name__ == "__main__":
    main()
