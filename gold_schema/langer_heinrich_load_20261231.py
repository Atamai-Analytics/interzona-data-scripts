"""Langer Heinrich (Paladin annual report 2026): own-words summary, resources and reserves at 30 June 2026, notes, site link and position.
Also corrects the map point of Budennovskoye 2 (Karatau mine), misread from the IAEA map. --dry = trial, --run = save, --undo = restore."""
import json, os, re, sys
import pymupdf
from load_gbase_grids_20261222 import connect
MODE = sys.argv[1] if len(sys.argv) > 1 else "--dry"; assert MODE in ("--dry", "--run", "--undo")
TAG, VERSION = "claude_report_summaries_uranium2_20261231", "2026-10-08"
HERE = os.path.dirname(os.path.abspath(__file__)); BK = os.path.join(HERE, "langer_heinrich_backup_20261231.json")
PDF = "D:/CriticalMineralsDB/Documents/RAG/Ingest/uranium2_20261231/Paladin_AnnualReport_FY2026.pdf"
URL = "https://announcements.asx.com.au/asxpdf/20260826/pdf/07374q7yc9qjxs.pdf"
PRJ, OCC, KAR, NB = 137, 1199719, 1274182, 1274185
g, c = connect(); KEY = {"core.projects": "project_id", "core.occurrences": "occurrence_id", "core.iaea_uranium_deposits": "udepo_id"}; old = []
def change(t, pk, xy=None, **kw):
    cols = list(kw) + (["geom"] if xy else [])
    c.execute(f"SELECT {', '.join('ST_AsText(geom::geometry)' if x == 'geom' else x for x in cols)} FROM {t} WHERE {KEY[t]}=%s FOR UPDATE", (pk,)); o = c.fetchone(); assert o
    old.append([t, pk, {k: (float(v) if hasattr(v, "as_tuple") else v) for k, v in zip(cols, o)}])
    c.execute(f"UPDATE {t} SET " + ", ".join([f"{k}=%s" for k in kw] + (["geom=ST_SetSRID(ST_MakePoint(%s,%s),4326)"] if xy else [])) + f" WHERE {KEY[t]}=%s", list(kw.values()) + list(xy or ()) + [pk]); assert c.rowcount == 1
LAYERS = ("core.occurrence_water_risk", "core.occurrence_geology_map")
if MODE == "--undo":
    B = json.load(open(BK, encoding="utf-8"))
    c.execute("DELETE FROM docs.extracted_facts WHERE fact_data->>'loaded_by'=%s", (TAG,))
    for t in ("core.resource_estimates", "core.project_notes"): c.execute(f"DELETE FROM {t} WHERE created_by=%s", (TAG,))
    c.execute("DELETE FROM docs.document_chunks WHERE document_id IN (SELECT document_id FROM docs.documents WHERE created_by=%s)", (TAG,)); c.execute("DELETE FROM docs.documents WHERE created_by=%s", (TAG,))
    for t, pk, o in reversed(B["rows"]):
        w = o.pop("geom", None)
        c.execute(f"UPDATE {t} SET " + ", ".join([f"{k}=%s" for k in o] + (["geom=ST_GeomFromText(%s,4326)"] if w else [])) + f" WHERE {KEY[t]}=%s", list(o.values()) + ([w] if w else []) + [pk])
    for t, rows in B["layers"].items():
        c.execute(f"DELETE FROM {t} WHERE occurrence_id = ANY(%s)", ([OCC, KAR],))
        for r in rows: c.execute(f"INSERT INTO {t} SELECT * FROM jsonb_populate_record(NULL::{t}, %s::jsonb)", (json.dumps(r),))
    g.commit(); print("UNDONE"); sys.exit()
