"""Monthly update of markets.us_import_flows (US imports of critical-mineral products, Census Bureau). Called by monthly_refresh.py.

Asks the Census API for the month after the newest one loaded (one small request). If it is out, downloads the previous and the current year
again for every product, so the Census's own revisions come in too, checks everything and replaces those months in one transaction.

Usage: python update_us_imports.py                     -> only says whether a new month is out (writes nothing)
       python update_us_imports.py --run               -> update the database
       python update_us_imports.py --rehearse YYYY-MM  -> pretend YYYY-MM is the newest month loaded, do the whole update, then undo it
Refuses (exit 1, nothing changed) if the Census totals do not match, a unit changes, or older months lose over 10 % of their rows.
Which products may show an average value (value_use) is not changed here; re-grade by hand once a year when USGS publishes new prices.
"""
import datetime, json, os, sys, time, urllib.error, urllib.parse, urllib.request
from psycopg2.extras import execute_values
import census_trade_trial_20261231 as t
import census_trade_trial2_20261231 as t2
from load_us_imports_20261231 import ISO, UNIT
from load_gbase_grids_20261222 import connect

BY = "update_us_imports"
PROBE = "283691"  # lithium carbonate: imported every month


def newest_after(last):
    """Newest month published after `last` (YYYY-MM), or None."""
    y, m = map(int, last.split("-")); a = f"{y + m // 12}-{m % 12 + 1:02d}"; b = f"{datetime.date.today():%Y-%m}"
    if a > b: return None
    k = t.key(); url = t.API + "?" + urllib.parse.urlencode({**t.params(PROBE, a, b), "key": k})
    for n in range(3):
        try:
            with urllib.request.build_opener(t.NoRedirect).open(url, timeout=60) as r: body = r.read()
            if not body.strip(): return None  # 204: nothing published for those months
            rows = json.loads(body); i = rows[0].index("time"); return max(r[i] for r in rows[1:])
        except (OSError, ValueError) as e:
            msg = f"{type(e).__name__} {e}".replace(k, "***")
            if n == 2: sys.exit(f"Census API not usable now: {msg}")
            time.sleep(15)


def download(first_year, newest):
    t.CACHE = os.path.join(t.HERE, "data", "census_trade", f"{newest}_{datetime.date.today():%Y%m%d}")
    t.PERIODS = [(f"{y}-01", f"{y}-12" if y < int(newest[:4]) else newest) for y in range(first_year, int(newest[:4]) + 1)]
    t.MINERALS = [(p, p) for p in dict.fromkeys(x[1] for x in t2.T)]
    for n in range(3):
        try: t.fetch(); return
        except SystemExit as e:  # files already saved are kept; only the missing ones are asked for again
            if n == 2: raise
            print("retrying:", str(e)[:200]); time.sleep(30)


def main(argv):
    rehearse = argv[1] if argv[:1] == ["--rehearse"] and len(argv) == 2 else None
    if argv not in ([], ["--run"]) and not rehearse: sys.exit(__doc__)
    g, c = connect()
    try:
        c.execute("select to_char(max(month), 'YYYY-MM') from markets.us_import_flows"); last = rehearse or c.fetchone()[0]
        c.execute("select unnest(hs10_codes), product_id, product, unit from markets.us_import_products"); prod = {h: (i, n, u) for h, i, n, u in c.fetchall()}
        c.execute("select upper(country_name), iso3 from markets.trade_countries where iso3 is not null"); iso = {**dict(c.fetchall()), **ISO}
        g.rollback()  # no open transaction while downloading
        new = newest_after(last)
        if not new: print(f"no new month: {last} is the newest"); return
        print(f"new data out: {last} -> {new}")
        if not argv: print("would download and load it (--run)"); return
        y0 = int(new[:4]) - 1; download(y0, new)
        rows, bad, seen = [], [], set()
        owner = {h: x[1] for x in t2.T for h in x[2]}  # two downloads can overlap (8112 and 811221): take each code from its own file only
        for (p, _) in t.MINERALS:
            det, tot = t.parse([json.load(open(t.path(p, a), encoding="utf-8")) for a, _ in t.PERIODS]); bad += t.check_totals(det, tot)
            for d in det:
                h = d["I_COMMODITY"]
                if h not in prod or owner[h] != p: continue
                pid, name, unit = prod[h]; u, f = UNIT[d["UNIT_QY1"]]
                if u != unit: sys.exit(f"{name}: unit changed from {unit} to {u}; nothing changed")
                if d["time"][:4] == new[:4]: seen.add(pid)
                rows.append((pid, h, d["I_COMMODITY_SDESC"], d["time"] + "-01", d["CTY_CODE"], d["CTY_NAME"], iso.get(d["CTY_NAME"].upper()), d["val"], d["qty"] * f or None, BY))
        if bad: sys.exit(f"{len(bad)} product-months do not match the Census totals, e.g. {bad[0]}; nothing changed")
        gone = sorted({n for i, n, _ in prod.values() if i not in seen})
        # not a reason to stop: small products can miss January, but a code split or renumbered in January has to be added by hand
        if gone: print(f"CHECK: no {new[:4]} data for {', '.join(gone)} (no imports yet this year, or the product code changed)")
        c.execute("select count(*), coalesce(sum(value_usd), 0) from markets.us_import_flows where month >= %s and month <= %s", (f"{y0}-01-01", last + "-01")); n0, v0 = c.fetchone()
        old = [r for r in rows if r[3] <= last + "-01"]
        if len(old) < 0.9 * n0: sys.exit(f"older months would fall from {n0} to {len(old)} rows; nothing changed")
        c.execute("delete from markets.us_import_flows where month >= %s", (f"{y0}-01-01",))
        execute_values(c, "insert into markets.us_import_flows (product_id, hs10, hs10_description, month, census_country_code, country_name, country_iso3, value_usd, quantity, created_by) values %s", rows, page_size=5000)
        c.execute("update core.data_sources set dataset_name = regexp_replace(dataset_name, 'to \\d{4}-\\d{2}', 'to ' || %s) where source_system = 'US_CENSUS_IMPORTS'", (new,))
        noiso = sorted({r[5] for r in rows if not r[6]}); v1 = sum(r[7] for r in old)
        print(f"{len(rows)} rows for {y0}-01 to {new} ({len(rows) - len(old)} in new months); older months: rows {n0} -> {len(old)}, value changed by {100 * (v1 / float(v0) - 1) if v0 else 0:+.3f} %")
        if noiso: print("countries without an ISO code:", ", ".join(noiso))
        c.execute("select product, to_char(month,'YYYY-MM'), avg_import_value_usd_per_unit from markets.us_import_monthly where month > %s and value_use = 'price guide' and spike_month order by 1, 2", (last + "-01",))
        for r in c.fetchall(): print("check, unusual value:", *r)
        if rehearse: g.rollback(); print("REHEARSAL: everything undone")
        else: g.commit(); print("UPDATED")
    except BaseException: g.rollback(); raise
    finally: g.close()


if __name__ == "__main__": main(sys.argv[1:])
