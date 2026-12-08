"""Load USGS 'Global historical beryllium mine production statistics' (Volante and Lederer, 2026, USGS data release
doi:10.5066/P13NBAUL, CC0) into markets.usgs_mine_production_history (2026-12-08).

Source file: D:/CriticalMineralsDB/USA/Exports December 2026/beryllium mine production statistics.csv (1,171 country-years, 36 countries,
1915-2024; compiled from USBM/USGS Minerals Yearbooks and Mineral Commodity Summaries). Licence evidence:
D:/CriticalMineralsDB/Documents/Licence_Evidence/USGS_BE_PRODUCTION.

Units: 'Quantity of Beryllium Ore' is beryl ore in the reported unit - 'Mg' (metric tons) or 'ton' (1950-1984 rows; short tons:
metal/ore = 0.0363 = 0.04 x 0.9072, so the metal column is already metric). 'Quantity of Beryllium Metal' = beryllium content, metric tons
(beryl at ~11 % BeO = ~4 % Be). ore_t converts short tons to metric tons. Zero means none reported/produced (as published).

Table markets.usgs_mine_production_history is generic (commodity column) so later USGS historical series can share it.
Usage: python load_usgs_be_production_20261208.py [--dry | --undo]
"""
import csv, os, sys
import psycopg2

sys.stdout.reconfigure(encoding="utf-8")
DRY, UNDO = "--dry" in sys.argv, "--undo" in sys.argv
HERE = os.path.dirname(os.path.abspath(__file__))
TAG = "usgs_be_production_20261208"
SRC = "USGS_BE_PRODUCTION"
CSV = "D:/CriticalMineralsDB/USA/Exports December 2026/beryllium mine production statistics.csv"
URL = "https://doi.org/10.5066/P13NBAUL"
CREDIT = "Volante, P.W., and Lederer, G.W., 2026, Global historical beryllium mine production statistics: U.S. Geological Survey data release, https://doi.org/10.5066/P13NBAUL"
SHORT_TON = 0.90718474

DDL = """
CREATE TABLE IF NOT EXISTS markets.usgs_mine_production_history (
  id               serial PRIMARY KEY,
  commodity        text NOT NULL,                 -- e.g. 'Beryllium'
  country          text NOT NULL,                 -- present-day country name as given by the USGS
  iso3             char(3),
  reported_country text,                          -- name in the original yearbook (e.g. Belgian Congo, U.S.S.R.)
  year             integer NOT NULL,
  ore_quantity     numeric,                       -- as reported
  ore_unit         text,                          -- 'Mg' (metric tons) or 'ton' (short tons)
  ore_t            numeric,                       -- ore, metric tons
  ore_description  text,                          -- e.g. 'beryl ore (~11 % BeO)'
  content_t        numeric,                       -- contained metal, metric tons
  footnote         text,                          -- e.g. 'Estimated.', 'Exports.', 'Mine shipments.'
  reference        text,                          -- short reference, e.g. 'MYB 1950'
  full_reference   text,
  source_system    text NOT NULL,
  created_by       varchar NOT NULL DEFAULT CURRENT_USER,
  created_date     timestamptz NOT NULL DEFAULT now(),
  UNIQUE (source_system, commodity, country, year)
);
COMMENT ON TABLE markets.usgs_mine_production_history IS 'Long-run country mine production from USGS historical data releases (beryllium 1915-2024, doi:10.5066/P13NBAUL, CC0). content_t = contained metal, metric tons. Footnotes flag estimates, exports or shipments used as proxies.';
"""


def env():
    e = {}
    for l in open(os.path.join(HERE, "..", ".env"), encoding="utf-8"):
        l = l.strip()
        if l and not l.startswith("#") and "=" in l:
            k, v = l.split("=", 1); e[k.strip()] = v.strip().strip('"').strip("'")
    return e


E = env()
g = psycopg2.connect(host=E["LITHODAT_DB_HOST"], port=E["LITHODAT_DB_PORT"], dbname="interzona_cm", user=E["LITHODAT_DB_USER"],
                     password=E["LITHODAT_DB_PASSWORD"])