c.execute("SELECT count(*) FROM docs.documents WHERE created_by=%s", (TAG,)); assert c.fetchone()[0] == 0, "already loaded"
# figures: (class, zone, Mt, ppm, Mlb), each must appear in this order on its page of the report
RES = [("Measured", "In-situ", 67.6, 449, 66.9), ("Measured", "ROM stockpiles", 0.1, 485, 0.1), ("Measured", "Low-grade stockpiles", 27.3, 314, 18.9), ("Indicated", "In-situ", 23.1, 375, 19.1), ("Inferred", "In-situ", 11.0, 347, 8.4)]
RSV = [("Proven", "In-situ", 39.2, 490, 42.4), ("Probable", "In-situ", 10.4, 451, 10.3), ("Proven", "Stockpiles", 24.7, 326, 17.7)]
D = pymupdf.open(PDF); sq = lambda i: re.sub(r"\s+", " ", D[i - 1].get_text()); p37, p40, p21, p102 = map(sq, (37, 40, 21, 102))
LAB = {"ROM stockpiles": "ROM stockpiles", "Low-grade stockpiles": "LG stockpiles"}
for rows, page, no in ((RES, p37, 37), (RSV, p40, 40)):
    for cl, z, t, gr, m in rows:
        s = (LAB.get(z) or f"{'Proved' if cl == 'Proven' else cl} {z}") + f" {t} {gr} {m} "; assert s in page, s
        calc = t * gr * 2.20462 / 1000; print(f"p{no} {cl:10s}{z:22s}{t:6} Mt {gr:4} ppm {m:5} Mlb  (tonnage x grade = {calc:.1f})"); assert abs(calc - m) < max(.15, .012 * m), s
assert "Total Measured 95.0 410 85.9" in p37 and "Total 74.3 430 70.4" in p40
print("sums: measured", round(sum(r[2] for r in RES[:3]), 1), "/ 95.0 Mt,", round(sum(r[4] for r in RES[:3]), 1), "/ 85.9 Mlb; reserves", round(sum(r[2] for r in RSV), 1), "/ 74.3 Mt,", round(sum(r[4] for r in RSV), 1), "/ 70.4 Mlb")
for x in ("produced Mlb 4.82", "sold Mlb 4.35", "US$/lb 70.0", "US$/lb 43.3", "ppm 498", "recovery % 90", "processed Mt 4.76", "Total ore mined2 Mt 6.09", "75% interest"): assert x in p21, x
assert "4.82Mlb (FY2025: 3.0Mlb)" in p102
i = p102.index("Cost of Production was US$43.3/lb"); fy25 = re.search(r"FY2025: US\$([\d.]+)/lb", p102[i:i + 120]); print("cost a year earlier in the report:", fy25 and fy25[1]); assert fy25 and fy25[1] == "40.2"
TITLE = "Paladin Energy - Annual Report 2026: Langer Heinrich Mine, reserves, resources and operating results (year to 30 June 2026) - Interzona summary (own words)"
TEXT = ("Langer Heinrich is an open-pit uranium mine with an alkaline leach plant in Namibia. Paladin Energy owns 75%; CNNC Overseas Limited (CNOL) holds the other 25%. Commercial production restarted in March 2024 and the ramp-up was finished in the year to 30 June 2026. "
 "Results for that year, 100% basis: 4.82 million lb of U3O8 produced, up from 3.0 million lb the year before; 6.09 Mt of ore mined plus 18.32 Mt of waste; 4.76 Mt treated at 498 ppm with 90% recovery; 4.35 million lb sold at an average of US$70.0/lb. The company's 'cost of production' was US$43.3/lb (US$40.2/lb a year earlier). This is the company's own measure, not an accounting standard figure and not an all-in sustaining cost. "
 "Ore reserves at 30 June 2026, 100% basis, 250 ppm cut-off: 74.3 Mt at 430 ppm for 70.4 million lb U3O8, down 7.1 million lb in a year. Proved in-situ 42.4, probable in-situ 10.3 and proved stockpiles 17.7 million lb. "
 "Resources, which include the reserves, 200 ppm cut-off (180 ppm for the low-grade stockpiles): measured 95.0 Mt at 410 ppm for 85.9 million lb, indicated 23.1 Mt at 375 ppm for 19.1 million lb, inferred 11.0 Mt at 347 ppm for 8.4 million lb. "
 "The falls come from mining, from ground lost under a new tailings facility (TSF6) and from writing off the rest of the MG3 stockpile as unrecoverable. The ore also contains vanadium (measured 27.8 million lb V2O5 at 133 ppm), but no vanadium reserve is stated. "
 "The report gives no net present value and no mine life for Langer Heinrich; the estimates still rest on the restart plan of 4 November 2021. Full report: Paladin Energy Annual Report 2026, pages 19-20 and 35-38.")
