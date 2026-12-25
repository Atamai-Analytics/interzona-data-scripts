"""Adds the year 2020 to markets.mcs_us_statistics from the USGS Mineral Commodity Summaries 2025 data release (25 Dec 2026).

The table holds the 2026 edition (2021-2025). The 2025 edition covers 2020-2024; only its 2020 column is used, because USGS revised many 2021-2024 figures.
A 2025 column joins a 2026 series only when at least two of the three shared years 2021-2023 agree (same text, or within 3%), so that a series whose
definition or source changed (aluminum and nickel consumption and reliance, molybdenum concentrate exports, lithium price now in real dollars ...) does not
get a false jump between 2020 and 2021. data/mcs2025_us_2020_map.csv lists all 951 columns: 886 loaded, 65 left out.
Column names in the USGS files are not reliable (lead, indium, thorium have shifted or broken headings), so pairing was by value, not name.
  python -X utf8 load_mcs2025_us_2020.py --dry | (none) | --undo
"""
import csv, io, os, sys, zipfile
from psycopg2.extras import execute_values
from load_gbase_grids_20261222 import connect
from load_mcs_us_20261223 import parse
sys.stdout.reconfigure(encoding="utf-8")
HERE = os.path.dirname(os.path.abspath(__file__)); TAG = "mcs2025_us_2020_20261225"; SRC = "USGS_MCS_2025_US"; ED = "MCS 2025"
ZIP = "D:/CriticalMineralsDB/USA/DATA_GOV/Salient_Commodity_Data_Release_Grouped.zip"
OLD = "(all commodities, 2021-2025; 2025 is a USGS estimate)"
NEW = "(all commodities, 2021-2025; 2025 is a USGS estimate) plus the year 2020 from the 2025 edition where the series is comparable (column edition); series with no 2020 row were redefined or revised, or are new"


def clean(v):
    v = v.replace("\xa0", " ").replace("−", "-").strip()
    if v.lower().startswith("less than"): return "s", None, "less_than_half_unit"
    if v in ("0", "0.0"): return "—", 0, "zero"
    if v.startswith("-"): return v, float(v), "number"
    num, kind = parse(v)
    if kind == "number" and "." not in v: v = f"{int(num):,}"
    return v, num, kind


def main():
    con, c = connect(); c.execute("SET lock_timeout='15s'")
    if "--undo" in sys.argv:
        c.execute("DELETE FROM markets.mcs_us_statistics WHERE created_by=%s", (TAG,)); print("rows removed", c.rowcount)
        c.execute("ALTER TABLE markets.mcs_us_statistics DROP COLUMN IF EXISTS edition"); c.execute("DELETE FROM core.data_sources WHERE source_system=%s", (SRC,))
        c.execute("SELECT obj_description('markets.mcs_us_statistics'::regclass)"); c.execute("COMMENT ON TABLE markets.mcs_us_statistics IS %s", (c.fetchone()[0].replace(NEW, OLD),))
        con.commit(); print("UNDONE"); return
    c.execute("SELECT count(*) FROM markets.mcs_us_statistics WHERE data_year=2020"); assert c.fetchone()[0] == 0, "2020 already loaded"
    c.execute("SELECT DISTINCT ON (chapter,commodity,statistic,detail,unit) chapter,commodity,statistic,coalesce(detail,''),coalesce(unit,''),is_critical FROM markets.mcs_us_statistics")
    crit = {r[:5]: r[5] for r in c.fetchall()}
    z = zipfile.ZipFile(ZIP); files = {}
    for n in z.namelist():
        if n.endswith(".csv"):
            r = list(csv.reader(io.StringIO(z.read(n).decode("utf-8-sig", "replace")))); files[n.split("/")[-1]] = next(x for x in r[1:] if x[2].strip() == "2020")
    rows, seen, i = [], set(), 100000
    for m in csv.DictReader(open(f"{HERE}/data/mcs2025_us_2020_map.csv", encoding="utf-8")):
        if not m["chapter"]: continue
        k = (m["chapter"], m["commodity"], m["statistic"], m["detail"], m["unit"]); raw = files[m["file"]][int(m["column_no"])]
        assert k in crit and k not in seen and raw.strip() == m["value_2020"], m
        seen.add(k); i += 1; t, num, kind = clean(raw)
        assert kind != "blank", m
        rows.append((i, *k[:3], k[3] or None, k[4] or None, 2020, t, num, kind, crit[k], TAG, ED))
    assert len(rows) == 886
    c.execute("ALTER TABLE markets.mcs_us_statistics ADD COLUMN edition text NOT NULL DEFAULT 'MCS 2026'")
    execute_values(c, "INSERT INTO markets.mcs_us_statistics (source_row,chapter,commodity,statistic,detail,unit,data_year,value_text,value,value_kind,is_critical,created_by,edition) VALUES %s", rows, page_size=1000)
    c.execute("SELECT obj_description('markets.mcs_us_statistics'::regclass)"); old = c.fetchone()[0]; assert OLD in old
    c.execute("COMMENT ON TABLE markets.mcs_us_statistics IS %s", (old.replace(OLD, NEW),))
    c.execute("""INSERT INTO core.data_sources (source_system, publisher, dataset_name, licence, licence_url, attribution_required, attribution_text, is_loaded, licence_status, caveats, evidence_location, evidence_date)
                 VALUES (%s, 'U.S. Geological Survey', 'Mineral Commodity Summaries 2025 data release - United States salient statistics (2020 only)', 'U.S. public domain', 'https://doi.org/10.5066/P13XCP3R', false,
                 'U.S. Geological Survey, 2025, Mineral commodity summaries 2025 data release', true, 'OK', %s, %s, '2026-12-25')""",
              (SRC, "Only 2020 is loaded; later years come from the 2026 edition.", "Access and use constraints 'None' in the metadata xml inside the release zip"))
    c.execute("SELECT value_kind, count(*) FROM markets.mcs_us_statistics WHERE data_year=2020 GROUP BY 1 ORDER BY 2 DESC"); print(c.fetchall())
    c.execute("SELECT DISTINCT value_text FROM markets.mcs_us_statistics WHERE data_year=2020 AND value_kind IN ('text','range')"); print(c.fetchall())
    if "--dry" in sys.argv: con.rollback(); print("DRY - rolled back", len(rows))
    else: con.commit(); print("COMMITTED", len(rows))


if __name__ == "__main__": main()
