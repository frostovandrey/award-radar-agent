"""Shared plumbing for every connector. Standard library only.

Contract for a connector module `connectors/<name>.py`:
  NAME = "<name>"; KEY = "<ENV_VAR>" (or None for CSV-only tools)
  fetch(sample=False, client=None, path=None) -> list of rows (dicts)
      sample=True  reads connectors/samples/SAMPLE-<name>.csv (or .json), never the network
      path=<csv>   reads a real export the user downloaded (CSV-only tools)
      client=Http  live API; only used when the key exists. Tests pass a fake transport.
  Account-level signal rows use the keys: company, ch_number, <signal fields>, source, as_of.
  main(argv) -> 0/1: `python -m connectors.<name> [--sample] [--csv file]` prints one result line,
      writes connectors/out/<name>.json (sample runs: connectors/out/sample/<name>.json).
Live calls happen only when the key is set and --sample is not given. Tests never call the network.
"""
import csv
import json
import os
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

HERE = Path(__file__).resolve().parent
DEMO = HERE.parent
if str(DEMO) not in sys.path:  # connectors import enrichment.py from the demo folder
    sys.path.insert(0, str(DEMO))
SAMPLES = HERE / "samples"
OUT = HERE / "out"
ENV_FILES = (HERE / ".env", DEMO / "crm" / ".env")


class ConnectorError(Exception):
    pass


def env(name, files=ENV_FILES):
    """Setting from the environment, else connectors/.env, else crm/.env. Never print it."""
    v = os.environ.get(name)
    if v:
        return v.strip()
    for f in files:
        try:
            for line in Path(f).read_text(encoding="utf-8").splitlines():
                line = line.strip()
                if not line or line.startswith("#") or "=" not in line:
                    continue
                k, _, val = line.partition("=")
                if k.strip() == name and val.strip().strip('"').strip("'"):
                    return val.strip().strip('"').strip("'")
        except OSError:
            continue
    return None


def read_csv(path):
    """Rows with lower-case, stripped header names. utf-8-sig handles Excel exports."""
    with open(path, newline="", encoding="utf-8-sig") as f:
        return [{(k or "").strip().lower(): (v or "").strip() for k, v in r.items()} for r in csv.DictReader(f)]


def sample_path(name):
    for ext in (".csv", ".json"):
        p = SAMPLES / ("SAMPLE-%s%s" % (name, ext))
        if p.exists():
            return p
    raise ConnectorError("no sample file for %s in %s" % (name, SAMPLES))


def load_sample(name):
    """Sample rows; every row is tagged source=SAMPLE so it can never pass for real data."""
    p = sample_path(name)
    rows = read_csv(p) if p.suffix == ".csv" else json.loads(p.read_text(encoding="utf-8"))
    for r in rows:
        r["source"] = "SAMPLE"
    return rows


def is_sample(rows):
    return any(str(r.get("source", "")).upper().startswith("SAMPLE") for r in rows)


def out_path(name, sample):
    return (OUT / "sample" if sample else OUT) / ("%s.json" % name)


def write_rows(name, rows, sample):
    """Write rows; sample rows only ever go to out/sample/. Returns the path."""
    sample = sample or is_sample(rows)
    p = out_path(name, sample)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps({"connector": name, "sample": sample, "rows": rows}, indent=2, ensure_ascii=False), encoding="utf-8")
    return p


def to_int(v, default=0):
    try:
        return int(float(str(v).replace(",", "").strip()))
    except (TypeError, ValueError):
        return default


class Http:
    """Tiny JSON client. transport(method, url, headers, body) -> (status, payload[, headers]) is injectable for tests."""

    def __init__(self, base, headers=None, secret=None, transport=None, sleep=time.sleep, delay=0.2, retries=3):
        self.base = base.rstrip("/")
        self.headers = dict(headers or {})
        self._secrets = [x for x in ([secret] if isinstance(secret, str) else (secret or [])) if x]  # all masked in errors
        self.transport = transport or self._urllib
        self.sleep, self.delay, self.retries = sleep, delay, retries
        self.calls = 0

    @staticmethod
    def _urllib(method, url, headers, body):
        data = json.dumps(body).encode() if body is not None else None
        req = urllib.request.Request(url, data=data, method=method, headers=headers)
        try:
            with urllib.request.urlopen(req, timeout=30) as r:
                raw = r.read()
                return r.status, (json.loads(raw) if raw else {}), dict(r.headers)
        except urllib.error.HTTPError as e:
            raw = e.read()
            try:
                return e.code, json.loads(raw), dict(e.headers)
            except ValueError:
                return e.code, {"message": raw[:200].decode("utf-8", "replace")}, dict(e.headers)

    def request(self, method, path, body=None, params=None, ok=(200, 201, 202, 204, 207)):
        url = path if path.startswith("http") else self.base + path
        if params:
            url += ("&" if "?" in url else "?") + urllib.parse.urlencode(params)
        h = {"Content-Type": "application/json", "Accept": "application/json", **self.headers}
        for attempt in range(self.retries):
            if self.delay:
                self.sleep(self.delay)
            self.calls += 1
            res = self.transport(method, url, h, body)
            status, payload = res[0], res[1]
            rh = res[2] if len(res) > 2 else {}
            if status in (429, 502, 503) and attempt < self.retries - 1:
                self.sleep(float(rh.get("Retry-After", 2)))
                continue
            break
        if status in ok:
            return payload
        msg = str(payload.get("message", payload) if isinstance(payload, dict) else payload)[:200]
        for sec in self._secrets:
            msg = msg.replace(sec, "***")
            url = url.replace(sec, "***")
        raise ConnectorError("%s %s -> HTTP %s %s" % (method, url.split("?")[0], status, msg))


def cli(name, fetch, argv, key=None, csv_ok=False):
    """Shared CLI: --sample, --csv <file>. Prints one line, writes out JSON. Returns exit code."""
    import argparse
    ap = argparse.ArgumentParser(prog="python -m connectors.%s" % name)
    ap.add_argument("--sample", action="store_true", help="use connectors/samples (no network)")
    if csv_ok:
        ap.add_argument("--csv", help="a real export file from the tool")
    a = ap.parse_args(argv)
    path = getattr(a, "csv", None)
    sample = a.sample or (not path and not (key and env(key)))
    try:
        rows = fetch(sample=sample, path=path)
    except ConnectorError as e:
        print("%s: FAIL %s" % (name, e))
        return 1
    p = write_rows(name, rows, sample)
    print("%s: %s %d rows -> %s" % (name, "SAMPLE" if sample else "LIVE", len(rows), p.relative_to(DEMO).as_posix()))
    return 0
