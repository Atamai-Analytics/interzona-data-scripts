"""Loads the USGS supply-risk scores for the U.S. manufacturing sector (Nassar and Fortier 2021, OFR 2021-1045, Figure 2; data release
"Data for assessment of mineral commodity supply risk 2018", doi:10.5066/P17VZTQR, U.S. Government work = public domain) into
markets.usgs_supply_risk. Method: Nassar et al. 2020, Science Advances 6, eaay8647 (library doc 707).

One row per commodity x parameter (Disruption Potential, Economic Vulnerability, Trade Exposure, Supply Risk), data year 2018, 54 commodities.
USGS rounds some values to bounds to avoid disclosing company data (e.g. '>0.40'): kept as value_text, with qualifier '<' or '>' and the
bound in value. mineral_key maps to markets.risk_minerals (rare-earth elements -> 'rare_earths', element kept in commodity).
Re-runnable (replaces the table). Usage: python load_usgs_supply_risk.py [--dry]
"""
import csv, datetime, os, re, sys
import psycopg2

DRY = "--dry" in sys.argv
SRC, TAG = "USGS_SUPPLY_RISK_2018", "usgs_supply_risk_20261208"
DIR = r"D:/CriticalMineralsDB/USGS/supply_risk_2018_P17VZTQR"
HERE = os.path.dirname(os.path.abspath(__file__))
ENV = {}
for l in open(os.path.join(HERE, "..", ".env"), encoding="utf-8"):
    if "=" in l and not l.startswith("#"):
        k, v = l.strip().split("=", 1); ENV[k] = v.strip().strip('"')

REE = {"Cerium", "Dysprosium", "Lanthanum", "Neodymium", "Praseodymium", "Samarium", "Yttrium"}
KEY = {"Aluminum": "aluminium", "Iron Ore": "iron_ore", "Phosphate": "phosphate"}
PARAM = {"Disruption Potential": "DP", "Economic Vulnerability": "EV", "Trade Exposure": "TE", "Supply Risk": "SR"}

rows = []
for r in csv.DictReader(open(os.path.join(DIR, "fig2.csv"), encoding="utf-8-sig")):
    com, par, raw = r["Mineral commodity"].strip(), r["Parameter"].strip(), r["Value"].strip()
    m = re.fullmatch(r"([<>]?)\s*([0-9.]+)", raw)
    assert m and par in PARAM, (com, par, raw)
    key = "rare_earths" if com in REE else KEY.get(com, com.lower().replace(" ", "_"))
    rows.append((int(r["Year"]), com, key, PARAM[par], par, float(m.group(2)), m.group(1) or None, raw))
assert len(rows) == 216 and len({r[1] for r in rows}) == 54, len(rows)
print("rows", len(rows), "| commodities", len({r[1] for r in rows}), "| bounded values", sum(1 for r in rows if r[6]))
if DRY:
    for r in sorted((r for r in rows if r[3] == "SR"), key=lambda r: -r[5])[:10]: print("  ", r[1], r[7])
    sys.exit()

g = psycopg2.connect(host=ENV["LITHODAT_DB_HOST"], port=ENV["LITHODAT_DB_PORT"], dbname="interzona_cm", user=ENV["LITHODAT_DB_USER"], password=ENV["LITHODAT_DB_PASSWORD"])
c = g.cursor()
c.execute("""
DROP TABLE IF EXISTS markets.usgs_supply_risk;
CREATE TABLE markets.usgs_supply_risk (id serial PRIMARY KEY, data_year smallint NOT NULL, commodity text NOT NULL, mineral_key text NOT NULL,
  parameter text NOT NULL, parameter_name text NOT NULL, value numeric NOT NULL, qualifier text, value_text text NOT NULL, source_system text NOT NULL, created_by text NOT NULL);
COMMENT ON TABLE markets.usgs_supply_risk IS 'USGS supply risk to the U.S. manufacturing sector, data year 2018 (Nassar and Fortier 2021, OFR 2021-1045 Fig. 2; doi:10.5066/P17VZTQR; public domain). SR = DP x EV x TE scaled 0-1; qualifier < or > = USGS bound to avoid disclosing company data; 0 = U.S. net exporter (TE 0).';
CREATE INDEX ON markets.usgs_supply_risk (mineral_key);
GRANT SELECT ON markets.usgs_supply_risk TO cm_app_readonly;
""")
c.executemany("INSERT INTO markets.usgs_supply_risk (data_year, commodity, mineral_key, parameter, parameter_name, value, qualifier, value_text, source_system, created_by) VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)",
              [r + (SRC, TAG) for r in rows])
c.execute("""INSERT INTO core.data_sources (source_system, publisher, dataset_name, licence, licence_url, attribution_required, attribution_text,
             is_loaded, licence_status, caveats, evidence_location, evidence_date, is_active, created_by)
             VALUES (%s,%s,%s,%s,%s,true,%s,true,%s,%s,%s,%s,true,%s)
             ON CONFLICT (source_system) DO UPDATE SET dataset_name = EXCLUDED.dataset_name, licence = EXCLUDED.licence, attribution_text = EXCLUDED.attribution_text,
             is_loaded = true, licence_status = EXCLUDED.licence_status, caveats = EXCLUDED.caveats, evidence_location = EXCLUDED.evidence_location""",
          (SRC, "U.S. Geological Survey", "Data for assessment of mineral commodity supply risk 2018 (supply risk to the U.S. manufacturing sector, 54 commodities; OFR 2021-1045 Figure 2)",
           "U.S. Government work (public domain); metadata use constraints: as-is, no warranty", "https://doi.org/10.5066/P17VZTQR",
           "Nassar, N.T., and Fortier, S.M., 2025, Data for assessment of mineral commodity supply risk 2018: U.S. Geological Survey data release, https://doi.org/10.5066/P17VZTQR (method: Nassar et al. 2020, Science Advances 6, eaay8647).",
           "Cleared: USGS data release, FGDC access constraints 'None', use constraints as-is/no warranty (checked 2026-12-08). Loaded 2026-12-08.",
           "U.S. perspective only (risk to U.S. manufacturing), data year 2018, the input to the 2022 U.S. Critical Minerals List (threshold SR 0.40 recency-weighted). Some values are USGS bounds (< or >) to protect company data. Zero = U.S. net exporter. Not a forecast.",
           DIR + "/metadata.xml", datetime.date(2026, 12, 8), TAG))
g.commit()
c.execute("SELECT parameter, count(*), count(DISTINCT mineral_key) FROM markets.usgs_supply_risk GROUP BY 1 ORDER BY 1"); print(c.fetchall())
c.execute("SELECT DISTINCT u.mineral_key FROM markets.usgs_supply_risk u LEFT JOIN markets.risk_minerals m ON m.mineral = u.mineral_key WHERE m.mineral IS NULL ORDER BY 1")
print("keys not in risk_minerals (no supply_risk stages; still queryable):", [x[0] for x in c.fetchall()])
print("COMMITTED", TAG)
