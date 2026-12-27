"""Geopolitical risk and country-pair relations (26 Dec 2026, approved by the user).
  markets.gpr_world     Caldara-Iacoviello Geopolitical Risk Index, monthly (recent index 1985-, historical index 1900-)
  markets.gpr_country   the same authors' country series: percent of newspaper articles, 44 countries
  markets.country_relations            Global Geopolitical Events Database v1.1 (Fan, Wo, Xiang): one row per undirected pair and year, 1950-2024, score -1..+1
  markets.country_relations_by_country view with both directions and country names (use this one)
Files: D:/CriticalMineralsDB/Global/Geopolitics_20261226 (EVIDENCE.md has the licence wording).
  python -X utf8 load_geopolitics_20261226.py --dry | (none) | --undo"""
import csv, datetime, io, os, sys, zipfile
import xlrd
from load_gbase_grids_20261222 import connect
sys.stdout.reconfigure(encoding="utf-8")
DIR, TAG = "D:/CriticalMineralsDB/Global/Geopolitics_20261226", "load_geopolitics_20261226"
CREDIT_GPR = 'Caldara, Dario and Matteo Iacoviello (2022), "Measuring Geopolitical Risk", American Economic Review 112(4): 1194-1225. Data downloaded from https://www.matteoiacoviello.com/gpr.htm on 26 December 2026.'
CREDIT_GGE = 'Fan, Tianyu (2025), "Measuring Geopolitical Alignment and Economic Growth" (arXiv:2507.04833); Fan, Wo and Xiang (2025), "Geopolitical Barriers to Globalization" (arXiv:2509.12084). Global Geopolitical Events Database v1.1, https://github.com/tianyufan-econ/global-geopolitics.'
UNDO = """DROP VIEW IF EXISTS markets.country_relations_by_country; DROP TABLE IF EXISTS markets.country_relations, markets.gpr_country, markets.gpr_world;
DELETE FROM core.data_sources WHERE source_system IN ('GPR_CALDARA_IACOVIELLO','GLOBAL_GEOPOLITICAL_EVENTS')"""
DDL = """
CREATE TABLE markets.gpr_world (month date PRIMARY KEY, gpr numeric, gpr_threats numeric, gpr_acts numeric, gpr_hist numeric, gpr_hist_threats numeric, gpr_hist_acts numeric);
COMMENT ON TABLE markets.gpr_world IS 'Caldara-Iacoviello Geopolitical Risk Index, monthly. gpr* = 10 newspapers, 1985-2019 average = 100, from 1985; gpr_hist* = 3 newspapers, 1900-2019 average = 100, from 1900. Counts news coverage, not events.';
CREATE TABLE markets.gpr_country (iso3 char(3), month date, country_name text NOT NULL, pct_articles numeric, pct_articles_hist numeric, PRIMARY KEY (iso3, month));
COMMENT ON TABLE markets.gpr_country IS 'Caldara-Iacoviello country GPR: percent of articles (US, UK and Canadian newspapers) on geopolitical risk that name the country. Countries with little press coverage score low; compare a country with its own past.';
CREATE TABLE markets.country_relations (iso3_a char(3), iso3_b char(3), year smallint, score real NOT NULL, score_economic real, score_diplomatic real, score_security real, score_other real,
  events smallint, events_economic smallint, events_diplomatic smallint, events_security smallint, events_other smallint, PRIMARY KEY (iso3_a, iso3_b, year));
COMMENT ON TABLE markets.country_relations IS 'Global Geopolitical Events Database v1.1: relations of each country pair by year 1950-2024, -1 hostile to +1 cooperative, memory-weighted (30% a year fades). Events were collected by a language model: research estimate. 0 with no events means nothing recorded.';
"""
AFTER = """
CREATE INDEX country_relations_b_idx ON markets.country_relations (iso3_b, year); CREATE INDEX country_relations_a_year_idx ON markets.country_relations (iso3_a, year);
CREATE VIEW markets.country_relations_by_country AS
 WITH n AS (SELECT iso3, max(country_name) AS name FROM markets.country_relations_names GROUP BY iso3), r AS (
  SELECT iso3_a AS iso3, iso3_b AS partner_iso3, year, score, score_economic, score_diplomatic, score_security, score_other, events, events_economic FROM markets.country_relations
  UNION ALL SELECT iso3_b, iso3_a, year, score, score_economic, score_diplomatic, score_security, score_other, events, events_economic FROM markets.country_relations)
 SELECT r.iso3, a.name AS country, r.partner_iso3, b.name AS partner, r.year, r.score, r.score_economic, r.score_diplomatic, r.score_security, r.score_other, r.events, r.events_economic
 FROM r LEFT JOIN n a ON a.iso3 = r.iso3 LEFT JOIN n b ON b.iso3 = r.partner_iso3;
"""
g, c = connect(); c.execute("SET lock_timeout='15s'")
if "--undo" in sys.argv:
    c.execute(UNDO + "; DROP TABLE IF EXISTS markets.country_relations_names"); g.commit(); print("UNDONE"); sys.exit()
s = xlrd.open_workbook(f"{DIR}/data_gpr_export.xls").sheets()[0]; H = s.row_values(0); ix = {h: i for i, h in enumerate(H)}
labels = {}
for r in range(1, s.nrows):
    k, v = s.cell_value(r, ix["var_name"]), s.cell_value(r, ix["var_label"])
    if k: labels[k] = v
