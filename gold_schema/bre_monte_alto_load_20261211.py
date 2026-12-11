"""Brazilian Rare Earths (ASX: BRE) Monte Alto Stage 1 Feasibility Study (ASX 9 Dec 2026), library doc 735 (loaded by rag_ingest_manifest.py,
tag claude_library_20261211). This adds the structured data: a new occurrence + project, JORC 2012 resource rows (ultra-high-grade
resource, effective 13 Oct 2026) and fs_ facts, and links doc 735 and its chunks to the project.
Location: the study names only the municipalities (Jiquirica and Ubaira, Bahia); the point is the Jiquirica town centre,
position_accuracy TOWN_CENTROID - replace when a better location is known.
Usage: python -E bre_monte_alto_load_20261211.py [--dry | --undo]
"""
import os, sys, json, psycopg2
DRY, UNDO = "--dry" in sys.argv, "--undo" in sys.argv
TAG = "claude_report_summaries_bre_20261211"
DOC = 735
ROOT = "D:/CriticalMineralsDB/Documents/RAG/Ingest/tungsten_20261211"
HERE = os.path.dirname(os.path.abspath(__file__))
ENV = {}
for f in (os.path.join(HERE, "..", ".env"), r"C:\Users\dean\critical-minerals-ai\.env.local"):
    for l in open(f, encoding="utf-8"):
        l = l.strip()
        if l and not l.startswith("#") and "=" in l:
            k, v = l.split("=", 1); ENV.setdefault(k.strip(), v.strip().strip('"').strip("'"))
TARGET, OVERLAP, VERSION = 900, 100, "2026-10-08"

REE, U = 1123, 1102
NOTE = "Monte Alto ultra-high-grade resource (fresh CAB chevkinite/apatite-britholite + weathered MIN), cut-off >=1% TREO in an optimised pit shell; ERM (D. Williams, L. McGarry); contained TREO computed by Interzona from tonnes x grade"
RES = [
  (REE, "Indicated", 3.54, 10.71, "% TREO", 379.1, "kt TREO", NOTE + "; NdPr 17,590 ppm, Dy2O3 770, Tb4O7 140, U3O8 1,380 ppm; fresh 3.17 Mt at 10.42% + weathered 0.36 Mt at 13.23% (Figure 4, p22)"),
  (REE, "Inferred", 0.86, 6.43, "% TREO", 55.3, "kt TREO", NOTE + "; NdPr 10,500 ppm, U3O8 810 ppm (Figure 4, p22)"),
]
FACTS = [
  ("fs_initial_capex", 87, "US$M", "Stage 1 capex to first production US$87M incl. 25% contingency (ore sorter US$30M, infrastructure and rejects storage US$56M); concentrate export only. Later stages from the Aug 2026 Scoping Study (+-40%): Camacari refinery US$527M, acid plant US$351M (p1-3)"),
  ("fs_payback", 1.2, "years", "Payback from first concentrate sales: 1.2 years China market case (Argus China prices), 0.7 years US market case; run-rate operating free cash flow US$174M/yr (China) to US$327M/yr (US); no NPV or IRR reported for Stage 1 (p3)"),
  ("fs_mine_life", 2, "years", "Planned concentrate export period 2030-2031 (construction 2029), then all feed goes to the planned Camacari refinery; five-year production assessment 2030-2034; not a reserve-based mine life (no Ore Reserve) (p1-4)"),
  ("fs_price_assumption", 120, "US$/kg Nd2O3", "Argus China forecast Nd2O3 US$120/kg, Pr6O11 123, Dy2O3 433, Tb4O7 1,237; Argus US case 142 / 145 / 975 / 3,545; payability 45% of NdPr + DyTb (p3)"),
]
g = psycopg2.connect(host=ENV["LITHODAT_DB_HOST"], port=ENV["LITHODAT_DB_PORT"], dbname="interzona_cm", user=ENV["LITHODAT_DB_USER"], password=ENV["LITHODAT_DB_PASSWORD"])
c = g.cursor()
if UNDO:
    c.execute("DELETE FROM docs.extracted_facts WHERE document_id = %s AND fact_data->>'loaded_by' = %s", (DOC, TAG))
    c.execute("DELETE FROM core.resource_estimates WHERE created_by = %s", (TAG,))
    c.execute("UPDATE docs.document_chunks SET project_id = NULL, occurrence_id = NULL, jurisdiction_id = NULL WHERE document_id = %s", (DOC,))
    c.execute("UPDATE docs.documents SET project_id = NULL, occurrence_id = NULL, jurisdiction_id = NULL WHERE document_id = %s", (DOC,))
    c.execute("DELETE FROM core.projects WHERE created_by = %s", (TAG,))
    c.execute("DELETE FROM core.occurrence_commodities WHERE created_by = %s", (TAG,))
    c.execute("DELETE FROM core.occurrences WHERE created_by = %s", (TAG,))
    g.commit(); print("undone"); sys.exit()
