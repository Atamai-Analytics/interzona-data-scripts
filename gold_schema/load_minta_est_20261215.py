"""Adds Lion Rock Minerals' Minta Est monazite-rutile project (central Cameroon) from its 14 Dec 2026 ASX announcement (library doc 1051,
Interzona summary). Position = centre of the main MENI auger-hole zone (UTM 33N E 302,170-307,778, N 507,797-509,583, handheld GPS, converted
to WGS84), position_accuracy AREA_CENTROID. Exploration results only (hand-auger concentrate assays, JORC Table 1 still draft): figures go into
comments, no resource rows. Usage: python load_minta_est_20261215.py [--dry | --undo]
"""
import sys, psycopg2
from pathlib import Path
DRY, UNDO = "--dry" in sys.argv, "--undo" in sys.argv
TAG, DOC = "migration_minta_est_20261215", 1051
ENV = {k.strip(): v.strip().strip('"').strip("'") for k, v in (l.split("=", 1) for l in (Path(__file__).resolve().parent.parent / ".env").read_text(encoding="utf-8").splitlines() if "=" in l and not l.startswith("#"))}
COMMENT = ("Lion Rock Minerals (ASX: LRM) Minta monazite and rutile project, Minta Est prospect, central Cameroon (east of Minta, Haute-Sanaga). "
           "Shallow heavy-mineral sands with monazite and rutile. Exploration results (ASX announcement 14 Dec 2026, JORC 2012 Table 1 marked draft): "
           "hand-auger programme of 761 holes (302 reported, holes to 7 m, lines about 400 m apart, holes about 40 m apart); 50 of 105 holes in batches 52-53 "
           "returned at least 0.5% TREO* in concentrate; best 1 m at 5.83% TREO* / 11.19% calculated monazite (MENI0014); 4 m at 1.08% NdPr oxide (MENI0005); "
           "NdPr 23-24% of TREO, DyTb about 0.9-1%; TiO2 in concentrate up to 75.37% over 2 m (MENI0028). Grades are in concentrate, not in situ. "
           "No resource or exploration target. Tenure: 18 exploration permits, about 7,576 km2 (about 12,463 km2 with applications); Tronox holds about 5% of Lion Rock. "
           "Position: centre of the main MENI hole zone (handheld GPS, UTM 33N); other hole lines at about 4.67N 13.13E (MEAG) and 4.69N 13.23E (METB). "
           f"Source: library doc {DOC} (Interzona summary of the announcement).")
g = psycopg2.connect(host=ENV["LITHODAT_DB_HOST"], port=ENV["LITHODAT_DB_PORT"], dbname="interzona_cm", user=ENV["LITHODAT_DB_USER"], password=ENV["LITHODAT_DB_PASSWORD"])
c = g.cursor()
if UNDO:
    for t in ("core.external_ids", "core.occurrence_commodities", "core.occurrences", "core.data_sources"):
        c.execute(f"DELETE FROM {t} WHERE created_by = %s", (TAG,)); print(t, c.rowcount)
    g.commit(); sys.exit()
c.execute("SELECT count(*) FROM core.occurrences WHERE created_by = %s", (TAG,)); assert c.fetchone()[0] == 0, "already loaded"
c.execute("SELECT lower(commodity_name), commodity_id FROM core.commodities"); GN = dict(c.fetchall())
c.execute("SELECT jurisdiction_id FROM core.jurisdictions WHERE level = 'COUNTRY' AND iso_code = 'CM'"); jid = c.fetchone()[0]
c.execute("""INSERT INTO core.data_sources (source_system, publisher, dataset_name, licence, attribution_required, attribution_text, is_loaded, licence_status,
             caveats, evidence_location, evidence_date, is_active, created_by) VALUES (%s,'Lion Rock Minerals Ltd (ASX: LRM)',
             'Minta Est drilling results, ASX announcement 14 Dec 2026',%s,true,'Source: Lion Rock Minerals ASX announcement, 14 December 2026.',true,
             'Facts (name, location, reported results) from a public company announcement; text held only as an own-words summary. Loaded 2026-12-15.',
             'Exploration results only; JORC Table 1 marked draft; grades in concentrate.',%s,'2026-12-15',true,%s)""",
          (f"LIBRARY_DOC_{DOC}", "Public company disclosure (ASX); facts only", "D:/CriticalMineralsDB/Documents/RAG/Ingested/library_20261215/1797200029801.pdf", TAG))
c.execute("""INSERT INTO core.occurrences (name, is_deposit, jurisdiction_id, geom, status, size_category, mineralization_style, comments, position_accuracy,
             is_active, created_by, created_date) VALUES ('Minta Est (Lion Rock Minerals)', true, %s, ST_SetSRID(ST_MakePoint(13.242, 4.600), 4326), 'EXPLORATION',
             'UNKNOWN', 'Heavy-mineral sands (monazite, rutile), shallow weathered profile', %s, 'AREA_CENTROID', true, %s, now()) RETURNING occurrence_id""", (jid, COMMENT, TAG))
oid = c.fetchone()[0]
for i, cm in enumerate(["REE", "Ti"]):
    c.execute("INSERT INTO core.occurrence_commodities (occurrence_id, commodity_id, commodity_role, is_active, created_by) VALUES (%s,%s,%s,true,%s)",
              (oid, GN[cm.lower()], "PRIMARY" if i == 0 else "SECONDARY", TAG))
c.execute("INSERT INTO core.external_ids (entity_type, entity_id, source_system, source_id, match_confidence, created_by) VALUES ('OCCURRENCE',%s,%s,'Minta Est','HIGH',%s)",
          (oid, f"LIBRARY_DOC_{DOC}", TAG))
print("occurrence", oid)
if DRY: g.rollback(); print("DRY - rolled back")
else: g.commit(); print("committed")
