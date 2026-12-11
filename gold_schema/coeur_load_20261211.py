"""Coeur Mining 2025 10-K (library doc 744, OCR) + Rochester NI 43-101 2020 (doc 745): structured data.
- Projects (MINE, PRODUCER, company 601) for Palmarejo, Las Chispas, Rochester, Kensington, Wharf on MRDS occurrences;
  Palmarejo and Las Chispas occurrences set to PRODUCER (were PAST_PRODUCER).
- S-K 1300 Proven / Probable reserve rows at 31 Dec 2025 (gold for 5 mines, silver for 3), source doc 744.
  OCR check: Palmarejo proven tonnage is 5,138 kt (the gold table OCR read 5,183; only 5,138 matches both table totals).
- Doc 744 linked to company 601; doc 745 to Rochester. No fs_ facts (2020 Rochester economics are superseded).
Usage: python -E coeur_load_20261211.py [--dry | --undo]
"""
import os, sys, psycopg2
DRY, UNDO = "--dry" in sys.argv, "--undo" in sys.argv
TAG = "claude_report_summaries_coeur_20261211"
ROOT = "D:/CriticalMineralsDB/Documents/RAG/Ingest/tungsten_20261211"
HERE = os.path.dirname(os.path.abspath(__file__))
ENV = {}
for f in (os.path.join(HERE, "..", ".env"), r"C:\Users\dean\critical-minerals-ai\.env.local"):
    for l in open(f, encoding="utf-8"):
        l = l.strip()
        if l and not l.startswith("#") and "=" in l:
            k, v = l.split("=", 1); ENV.setdefault(k.strip(), v.strip().strip('"').strip("'"))
TARGET, OVERLAP, VERSION = 900, 100, "2026-10-08"

AU, AG, CO = 1116, 1115, 601
MINES = {"Palmarejo": 348306, "Las Chispas": 347762, "Rochester": 574701, "Kensington": 303089, "Wharf": 566414}
DESC = {"Palmarejo": "Underground gold-silver mine, Chihuahua, Mexico (Franco-Nevada gold stream)",
        "Las Chispas": "Underground silver-gold mine, Sonora, Mexico (acquired with SilverCrest, 2025)",
        "Rochester": "Open-pit heap-leach silver-gold mine incl. Nevada Packard and Lincoln Hill, Pershing County, Nevada",
        "Kensington": "Underground gold mine, near Juneau, Alaska",
        "Wharf": "Open-pit heap-leach gold mine, Lawrence County, South Dakota"}
# (mine, commodity, class, kt, grade g/t, koz)
R = [("Palmarejo", AU, "Proven", 5138, 1.79, 295), ("Palmarejo", AU, "Probable", 13927, 1.41, 632),
     ("Las Chispas", AU, "Proven", 981, 4.19, 132), ("Las Chispas", AU, "Probable", 2240, 2.28, 164),
     ("Rochester", AU, "Proven", 402556, 0.09, 1162), ("Rochester", AU, "Probable", 45100, 0.12, 171),
     ("Kensington", AU, "Proven", 1539, 5.92, 293), ("Kensington", AU, "Probable", 1297, 6.07, 253),
     ("Wharf", AU, "Proven", 20334, 0.73, 477), ("Wharf", AU, "Probable", 34727, 0.69, 773),
     ("Palmarejo", AG, "Proven", 5138, 117.11, 19344), ("Palmarejo", AG, "Probable", 13927, 100.44, 44973),
     ("Las Chispas", AG, "Proven", 981, 442.91, 13973), ("Las Chispas", AG, "Probable", 2240, 198.50, 14293),
     ("Rochester", AG, "Proven", 402556, 12.81, 165799), ("Rochester", AG, "Probable", 45100, 11.04, 16014)]