c.execute("SELECT count(*) FROM core.occurrences WHERE created_by = %s", (TAG,)); assert c.fetchone()[0] == 0, "already loaded"
c.execute("SELECT title FROM docs.documents WHERE document_id = %s", (DOC,)); t = c.fetchone()[0]; assert "Monte Alto" in t, t
c.execute("""INSERT INTO core.occurrences (name, is_deposit, jurisdiction_id, geom, status, mineralization_style, comments, is_active, created_by, created_date, position_accuracy)
             VALUES ('Monte Alto (Brazilian Rare Earths)', true, 789, ST_SetSRID(ST_MakePoint(-39.5718, -13.2589), 4326), 'FEASIBILITY',
             'Ultra-high-grade rare earth mineralisation (chevkinite/apatite-britholite, monazite) with U, Nb, Sc; Rocha da Rocha REE province',
             'ADDED 2026-12-11 from the Brazilian Rare Earths Monte Alto Stage 1 Feasibility Study (ASX 9 Dec 2026, library doc 735). Municipalities of Jiquirica and Ubaira, Bahia; point is the Jiquirica town centre (approximate, no coordinates published). Owner Brazilian Rare Earths Ltd (ASX: BRE), 100%%. JORC 2012 resource effective 13 Oct 2026.',
             true, %s, now(), 'TOWN_CENTROID') RETURNING occurrence_id""", (TAG,))
occ = c.fetchone()[0]
c.execute("INSERT INTO core.occurrence_commodities (occurrence_id, commodity_id, commodity_role, is_active, created_by) VALUES (%s,%s,'PRIMARY',true,%s),(%s,%s,'SECONDARY',true,%s)", (occ, REE, TAG, occ, U, TAG))
c.execute("""INSERT INTO core.projects (company_id, name, jurisdiction_id, status, primary_commodity_id, geom, description, occurrence_id, asset_type, created_by)
             SELECT NULL, 'Monte Alto Rare Earths Project (Brazilian Rare Earths)', 789, 'DEVELOPMENT', %s, o.geom,
             'Brazilian Rare Earths Ltd (ASX: BRE). Stage 1 concentrate export operation (contract open pit, crushing, dry screening, ore sorting), first exports targeted early 2030; later feed for a planned Camacari (Bahia) refinery. Feasibility Study Dec 2026 prepared to a PFS standard; no Ore Reserve.',
             o.occurrence_id, 'PROJECT', %s FROM core.occurrences o WHERE o.occurrence_id = %s RETURNING project_id""", (REE, TAG, occ))
pid = c.fetchone()[0]
c.execute("UPDATE docs.documents SET project_id = %s, occurrence_id = %s, jurisdiction_id = 789 WHERE document_id = %s", (pid, occ, DOC))
c.execute("UPDATE docs.document_chunks SET project_id = %s, occurrence_id = %s, jurisdiction_id = 789 WHERE document_id = %s", (pid, occ, DOC))
for (cid, cls, t, gr, gu, cm, cmu, note) in RES:
    c.execute("""INSERT INTO core.resource_estimates (occurrence_id, commodity_id, classification, reporting_standard, effective_date, tonnage, tonnage_unit,
                 grade, grade_unit, contained_metal, contained_metal_unit, competent_person, source_document_id, is_active, created_by)
                 VALUES (%s,%s,%s,'JORC 2012','2026-10-13',%s,'Mt',%s,%s,%s,%s,%s,%s,true,%s)""", (occ, cid, cls, t, gr, gu, cm, cmu, note, DOC, TAG))
study = "Brazilian Rare Earths Monte Alto Stage 1 Feasibility Study (Dec 2026)"
for (ft, num, unit, txt) in FACTS:
    c.execute("""INSERT INTO docs.extracted_facts (document_id, occurrence_id, project_id, company_id, fact_type, fact_value_text, fact_value_numeric, fact_value_unit,
                 fact_data, extraction_confidence) VALUES (%s,%s,%s,NULL,%s,%s,%s,%s,%s,'HIGH')""",
              (DOC, occ, pid, ft, txt, num, unit, json.dumps({"study": study, "source": "BRE Monte Alto Stage 1 FS Dec 2026", "loaded_by": TAG})))
c.execute("""INSERT INTO docs.extracted_facts (document_id, occurrence_id, project_id, company_id, fact_type, fact_value_text, fact_data, extraction_confidence)
             VALUES (%s,%s,%s,NULL,'full_report_reference',%s,%s,'HIGH')""", (DOC, occ, pid, "https://www.asx.com.au/markets/trade-our-cash-market/announcements.bre", json.dumps({"study": study, "loaded_by": TAG})))
c.execute("SELECT commodities, country_name FROM core.occurrences WHERE occurrence_id = %s", (occ,)); print("occ", occ, c.fetchone(), "project", pid)
if DRY: g.rollback(); print("DRY - rolled back")
else: g.commit(); print("committed", len(RES), "resource rows,", len(FACTS) + 1, "facts")
