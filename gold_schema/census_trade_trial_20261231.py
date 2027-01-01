"""TRIAL (nothing is loaded): monthly US imports of four minerals from the Census Bureau trade API, turned into average import values
and compared with the USGS annual prices already in markets.prices.

Usage: python census_trade_trial_20261231.py             -> show what would be asked for (no network, no database)
       python census_trade_trial_20261231.py --selftest  -> check the arithmetic on made-up rows (no network, no database)
       python census_trade_trial_20261231.py --fetch     -> download (cached, 1 request per mineral and year), then report
       python census_trade_trial_20261231.py --report    -> report again from the cached files

Key: CENSUS_API_KEY in lithosurfer-work/.env (free, https://api.census.gov/data/key_signup.html). Only that line is read, it is sent only to
api.census.gov, and it is never printed or saved. This product uses the Census Bureau Data API but is not endorsed or certified by the
Census Bureau. Do not use the figures to identify a business.

Average import value = customs value of imports for consumption / quantity. It excludes freight and insurance, and is NOT a market price.
"""
import csv, json, os, re, statistics, sys, urllib.error, urllib.parse, urllib.request
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor

HERE = os.path.dirname(os.path.abspath(__file__))
CACHE = os.path.join(HERE, "data", "census_trade_trial_20261231")
API = "https://api.census.gov/data/timeseries/intltrade/imports/hs"
FIELDS = "I_COMMODITY,I_COMMODITY_SDESC,CTY_CODE,CTY_NAME,SUMMARY_LVL,CON_VAL_MO,CON_QY1_MO,UNIT_QY1"
PERIODS = [("2024-01", "2024-12"), ("2025-01", "2025-12"), ("2026-01", "2026-10")]
LB = 2204.62262
# name, HS6, tariff-line text to compare with USGS (None = all lines), price series_id, factor to $/t
MINERALS = [
    ("Lithium carbonate", "283691", None, 136, 1),
    ("Antimony metal", "811010", None, 72, LB),
    ("Natural graphite, crystalline flake", "250410", r"crystalline flake", 119, 1),
    ("Vanadium pentoxide", "282530", r"pentoxide", 225, LB),
]
KG = {"KG": 1.0, "T": 1000.0, "TON": 1000.0, "GM": 0.001, "G": 0.001}  # any other unit is reported, never guessed
SMALL = 0.10  # a month under 10 % of the median month's quantity is flagged


def key():
    try:
        with open(os.path.join(HERE, "..", ".env"), encoding="utf-8") as f:
            for l in f:
                if l.strip().startswith("CENSUS_API_KEY="):
                    v = l.split("=", 1)[1].strip().strip("\"'")
                    if v: return v
    except FileNotFoundError: pass
    sys.exit("CENSUS_API_KEY is not set in lithosurfer-work/.env")


def params(hs6, a, b):
    return {"get": FIELDS, "time": f"from {a} to {b}", "COMM_LVL": "HS10", "I_COMMODITY": hs6 + "*"}


def path(hs6, a): return os.path.join(CACHE, f"{hs6}_{a[:4]}.json")


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *a, **k): return None  # so the key can never follow a redirect to another address


def fetch():
    k = key(); os.makedirs(CACHE, exist_ok=True); op = urllib.request.build_opener(NoRedirect)
    def one(job):
        name, hs6, a, b = job; p = path(hs6, a)
        url = API + "?" + urllib.parse.urlencode({**params(hs6, a, b), "key": k})
        try:
            with op.open(url, timeout=60) as r: body = r.read()
            if not body.strip(): return f"{name} {a[:4]}: empty answer"
            rows = json.loads(body)
        except urllib.error.HTTPError as e:
            return f"{name} {a[:4]}: HTTP {e.code}{' (Census server unavailable, try later)' if e.code == 503 else ' ' + e.read()[:300].decode('utf-8', 'replace')}"
        except ValueError: return f"{name} {a[:4]}: answer is not JSON (a rejected key gives a web page)"
        except OSError as e: return f"{name} {a[:4]}: {type(e).__name__} {e}"
        with open(p, "w", encoding="utf-8") as f: json.dump(rows, f)
        print(f"{name} {a[:4]}: {len(rows) - 1} rows")
    jobs = [(m[0], m[1], a, b) for m in MINERALS for a, b in PERIODS if not os.path.exists(path(m[1], a))]
    with ThreadPoolExecutor(3) as ex: errs = [e for e in ex.map(one, jobs) if e]
    if errs: sys.exit("\n".join(errs).replace(k, "***"))