rows = [s.row_values(r) for r in range(1, s.nrows)]
first = datetime.date(1900, 1, 1); world, country = [], []
num = lambda v: v if isinstance(v, float) else None
for i, r in enumerate(rows):
    m = datetime.date(1900 + i // 12, i % 12 + 1, 1)      # one row per month from January 1900; checked against the file's own dates below
    d = datetime.date(1899, 12, 30) + datetime.timedelta(r[ix["month"]])
    assert abs((d - m).days) <= 1, (i, d, m)
    world.append((m, *(num(r[ix[k]]) for k in ("GPR", "GPRT", "GPRA", "GPRH", "GPRHT", "GPRHA"))))
    for k in H:
        if k.startswith("GPRC_"):
            a, b = num(r[ix[k]]), num(r[ix["GPRHC_" + k[5:]]])
            if a is not None or b is not None: country.append((k[5:], m, labels[k].split("(")[-1].rstrip(")"), a, b))
c.execute(DDL)
from psycopg2.extras import execute_values
execute_values(c, "INSERT INTO markets.gpr_world VALUES %s", world); execute_values(c, "INSERT INTO markets.gpr_country VALUES %s", country, page_size=5000)
print("months", len(world), world[-1][:2], "| country rows", len(country), "countries", len({x[0] for x in country}))
buf, n = io.StringIO(), 0
with zipfile.ZipFile(f"{DIR}/dyad_geopolitical_scores_by_type.zip").open("dyad_geopolitical_scores_by_type.csv") as f:
    for r in csv.DictReader(io.TextIOWrapper(f, "utf-8")):
        v = [float(r["geo_score_dyn" + x]) for x in ("", "_catA", "_catB", "_catCD", "_catEF")]; assert -1 <= v[0] <= 1
        buf.write("\t".join([r["country1_code"], r["country2_code"], r["year"], *(f"{x:.4f}" for x in v), *(str(int(float(r["number_of_events" + x]))) for x in ("", "_catA", "_catB", "_catCD", "_catEF"))]) + "\n"); n += 1
buf.seek(0); c.copy_expert("COPY markets.country_relations FROM STDIN", buf); print("pair-years", n); assert n == 1389600
c.execute("""CREATE TABLE markets.country_relations_names AS SELECT i.iso3::char(3) AS iso3, (SELECT a.alias FROM core.country_aliases a WHERE a.iso3 = i.iso3
   ORDER BY (a.source = 'core.country_boundaries') DESC, length(a.alias) LIMIT 1) AS country_name FROM (SELECT iso3_a AS iso3 FROM markets.country_relations UNION SELECT iso3_b FROM markets.country_relations) i""")
c.execute("SELECT iso3 FROM markets.country_relations_names WHERE country_name IS NULL"); print("codes without a name:", c.fetchall())
c.execute(AFTER); c.execute("GRANT SELECT ON markets.gpr_world, markets.gpr_country, markets.country_relations, markets.country_relations_names, markets.country_relations_by_country TO cm_app_readonly")
src = """INSERT INTO core.data_sources (source_system,publisher,dataset_name,licence,licence_url,attribution_required,attribution_text,is_loaded,licence_status,caveats,evidence_location,evidence_date,is_active,created_by,created_date)
         VALUES (%s,%s,%s,%s,%s,true,%s,true,%s,%s,%s,'2026-12-26',true,%s,now())"""
c.execute(src, ("GPR_CALDARA_IACOVIELLO", "Dario Caldara and Matteo Iacoviello", "Geopolitical Risk (GPR) Index, monthly, world and 44 countries, to November 2026", "Free use with credit to the source and authors",
    "https://www.matteoiacoviello.com/gpr_country.htm", CREDIT_GPR, "Cleared: site permits use, distribution and reproduction in any medium with credit (wording read from search results 2026-12-26; commercial use not mentioned separately).",
    "Counts newspaper articles, so it measures attention to risk. Countries with little coverage in US, UK and Canadian papers score low. Compare a country with its own past.", DIR + "/EVIDENCE.md", TAG))
c.execute(src, ("GLOBAL_GEOPOLITICAL_EVENTS", "Fan, Wo and Xiang (Global Geopolitical Events Database)", "Global Geopolitical Events Database v1.1 (December 2026): relations scores for every pair of 193 countries, 1950-2024", "MIT License (repository)",
    "https://github.com/tianyufan-econ/global-geopolitics/blob/main/LICENSE", CREDIT_GGE, "Cleared with a note: the repository carries the MIT License, which is worded for software; no separate data licence (checked 2026-12-26).",
    "Research estimate: a language model collected the events. Score 0 with no events means nothing recorded, not neutral relations. Ends in 2024.", DIR + "/EVIDENCE.md", TAG))
c.execute("SELECT country, partner, year, score, events FROM markets.country_relations_by_country WHERE iso3='USA' AND partner_iso3 IN ('CHN','COD') AND year IN (2015,2024) ORDER BY 2,3"); print(*c.fetchall(), sep="\n")
if "--dry" in sys.argv: g.rollback(); print("DRY - rolled back")
else: g.commit(); print("COMMITTED")
