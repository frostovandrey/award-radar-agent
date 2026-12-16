"""Build app/index.html: inject data from ../output and ../*.md into template.html. Stdlib only."""
import json, re, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
DEMO = ROOT.parent


def read(p):
    return (DEMO / p).read_text(encoding="utf-8") if (DEMO / p).exists() else ""


def sections(md):
    """Split '## N. Company' sections -> {company: text}."""
    out = {}
    parts = re.split(r"^## \d+\.\s+", md, flags=re.M)[1:]
    for p in parts:
        name, _, body = p.partition("\n")
        out[name.strip()] = body.strip()
    return out


def assumptions(md):
    a = {}
    for m in re.finditer(r"^- (bt_[a-z_]+): ([0-9.]+) \| (.*)$", md, flags=re.M):
        a[m.group(1)] = {"value": float(m.group(2)), "note": m.group(3)}
    return a


def scoring(md):
    """All '- key: value | note' lines of scoring.md, with their '## ' section."""
    out, sec = [], ""
    for ln in md.splitlines():
        if ln.startswith("## "):
            sec = re.sub(r"\s*\(.*", "", ln[3:]).strip()
            continue
        m = re.match(r"^- ([a-z_0-9]+): ([0-9.]+) \| (.*)$", ln)
        if m:
            out.append({"section": sec, "key": m.group(1), "value": float(m.group(2)), "note": m.group(3)})
    return out


def count_lines(p):
    return len(re.findall(r"^- ", read(p), flags=re.M))


def profile_keys(md):
    """'- key: value | note' lines of profile.md -> {key: value}."""
    return {m.group(1): m.group(2).strip() for m in re.finditer(r"^- ([a-z_]+): ([^|\n]+)\|", md, flags=re.M)}


PROFILES = [("autogenai", "output"), ("bid-consultancy", "output/bid-consultancy")]


def build(pid, out):
    data = json.loads(read(f"{out}/accounts.json"))
    for a in data["accounts"]:  # keep payload lean: drop the large notices list but keep signal notice
        a["signal_notice_url"] = next((n["url"] for n in a.get("notices", []) if n["id"] == a.get("signal_notice")), "")
        a["notices"] = [{k: n.get(k) for k in ("id", "url", "source", "buyer", "title", "value", "date", "end_date")} for n in a.get("notices", [])[:8]]
    sc = read(f"profiles/{pid}/scoring.md")
    return {
        "id": pid,
        "profile": profile_keys(read(f"profiles/{pid}/profile.md")),
        "meta": {k: v for k, v in data["meta"].items() if k not in ("customers_excluded", "rels", "rows")},
        "excluded_count": data["meta"].get("customers_excluded", {}).get("count"),
        "accounts": data["accounts"],
        "briefs": sections(read(f"{out}/briefs.md")),
        "drafts": sections(read(f"{out}/outreach-drafts.md")),
        "assumptions": assumptions(sc),
        "scoring": scoring(sc),
        "rels": data["meta"].get("rels", {}),
        "rows": data["meta"].get("rows", {}),
        "customer_patterns": count_lines(f"profiles/{pid}/customers.md"),
    }


def main():
    payload = {"profiles": {pid: build(pid, out) for pid, out in PROFILES if (DEMO / out / "accounts.json").exists()}}
    rs = DEMO / "connectors" / "out" / "sample" / "run-summary.json"  # SAMPLE pipeline run (run_all.py) for the Blueprint tab
    payload["sample_run"] = json.loads(rs.read_text(encoding="utf-8")) if rs.exists() else None
    tpl = (ROOT / "template.html").read_text(encoding="utf-8")
    js = json.dumps(payload, ensure_ascii=False).replace("</", "<\\/")
    if "/*__DATA__*/null" not in tpl:
        sys.exit("template.html is missing the /*__DATA__*/null placeholder")
    (ROOT / "index.html").write_text(tpl.replace("/*__DATA__*/null", js), encoding="utf-8")
    print("built index.html: " + "; ".join(f"{k} {len(v['accounts'])} accounts, {len(v['briefs'])} briefs, {len(v['drafts'])} drafts" for k, v in payload["profiles"].items()))


main()