def parse(tables):
    """Country rows only. The API's own all-country row is kept apart as a check."""
    det, tot = [], {}
    for t in tables:
        h = {}
        for i, n in enumerate(t[0]): h.setdefault(n, i)  # filter columns come back a second time
        for r in t[1:]:
            d = {n: r[i] for n, i in h.items()}
            d["val"], d["qty"] = float(d["CON_VAL_MO"] or 0), float(d["CON_QY1_MO"] or 0)
            if d["CTY_CODE"] == "-": tot[(d["I_COMMODITY"], d["time"])] = d["val"]
            elif d["SUMMARY_LVL"] == "DET" and (d["val"] or d["qty"]): det.append(d)
    return det, tot


def check_totals(det, tot):
    s = defaultdict(float)
    for d in det: s[(d["I_COMMODITY"], d["time"])] += d["val"]
    return [(k, s[k], v) for k, v in tot.items() if abs(s[k] - v) > 1]


def monthly(det, pat):
    m, odd = defaultdict(lambda: [0.0, 0.0, set()]), defaultdict(float)
    for d in det:
        if pat and not re.search(pat, d["I_COMMODITY_SDESC"] or "", re.I): continue
        u = (d["UNIT_QY1"] or "").strip().upper()
        if u not in KG or not d["qty"]: odd[u if u not in KG else "no quantity"] += d["val"]; continue
        x = m[d["time"]]; x[0] += d["val"]; x[1] += d["qty"] * KG[u] / 1000; x[2].add(d["CTY_NAME"])
    if not m: return [], odd
    med = statistics.median(x[1] for x in m.values())
    return [{"month": t, "value_usd": v, "tonnes": q, "usd_per_t": v / q, "countries": len(c), "small": q < SMALL * med}
            for t, (v, q, c) in sorted(m.items())], odd


def yearly(ms):
    y = defaultdict(lambda: [0.0, 0.0, 0])
    for r in ms: x = y[r["month"][:4]]; x[0] += r["value_usd"]; x[1] += r["tonnes"]; x[2] += 1
    return {k: (v / q, q, n) for k, (v, q, n) in y.items()}


def usgs():
    from load_gbase_grids_20261222 import connect
    g, c = connect()
    try:
        c.execute("select series_id, extract(year from period_start)::int, value, is_estimate from markets.prices where series_id = any(%s)", ([m[3] for m in MINERALS],))
        return {(s, str(y)): (float(v), e) for s, y, v, e in c.fetchall() if v is not None}
    finally: g.rollback(); g.close()


