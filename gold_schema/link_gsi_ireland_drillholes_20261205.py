"""Apply ONLY the Irish (IRELAND_GSI_EXPL_BOREHOLES) hole -> occurrence links from link_drillholes.py's report (link_drillholes_review.csv,
run in report-only mode on 2026-12-05). A full --apply would also rewrite Swedish / Tasmanian links that were not reviewed, so it is not used.
Usage: python link_gsi_ireland_drillholes_20261205.py [--undo]"""
import csv, os, sys, psycopg2
HERE = os.path.dirname(os.path.abspath(__file__))
ENV = {}
for l in open(os.path.join(HERE, "..", ".env"), encoding="utf-8"):
    l = l.strip()
    if l and not l.startswith("#") and "=" in l:
        k, v = l.split("=", 1); ENV[k.strip()] = v.strip().strip('"').strip("'")
g = psycopg2.connect(host=ENV["LITHODAT_DB_HOST"], port=ENV["LITHODAT_DB_PORT"], dbname="interzona_cm", user=ENV["LITHODAT_DB_USER"], password=ENV["LITHODAT_DB_PASSWORD"])
c = g.cursor()
if "--undo" in sys.argv:
    c.execute("UPDATE drilling.drillholes SET occurrence_id = NULL, occurrence_link_method = NULL, occurrence_link_detail = NULL WHERE source_system = 'IRELAND_GSI_EXPL_BOREHOLES'")
    print("unlinked", c.rowcount); g.commit(); sys.exit()
n = 0
for r in csv.DictReader(open(os.path.join(HERE, "link_drillholes_review.csv"), encoding="utf-8")):
    if r["source_system"] != "IRELAND_GSI_EXPL_BOREHOLES": continue
    c.execute("""UPDATE drilling.drillholes SET occurrence_id = %s, occurrence_link_method = %s, occurrence_link_detail = %s
                 WHERE drillhole_id = %s AND source_system = 'IRELAND_GSI_EXPL_BOREHOLES'""", (int(r["occurrence_id"]), r["method"], r["evidence"], int(r["drillhole_id"])))
    n += c.rowcount
c.execute("SELECT count(*), count(DISTINCT occurrence_id) FROM drilling.drillholes WHERE source_system = 'IRELAND_GSI_EXPL_BOREHOLES' AND occurrence_id IS NOT NULL")
print("updated", n, "| linked holes, occurrences", c.fetchone()); g.commit()