NOTES = [("basis", "All figures are on a 100% basis; Paladin's share is 75%. Year to 30 June 2026 (Paladin annual report 2026): 4.82 Mlb U3O8 produced (3.0 Mlb a year earlier), 4.76 Mt treated at 498 ppm, 90% recovery, 4.35 Mlb sold at US$70.0/lb. Cost of production US$43.3/lb (US$40.2/lb a year earlier) is the company's own measure, NOT an all-in sustaining cost: do not compare it directly with other mines' AISC."),
         ("basis", "Reserve total at 30 June 2026: 74.3 Mt at 430 ppm, 70.4 Mlb U3O8 (Proven + Probable, including 24.7 Mt of stockpiles). Resources include the reserves: never add them."),
         ("study_status", "Operating mine. No NPV, IRR or mine life is given in the 2026 annual report. The estimates rest on the restart plan of 4 November 2021, which predates the restart."),
         ("caution", "Reserves fell 7.1 Mlb in the year to June 2026, more than the 4.82 Mlb produced: besides mining and processing, ground was lost under the TSF6 tailings facility and the remaining MG3 stockpile was written off as unrecoverable.")]
c.execute("SELECT jurisdiction_id FROM core.occurrences WHERE occurrence_id=%s", (OCC,)); jur = c.fetchone()[0]
c.execute("SELECT company_id FROM core.projects WHERE project_id=%s", (PRJ,)); comp = c.fetchone()[0]
vec = None
if MODE == "--run":
    import requests
    key = os.environ.get("VOYAGE_API_KEY")
    for f in (os.path.join(HERE, "..", ".env"), r"C:\Users\dean\critical-minerals-ai\.env.local"):
        for l in open(f, encoding="utf-8"):
            if l.startswith("VOYAGE_API_KEY="): key = key or l.split("=", 1)[1].strip().strip("\"'")
    r = requests.post("https://api.voyageai.com/v1/embeddings", headers={"Authorization": f"Bearer {key}"}, json={"input": [TEXT], "model": "voyage-3-large", "input_type": "document"}, timeout=90); r.raise_for_status()
    vec = "[" + ",".join(f"{x:.6f}" for x in r.json()["data"][0]["embedding"]) + "]"
c.execute("""INSERT INTO docs.documents (title, domain, document_type, company_id, project_id, occurrence_id, commodity_id, jurisdiction_id, publication_date, source_url, file_path, language, is_active, created_by)
             VALUES (%s,'TECHNICAL_REPORT','Annual report (summary)',%s,%s,%s,1102,%s,'2026-08-26',%s,%s,'en',true,%s) RETURNING document_id""", (TITLE, comp, PRJ, OCC, jur, URL, PDF.replace("/", "\\"), TAG)); did = c.fetchone()[0]
txt = f"[{TITLE[:90]}] Interzona summary (own words): {TEXT}"
c.execute("""INSERT INTO docs.document_chunks (document_id, domain, chunk_index, content, token_count, embedding, embedding_model, embedding_version, section_type, company_id, project_id, occurrence_id, commodity_id, jurisdiction_id)
             VALUES (%s,'TECHNICAL_REPORT',0,%s,%s,%s::vector,'voyage-3-large',%s,'BODY',%s,%s,%s,1102,%s)""", (did, txt, len(txt.split()), vec, VERSION, comp, PRJ, OCC, jur))