NOTE = "Coeur 2025 10-K reserve table (p37 of report, OCR); S-K 1300, company technical staff; prices US$2,200/oz Au, US$26.00/oz Ag; 100%% owned; point of reference delivered to process facility"
assert abs(sum(r[3] for r in R if r[1] == AU and r[2] == "Probable") - 97291) < 3 and abs(sum(r[3] for r in R if r[1] == AG and r[2] == "Proven") - 408675) < 3
g = psycopg2.connect(host=ENV["LITHODAT_DB_HOST"], port=ENV["LITHODAT_DB_PORT"], dbname="interzona_cm", user=ENV["LITHODAT_DB_USER"], password=ENV["LITHODAT_DB_PASSWORD"])
c = g.cursor()
if UNDO:
    c.execute("DELETE FROM core.resource_estimates WHERE created_by = %s", (TAG,))
    c.execute("UPDATE docs.documents SET company_id = NULL, project_id = NULL, occurrence_id = NULL WHERE document_id IN (744, 745)")
    c.execute("UPDATE docs.document_chunks SET company_id = NULL, project_id = NULL, occurrence_id = NULL WHERE document_id IN (744, 745)")
    c.execute("DELETE FROM core.projects WHERE created_by = %s", (TAG,))
    c.execute("UPDATE core.occurrences SET status = 'PAST_PRODUCER', modified_by = NULL WHERE occurrence_id IN (348306, 347762) AND modified_by = %s", (TAG,))
    g.commit(); print("undone"); sys.exit()
c.execute("SELECT count(*) FROM core.projects WHERE created_by = %s", (TAG,)); assert c.fetchone()[0] == 0, "already loaded"
c.execute("SELECT document_id, title FROM docs.documents WHERE document_id IN (744, 745) ORDER BY 1"); t = c.fetchall()
assert "Coeur" in t[0][1] and "Rochester" in t[1][1], t
c.execute("UPDATE core.occurrences SET status = 'PRODUCER', modified_by = %s, modified_date = now() WHERE occurrence_id IN (348306, 347762)", (TAG,))
PID = {}
for m, occ in MINES.items():
    c.execute("""INSERT INTO core.projects (company_id, name, jurisdiction_id, status, primary_commodity_id, geom, description, occurrence_id, asset_type, created_by)
                 SELECT %s, %s, o.jurisdiction_id, 'PRODUCER', %s, o.geom, %s, o.occurrence_id, 'MINE', %s FROM core.occurrences o WHERE o.occurrence_id = %s RETURNING project_id""",
              (CO, f"{m} Mine (Coeur Mining)", AG if m in ("Rochester", "Las Chispas") else AU, "Coeur Mining, Inc. 100%. " + DESC[m] + ". 2025 reserves from the 2025 10-K (library doc 744).", TAG, occ))
    PID[m] = c.fetchone()[0]
for (m, cid, cls, kt, gr, koz) in R:
    c.execute("""INSERT INTO core.resource_estimates (occurrence_id, commodity_id, classification, reporting_standard, effective_date, tonnage, tonnage_unit,
                 grade, grade_unit, contained_metal, contained_metal_unit, competent_person, source_document_id, is_active, created_by)
                 VALUES (%s,%s,%s,'S-K 1300','2025-12-31',%s,'Mt',%s,%s,%s,%s,%s,744,true,%s)""",
              (MINES[m], cid, cls, round(kt / 1000, 3), gr, "g/t Au" if cid == AU else "g/t Ag", koz, "koz Au" if cid == AU else "koz Ag", NOTE.replace("%%", "%"), TAG))
c.execute("UPDATE docs.documents SET company_id = %s WHERE document_id = 744", (CO,))
c.execute("UPDATE docs.document_chunks SET company_id = %s WHERE document_id = 744", (CO,))
c.execute("UPDATE docs.documents SET company_id = %s, project_id = %s, occurrence_id = %s WHERE document_id = 745", (CO, PID["Rochester"], MINES["Rochester"]))
c.execute("UPDATE docs.document_chunks SET company_id = %s, project_id = %s, occurrence_id = %s WHERE document_id = 745", (CO, PID["Rochester"], MINES["Rochester"]))
print("projects", PID, "rows", len(R))
if DRY: g.rollback(); print("DRY - rolled back")
else: g.commit(); print("committed")