c = g.cursor()

if UNDO:
    c.execute("DELETE FROM markets.usgs_mine_production_history WHERE source_system = %s", (SRC,)); print("rows", c.rowcount)
    c.execute("DELETE FROM core.data_sources WHERE source_system = %s", (SRC,))
    c.execute("SELECT count(*) FROM markets.usgs_mine_production_history");
    if c.fetchone()[0] == 0: c.execute("DROP TABLE markets.usgs_mine_production_history"); print("table dropped")
    g.commit(); print("UNDONE"); sys.exit()

c.execute(DDL)
c.execute("SELECT count(*) FROM markets.usgs_mine_production_history WHERE source_system = %s", (SRC,))
assert c.fetchone()[0] == 0, "already loaded - run --undo first"
rows = list(csv.DictReader(open(CSV, encoding="utf-8-sig")))
assert len(rows) == 1171, len(rows)
iso_missing = set()
ISO = {}
for r in rows:
    country = r["Country"].strip()
    if country not in ISO:
        c.execute("SELECT core.iso3_of(%s)", (country,)); ISO[country] = c.fetchone()[0] or {"Congo, Kinshasa": "COD"}.get(country)
    iso = ISO[country]
    if not iso: iso_missing.add(country)
    unit = r["Reported Unit"].strip()
    ore = float(r["Quantity of Beryllium Ore"]); metal = float(r["Quantity of Beryllium Metal"])
    assert unit in ("Mg", "ton"), unit
    c.execute("""INSERT INTO markets.usgs_mine_production_history (commodity, country, iso3, reported_country, year, ore_quantity, ore_unit, ore_t,
                 ore_description, content_t, footnote, reference, full_reference, source_system, created_by)
                 VALUES ('Beryllium',%s,%s,%s,%s,%s,%s,%s,'beryl ore (about 11 %% BeO)',%s,%s,%s,%s,%s,%s)""",
              (country, iso, r["Reported Country"].strip() or None, int(r["Year"]), ore, unit, round(ore * (SHORT_TON if unit == "ton" else 1), 3),
               metal, r["Footnote"].strip() or None, r["Reference"].strip() or None, r["Full Reference"].strip() or None, SRC, TAG))
print("rows", len(rows), "| countries without ISO3:", sorted(iso_missing))
c.execute("""SELECT year, round(sum(content_t)) FROM markets.usgs_mine_production_history WHERE source_system = %s AND year IN (1940,1960,1980,2000,2010,2020,2024)
             GROUP BY 1 ORDER BY 1""", (SRC,)); print("world Be content t:", c.fetchall())
c.execute("""SELECT country, round(sum(content_t)) FROM markets.usgs_mine_production_history WHERE source_system = %s GROUP BY 1 ORDER BY 2 DESC LIMIT 6""", (SRC,))
print("cumulative leaders:", c.fetchall())
c.execute("""INSERT INTO core.data_sources (source_system, publisher, dataset_name, licence, licence_url, attribution_required, attribution_text, is_loaded,
             licence_status, caveats, evidence_location, evidence_date)
             VALUES (%s, 'U.S. Geological Survey', 'Global historical beryllium mine production statistics (1915-2024) - markets.usgs_mine_production_history', 'CC0 1.0',
                     'https://creativecommons.org/publicdomain/zero/1.0/', false, %s, true, 'OK', %s,
                     'D:/CriticalMineralsDB/Documents/Licence_Evidence/USGS_BE_PRODUCTION', '2026-12-08')""",
          (SRC, CREDIT, "Some years are estimates, exports, shipments or US imports used as proxies (footnote column); 1950-84 ore in short tons, content always metric tons."))
if DRY:
    g.rollback(); print("DRY RUN - nothing written"); sys.exit()
c.execute("GRANT SELECT ON markets.usgs_mine_production_history TO cm_app_readonly")
g.commit(); print("loaded")