for rows, cut, pg in ((RES, 200, 35), (RSV, 250, 38)):
    for cl, z, t, gr, m in rows:
        cu = 180 if z == "Low-grade stockpiles" else cut
        c.execute("""INSERT INTO core.resource_estimates (occurrence_id, commodity_id, classification, reporting_standard, effective_date, tonnage, tonnage_unit, grade, grade_unit, contained_metal, contained_metal_unit, cutoff_grade, cutoff_grade_unit,
                     source_document_id, is_active, created_by, source_system, zone_name, comments) VALUES (%s,1102,%s,'JORC 2012','2026-06-30',%s,'kt',%s,'ppm U3O8',%s,'Mlb U3O8',%s,'ppm U3O8',%s,true,%s,'COMPANY_STATEMENT',%s,%s)""",
                  (OCC, cl, round(t * 1000), gr, m, cu, did, TAG, z, f"{z}; cut-off {cu} ppm U3O8; basis 100%; " + ("resources include the reserves" if rows is RES else "part of the resources") + f" (report page {pg})"))
for k, n in NOTES: c.execute("INSERT INTO core.project_notes (project_id, kind, note, source_document_id, created_by) VALUES (%s,%s,%s,%s,%s)", (PRJ, k, n, did, TAG))
c.execute("""INSERT INTO docs.extracted_facts (document_id, occurrence_id, project_id, company_id, fact_type, fact_value_text, fact_data, extraction_confidence) VALUES (%s,%s,%s,%s,'full_report_reference',%s,%s,'HIGH')""", (did, OCC, PRJ, comp, URL, json.dumps({"loaded_by": TAG})))
# positions
c.execute("SELECT ST_X(p), ST_Y(p) FROM (SELECT ST_PointOnSurface(geom::geometry) p FROM core.mine_footprints WHERE footprint_id=28710) q"); lx, ly = c.fetchone()
c.execute("SELECT comments FROM core.occurrences WHERE occurrence_id=%s", (OCC,)); cm = c.fetchone()[0]
change("core.occurrences", OCC, (lx, ly), status="PRODUCER", comments=cm + " | Position corrected 31 Dec 2026 from 23.6000 S, 15.2333 E to the satellite-mapped mine outline (Xu et al., footprint 28710); status set to producer from Paladin's 2026 annual report", modified_by=TAG)
change("core.projects", PRJ, occurrence_id=OCC, modified_by=TAG)
c.execute("SELECT lon, lat FROM core.occurrences WHERE occurrence_id=%s", (NB,)); kx, ky = map(float, c.fetchone())
c.execute("SELECT comments FROM core.occurrences WHERE occurrence_id=%s", (KAR,)); cm = c.fetchone()[0]
fix = "Position corrected 31 Dec 2026: the first reading (42.3464 N, 67.9176 E) was 240 km from the other blocks of the same deposit; now placed at Budennovskoye 1, 3 & 4, so approximate (block 2 is part of that deposit)"
change("core.occurrences", KAR, (kx, ky), comments=cm + " | " + fix, modified_by=TAG)
change("core.iaea_uranium_deposits", 1542, (kx, ky), lat=ky, lon=kx)
change("core.projects", 15, occurrence_id=KAR, modified_by=TAG)
layers = {}
for t in LAYERS:
    c.execute(f"SELECT row_to_json(x) FROM {t} x WHERE occurrence_id = ANY(%s)", ([OCC, KAR],)); layers[t] = [r[0] for r in c.fetchall()]
    c.execute(f"DELETE FROM {t} WHERE occurrence_id = ANY(%s)", ([OCC, KAR],)); print(t, "old rows removed for refilling", c.rowcount)
c.execute("SELECT occurrence_id, name, status, round(lat::numeric,4), round(lon::numeric,4), country_name FROM core.occurrences WHERE occurrence_id = ANY(%s)", ([OCC, KAR, NB],)); [print("site", r) for r in c.fetchall()]
c.execute("SELECT project_id, name, occurrence_id FROM core.projects WHERE is_active AND occurrence_id = ANY(%s)", ([OCC, KAR],)); print("projects on these sites", c.fetchall())
print("document", 1, "| rows", len(RES) + len(RSV), "| notes", len(NOTES), "| records changed", len(old))
if MODE == "--run": json.dump({"rows": old, "layers": layers}, open(BK, "w", encoding="utf-8"), indent=1, default=str); g.commit(); print("SAVED as document", did)
else: g.rollback(); print("TRIAL RUN: nothing saved")