def report():
    need = [path(m[1], a) for m in MINERALS for a, _ in PERIODS]
    miss = [p for p in need if not os.path.exists(p)]
    if miss: sys.exit(f"{len(miss)} of {len(need)} files are not downloaded yet; run --fetch first")
    ref, out = usgs(), []
    for name, hs6, pat, sid, f in MINERALS:
        det, tot = parse([json.load(open(path(hs6, a), encoding="utf-8")) for a, _ in PERIODS])
        print(f"\n== {name} (HS {hs6})")
        lines = defaultdict(lambda: [0.0, set()])
        for d in det: x = lines[(d["I_COMMODITY"], d["I_COMMODITY_SDESC"])]; x[0] += d["val"]; x[1].add(d["UNIT_QY1"])
        for (code, desc), (v, u) in sorted(lines.items()):
            print(f"  line {code} {desc} | ${v:,.0f} | unit {'/'.join(map(str, u))}{'' if not pat or re.search(pat, desc or '', re.I) else ' | not compared'}")
        bad = check_totals(det, tot)
        print(f"  country rows against the all-country row: {len(tot) - len(bad)} of {len(tot)} agree" + (f", first difference {bad[0]}" if bad else ""))
        ms, odd = monthly(det, pat)
        for u, v in odd.items(): print(f"  LEFT OUT ${v:,.0f}: unit or quantity '{u}'")
        if not ms: print("  no usable months: check the tariff-line text and units above"); continue
        for y, (p, q, n) in sorted(yearly(ms).items()):
            r = ref.get((sid, y)); cmp = "no USGS price yet"
            if r: cmp = f"USGS ${r[0] * f:,.0f}/t{' (estimate)' if r[1] else ''}, ours is {100 * (p / (r[0] * f) - 1):+.0f} %"
            print(f"  {y} ({n} months): ${p:,.0f}/t on {q:,.0f} t | {cmp}")
        jumps = [abs(b["usd_per_t"] / a["usd_per_t"] - 1) for a, b in zip(ms, ms[1:])]
        print(f"  months {ms[0]['month']} to {ms[-1]['month']}: {len(ms)}, small-quantity months {sum(r['small'] for r in ms)}, typical month-to-month change {100 * statistics.median(jumps) if jumps else 0:.0f} %")
        out += [{"mineral": name, "hs6": hs6, **r} for r in ms]
    if out:
        p = os.path.join(CACHE, "monthly_average_import_values.csv")
        with open(p, "w", newline="", encoding="utf-8") as fh:
            w = csv.DictWriter(fh, fieldnames=list(out[0])); w.writeheader(); w.writerows(out)
        print(f"\nMonthly figures: {p}\nNothing was loaded into the database.")


def selftest():
    h = FIELDS.split(",") + ["time", "COMM_LVL", "I_COMMODITY"]
    def r(desc, code, cty, lvl, v, q, u, t): return ["X1", desc, code, cty, lvl, str(v), q if q is None else str(q), u, t, "HS10", "X1"]
    t = [h, r("FLAKE", "1", "A", "DET", 1000, 500, "KG", "2024-01"), r("FLAKE", "2", "B", "DET", 3000, 1.5, "T", "2024-01"),
         r("FLAKE", "-", "TOTAL", "DET", 4000, 0, "KG", "2024-01"), r("FLAKE", "0003", "OECD", "CGP", 4000, 2000, "KG", "2024-01"),
         r("FLAKE", "1", "A", "DET", 90, 30, "KG", "2024-02"), r("FLAKE", "1", "A", "DET", 6000, 2000, "KG", "2024-03"),
         r("OTHER", "1", "A", "DET", 777, 1, "KG", "2024-01"), r("FLAKE", "1", "A", "DET", 50, 5, "NO", "2024-03"), r("FLAKE", "1", "A", "DET", 60, None, "KG", "2024-03")]
    det, tot = parse([t]); ms, odd = monthly(det, "flake")
    assert [round(m["usd_per_t"]) for m in ms] == [2000, 3000, 3000], ms     # 4000 $ / 2 t; totals and country groups not counted twice
    assert [m["small"] for m in ms] == [False, True, False] and ms[0]["countries"] == 2
    assert dict(odd) == {"NO": 50, "no quantity": 60}
    p, q, n = yearly(ms)["2024"]; assert abs(p - 10090 / 4.03) < 1e-6 and n == 3    # weighted by quantity, not a mean of months
    assert check_totals(det, tot) == [(("X1", "2024-01"), 4777.0, 4000.0)]    # the check does catch a difference
    assert monthly([], None)[0] == []
    print("selftest passed")


if __name__ == "__main__":
    a = sys.argv[1:]
    if a == ["--selftest"]: selftest()
    elif a == ["--fetch"]: fetch(); report()
    elif a == ["--report"]: report()
    elif not a:
        for n, hs6, *_ in MINERALS:
            for x, y in PERIODS: print(n, "|", API + "?" + urllib.parse.urlencode(params(hs6, x, y), safe="*,"))
        print(f"{len(MINERALS) * len(PERIODS)} requests; add --fetch to download")
    else: sys.exit(__doc__)
