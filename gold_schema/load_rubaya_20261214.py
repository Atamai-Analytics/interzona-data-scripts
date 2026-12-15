"""Adds Rubaya (Masisi territory, North Kivu, DR Congo) - the artisanal coltan (tantalum-niobium) mining area - to core.occurrences.
It was missing, so conflict figures (core.conflict_proximity, UCDP) and coltan questions had no site for it.

Facts and source: library docs 447 (Great Lakes critical minerals and the EU, Sept 2026, Interzona summary: "Rubaya artisanal mines alone
give about 20% of world coltan") and 455 (UNU-CPR Governing Critical Minerals 2026, Interzona summary: about 15% of world coltan, cited as a
conflict example; industrialising it put at US$50-150 million; M23 pitched Rubaya coltan supply to the US administration in May 2026).
Source row: core.data_sources INTERZONA_CURATED_FACTS (own compilation, each row cites its public source).
Position: Rubaya town (about 1.55 S, 28.88 E); the workings lie within a few km of it, so position_accuracy TOWN_CENTROID.

After loading, rebuild the conflict figures: python load_ucdp_ged_20261214.py --derive
Usage: python load_rubaya_20261214.py [--dry | --undo]
"""
import sys, psycopg2

DRY, UNDO = "--dry" in sys.argv, "--undo" in sys.argv
TAG = "migration_rubaya_20261214"
ENV = {}
for line in open(r"C:\Users\dean\claude_lithosurfer\lithosurfer-work\.env", encoding="utf-8"):
    if "=" in line and not line.startswith("#"):
        k, v = line.strip().split("=", 1); ENV[k] = v.strip().strip('"')

NAME, LAT, LON = "Rubaya", -1.55, 28.88
DISTRICT = "Rubaya, Masisi territory, North Kivu (Nord-Kivu), DR Congo"
STYLE = "Artisanal coltan (tantalum-niobium) workings"
COMMENTS = (f"{DISTRICT}. {STYLE}; artisanal and small-scale mining, no industrial operation. Reported share of world coltan: about 20% "
            "(library doc 447, Esmenjaud & Lagrange, Observatoire Afrique de l'Est, australe et centrale, Sept 2026) or about 15% "
            "(library doc 455, Franczak & Khatoon, UNU-CPR 2026, which cites Rubaya as a conflict example and puts the cost of industrialising "
            "it at US$50-150 million; M23 rebels pitched Rubaya coltan supply to the US administration in May 2026). Shares as reported, not "
            "checked; no resource figures. Position: approximate, Rubaya town; the workings are within a few km. "
            "Source: Interzona compilation of published facts (INTERZONA_CURATED_FACTS). Load tag " + TAG)

g = psycopg2.connect(host=ENV["LITHODAT_DB_HOST"], port=ENV["LITHODAT_DB_PORT"], dbname="interzona_cm", user=ENV["LITHODAT_DB_USER"], password=ENV["LITHODAT_DB_PASSWORD"])
c = g.cursor()
if UNDO:
    c.execute("DELETE FROM core.external_ids WHERE created_by = %s", (TAG,))
    c.execute("DELETE FROM core.occurrence_commodities WHERE created_by = %s", (TAG,))
    c.execute("DELETE FROM core.occurrences WHERE created_by = %s", (TAG,))
    g.commit(); print("undone - now run load_ucdp_ged_20261214.py --derive"); sys.exit()
c.execute("SELECT count(*) FROM core.occurrences WHERE created_by = %s", (TAG,)); assert c.fetchone()[0] == 0, "already loaded"
c.execute("""SELECT occurrence_id, name, round(ST_Distance(geog, ST_SetSRID(ST_MakePoint(%s,%s),4326)::geography)/1000) FROM core.occurrences
             WHERE is_active AND (name ~* 'rubaya|bibatama|luwowo|gakombe') """, (LON, LAT))
same = c.fetchall(); print("same-name rows:", same); assert not same, "Rubaya already present"
c.execute("SELECT jurisdiction_id FROM core.jurisdictions WHERE level = 'COUNTRY' AND iso_code = 'CD'"); COD = c.fetchone()[0]
c.execute("SELECT commodity_name, commodity_id FROM core.commodities WHERE commodity_name IN ('Ta', 'Nb')"); CM = dict(c.fetchall())
c.execute("""INSERT INTO core.occurrences (name, is_deposit, jurisdiction_id, geom, status, size_category, mineralization_style, geological_district,
             comments, position_accuracy, is_active, created_by, created_date) VALUES (%s,true,%s,ST_SetSRID(ST_MakePoint(%s,%s),4326),'PRODUCER','UNKNOWN',%s,%s,%s,'TOWN_CENTROID',true,%s,now())
             RETURNING occurrence_id""", (NAME, COD, LON, LAT, STYLE, DISTRICT, COMMENTS, TAG))
oid = c.fetchone()[0]
for sym, role in (("Ta", "PRIMARY"), ("Nb", "SECONDARY")):
    c.execute("INSERT INTO core.occurrence_commodities (occurrence_id, commodity_id, commodity_role, is_active, created_by) VALUES (%s,%s,%s,true,%s)", (oid, CM[sym], role, TAG))
c.execute("INSERT INTO core.external_ids (entity_type, entity_id, source_system, source_id, match_confidence, created_by) VALUES ('OCCURRENCE',%s,'INTERZONA_CURATED_FACTS','Rubaya (library docs 447, 455)','MEDIUM',%s)", (oid, TAG))
if DRY:
    g.rollback(); print("DRY RUN - nothing written; would add occurrence", NAME)
else:
    g.commit(); print("added occurrence", oid, NAME, "- now run load_ucdp_ged_20261214.py --derive")
