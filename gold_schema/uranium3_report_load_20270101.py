"""Uranium third batch, 1 Jan 2027: 18 own-words summaries, resources, study facts, notes, owners; four new projects, three new companies; sites for
three Australian projects; older Geoscience Australia rows switched off where the same deposit now has a company statement; SEC addresses for five
earlier summaries. Figures: uranium3_report_spec_20270101.py. --dry (default) = trial, rolled back; --run = save; --undo = restore."""
import json, os, re, sys
import pymupdf
import uranium3_report_spec_20270101 as S
from load_gbase_grids_20261222 import connect
MODE = sys.argv[1] if len(sys.argv) > 1 else "--dry"; assert MODE in ("--dry", "--run", "--undo")
TAG, VERSION = "claude_report_summaries_uranium3_20270101", "2026-10-08"
HERE = os.path.dirname(os.path.abspath(__file__)); BK = os.path.join(HERE, "uranium3_report_backup_20270101.json")
ROOT = "D:/CriticalMineralsDB/Documents/RAG/Ingest/uranium3_20270101"; PDF = "D:/CriticalMineralsDB/Documents/RAG/Ingest/uranium2_20261231/Paladin_AnnualReport_FY2026.pdf"
g, c = connect(); old = []; LAYERS = ("core.occurrence_water_risk", "core.occurrence_geology_map"); MOVED = [578318]
KEY = {"core.projects": "project_id", "core.occurrences": "occurrence_id", "core.project_ownership": "project_ownership_id", "core.resource_estimates": "resource_estimate_id", "docs.documents": "document_id", "docs.extracted_facts": "extracted_fact_id"}
def change(t, pk, xy=None, **kw):
    cols = list(kw) + (["geom"] if xy else [])
    c.execute(f"SELECT {', '.join('ST_AsText(geom::geometry)' if x == 'geom' else x for x in cols)} FROM {t} WHERE {KEY[t]}=%s FOR UPDATE", (pk,)); o = c.fetchone(); assert o, (t, pk)
    old.append([t, pk, {k: (float(v) if hasattr(v, "as_tuple") else v) for k, v in zip(cols, o)}])
    c.execute(f"UPDATE {t} SET " + ", ".join([f"{k}=%s" for k in kw] + (["geom=ST_SetSRID(ST_MakePoint(%s,%s),4326)"] if xy else [])) + f" WHERE {KEY[t]}=%s", list(kw.values()) + list(xy or ()) + [pk]); assert c.rowcount == 1
if MODE == "--undo":
    B = json.load(open(BK, encoding="utf-8"))
    c.execute("DELETE FROM docs.extracted_facts WHERE fact_data->>'loaded_by'=%s", (TAG,))
    for t in ("core.resource_estimates", "core.project_notes", "core.project_ownership"): c.execute(f"DELETE FROM {t} WHERE created_by=%s", (TAG,))
    c.execute("DELETE FROM docs.document_chunks WHERE document_id IN (SELECT document_id FROM docs.documents WHERE created_by=%s)", (TAG,)); c.execute("DELETE FROM docs.documents WHERE created_by=%s", (TAG,))
    for t, pk, o in reversed(B["rows"]):
        w = o.pop("geom", None)
        c.execute(f"UPDATE {t} SET " + ", ".join([f"{k}=%s" for k in o] + (["geom=ST_GeomFromText(%s,4326)"] if w else [])) + f" WHERE {KEY[t]}=%s", list(o.values()) + ([w] if w else []) + [pk])
    for t, rows in B["layers"].items():
        c.execute(f"DELETE FROM {t} WHERE occurrence_id = ANY(%s)", (MOVED,))
        for r in rows: c.execute(f"INSERT INTO {t} SELECT * FROM jsonb_populate_record(NULL::{t}, %s::jsonb)", (json.dumps(r),))
    c.execute("DELETE FROM core.projects WHERE created_by=%s", (TAG,)); c.execute("DELETE FROM core.companies WHERE created_by=%s", (TAG,)); g.commit(); print("UNDONE"); sys.exit()
c.execute("SELECT count(*) FROM docs.documents WHERE created_by=%s", (TAG,)); assert c.fetchone()[0] == 0, "already loaded"
# 1. every row and fact is checked against the source text first
SRC, NUM = {}, lambda v, dec: f"{v:,.{dec}f}"
def src(f):
    if f not in SRC:
        t = " ".join(p.get_text() for p in pymupdf.open(PDF)) if f == "Paladin" else open(f"{ROOT}/txt/{f}.txt", encoding="utf-8").read(); SRC[f] = re.sub(r"[\s|]+", " ", t)
    return SRC[f]
def forms(v):
    out = set()
    for d in range(5):
        if abs(round(v, d) - v) < 1e-9: out |= {NUM(v, d), NUM(v, d).lstrip("0")}
    return out
def seq(t, *vals):   # the figures must follow each other closely in the text
    return re.search(r"(?<![\d.,])" + r"[^\d]{1,8}".join("(?:" + "|".join(re.escape(x) for x in sorted(forms(v), key=len, reverse=True)) + ")" for v in vals) + r"(?![\d])", t)
LB = {"Mt": 2204.62262e6, "kt": 2.20462262e6, "k short tons": 2e6}; bad = 0
for d in S.DOCS:
    t = src(d.get("checkfile", d["file"]))
    for _, cl, z, tn, gr, m in d["rows"]:
        scale = {S.DEN: 1000, "NicholsRanch_TR_amended_2023.htm": 1000, "HorseshoeRaven_TRS_2022.htm": 1000, "DeweyBurdock_TRS_20250106.htm": 1000, "Churchrock_PEA_Release_20240111.htm": 1000}.get(d.get("checkfile", d["file"]), 1)
        mm = m * 1e6 if d["key"] in ("nichols", "horseshoe", "dewey", "churchrock") else m
        if d.get("checkfile", d["file"]) == S.DEN: mm = m * 1e3   # Denison prints thousand pounds
        ok = seq(t, round(tn * scale, 3), gr, round(mm)) if mm != m else seq(t, round(tn * scale, 3), gr, m)
        if d["key"] == "dewey": ok = all(any(x in t for x in forms(v)) for v in (round(tn * 1000), gr, round(mm)))
        calc = tn * LB[d["tu"]] * gr * (1e-6 if "ppm" in d["gu"] else .01) / 1e6; half = .5 * 10 ** -len(str(float(gr)).split('.')[1]) if 'ppm' not in d['gu'] else 2.5; tol = max(half / gr * calc + .06 if d.get('checkfile', d['file']) == S.DEN else 0, .12, (.09 if d["tu"] == "Mt" or gr < .12 else .05) * m)
        if not ok or abs(calc - m) > tol: bad += 1; print("CHECK", d["key"], cl, z, tn, gr, m, "found in text" if ok else "NOT FOUND", f"tonnage x grade = {calc:.2f}")
    for ty, v, u, x, need in d["facts"]:
        for n in need:
            if re.sub(r"\s+", " ", n) not in src(d["file"]): bad += 1; print("CHECK fact", d["key"], ty, n)
print("figures checked:", sum(len(d["rows"]) for d in S.DOCS), "resource rows,", sum(len(d["facts"]) for d in S.DOCS), "study figures; to look at:", bad)
# 2. companies, sites
COMP = {}
for k, (name, short, tick, exch, hq, typ) in S.COMPANIES.items():
    c.execute("SELECT company_id, name FROM core.companies WHERE lower(name)=lower(%s) OR name ILIKE %s", (name, short + "%")); assert not c.fetchall(), name
    c.execute("INSERT INTO core.companies (name, short_name, ticker, exchange, hq_jurisdiction_id, company_type, primary_commodity_id, created_by) VALUES (%s,%s,%s,%s,%s,%s,1102,%s) RETURNING company_id", (name, short, tick, exch, hq, typ, TAG)); COMP["NEW:" + k] = c.fetchone()[0]
def note_site(occ, add, xy=None, **kw):
    c.execute("SELECT comments FROM core.occurrences WHERE occurrence_id=%s", (occ,)); change("core.occurrences", occ, xy, comments=((c.fetchone()[0] or "") + " | " + add).strip(" |"), modified_by=TAG, **kw)
note_site(578318, "Position moved 1 Jan 2027 from the centre of Edgemont to 13 miles north-northwest of it, as the January 2025 technical report describes; still approximate (within about 5 km)", (-103.932, 43.471))
note_site(606557, "Status set to care and maintenance 1 Jan 2027: no production since 2016 (Cameco annual information form 2025)", status="CARE_AND_MAINTENANCE")
note_site(575357, "Status set to care and maintenance 1 Jan 2027: operations ceased in 2019 (Energy Fuels technical report, amended February 2023)", status="CARE_AND_MAINTENANCE")
note_site(315709, "Status set to past producer 1 Jan 2027: earlier underground mining only; now part of Laramide's planned Churchrock in-situ recovery project (release of January 2024)", status="PAST_PRODUCER")
change("core.projects", 3451, occurrence_id=S.MC, modified_by=TAG)
for i in S.GA_OLD: change("core.resource_estimates", i, is_active=False)
# 3. documents
vec = [None] * len(S.DOCS); txts = [f"[{d['title'][:90]}] Interzona summary (own words): {d['text']}" for d in S.DOCS]
if MODE == "--run":
    assert not bad, "figures to look at first"
    import requests
    key = os.environ.get("VOYAGE_API_KEY")
    for f in (os.path.join(HERE, "..", ".env"), r"C:\Users\dean\critical-minerals-ai\.env.local"):
        for l in open(f, encoding="utf-8"):
            if l.startswith("VOYAGE_API_KEY="): key = key or l.split("=", 1)[1].strip().strip("\"'")
    r = requests.post("https://api.voyageai.com/v1/embeddings", headers={"Authorization": f"Bearer {key}"}, json={"input": txts, "model": "voyage-3-large", "input_type": "document"}, timeout=120); r.raise_for_status()
    vec = ["[" + ",".join(f"{x:.6f}" for x in e["embedding"]) + "]" for e in r.json()["data"]]
URL = dict(l.split(None, 1) for l in open(f"{ROOT}/_source_urls.txt", encoding="utf-8").read().strip().split("\n")); URL["Paladin"] = S.URLP
PID, ids, tot = {}, {}, dict(rows=0, facts=0, notes=0, owners=0)
for d, tx, v in zip(S.DOCS, txts, vec):
    occ, comp, url = d["occ"], COMP.get(d["comp"], d["comp"]), URL[d["file"]].strip(); title = d["title"] + " - Interzona summary (own words)"
    if d["prj"] == "NEW":
        c.execute("""INSERT INTO core.projects (company_id, name, jurisdiction_id, status, primary_commodity_id, geom, description, occurrence_id, asset_type, created_by)
                     SELECT %s,%s,jurisdiction_id,%s,1102,geom,%s,occurrence_id,'PROJECT',%s FROM core.occurrences WHERE occurrence_id=%s RETURNING project_id""", (comp, d["pname"], d["status"], f"Uranium. Latest report in library: {d['title']}.", TAG, occ)); pid = c.fetchone()[0]
    else:
        pid = d["prj"]; c.execute("SELECT occurrence_id, company_id, status FROM core.projects WHERE project_id=%s", (pid,)); o0, c0, s0 = c.fetchone(); assert c0 == comp and o0 in (None, occ), (pid, o0, c0)
        kw = {}
        if o0 is None: kw["occurrence_id"] = occ
        if d.get("status") and d["status"] != s0: kw["status"] = d["status"]
        if kw: change("core.projects", pid, modified_by=TAG, **kw)
    PID[d["key"]] = pid
    c.execute("SELECT jurisdiction_id FROM core.occurrences WHERE occurrence_id=%s", (occ,)); jur = c.fetchone()[0]
    path = PDF if d["file"] == "Paladin" else f"{ROOT}/{d['file']}"
    c.execute("""INSERT INTO docs.documents (title, domain, document_type, company_id, project_id, occurrence_id, commodity_id, jurisdiction_id, publication_date, source_url, file_path, language, is_active, created_by)
                 VALUES (%s,'TECHNICAL_REPORT',%s,%s,%s,%s,1102,%s,%s,%s,%s,'en',true,%s) RETURNING document_id""", (title, d["dtype"], comp, pid, occ, jur, d["pdate"], url, path.replace("/", "\\"), TAG)); did = ids[d["key"]] = c.fetchone()[0]
    c.execute("""INSERT INTO docs.document_chunks (document_id, domain, chunk_index, content, token_count, embedding, embedding_model, embedding_version, section_type, company_id, project_id, occurrence_id, commodity_id, jurisdiction_id)
                 VALUES (%s,'TECHNICAL_REPORT',0,%s,%s,%s::vector,'voyage-3-large',%s,'BODY',%s,%s,%s,1102,%s)""", (did, tx, len(tx.split()), v, VERSION, comp, pid, occ, jur))
    for ro, cl, z, tn, gr, m in d["rows"]:
        rsv = cl in ("Proven", "Probable"); std = "JORC 2004" if z in d.get("old", ()) else d["std"]; mt = d["tu"] == "Mt"
        eff = "2026-10-16" if rsv else ("2013-09-06" if d["key"] == "waterbury" and z != "Huskie" else d["eff"])
        rel = "part of the resources" if rsv else ("resources include the ore reserves" if d["key"] == "tiris" else "no reserves stated" if d["key"] != "mcclean" else "resources only")
        c.execute("""INSERT INTO core.resource_estimates (occurrence_id, commodity_id, classification, reporting_standard, effective_date, tonnage, tonnage_unit, grade, grade_unit, contained_metal, contained_metal_unit,
                     source_document_id, is_active, created_by, source_system, zone_name, comments) VALUES (%s,1102,%s,%s,%s,%s,%s,%s,%s,%s,'Mlb U3O8',%s,true,%s,'COMPANY_STATEMENT',%s,%s)""",
                  (ro or occ, cl, std, eff, round(tn * 1000, 3) if mt else tn, "kt" if mt else d["tu"], gr, d["gu"], m, did, TAG, z, f"{z}; cut-off {'not stated here' if rsv or not d['cut'] else d['cut']}; basis 100%; {rel} ({d['page']})"))
    for ty, val, u, x, _ in d["facts"] + [("full_report_reference", None, None, url, None)]:
        c.execute("""INSERT INTO docs.extracted_facts (document_id, occurrence_id, project_id, company_id, fact_type, fact_value_text, fact_value_numeric, fact_value_unit, fact_data, extraction_confidence) VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,'HIGH')""",
                  (did, occ, pid, comp, ty, x, val, u, json.dumps({"study": d["title"], "loaded_by": TAG})))
    for k, n in d["notes"]: c.execute("INSERT INTO core.project_notes (project_id, kind, note, source_document_id, created_by) VALUES (%s,%s,%s,%s,%s)", (pid, k, n, did, TAG))
    for o in d["own"]:
        if o[0] == "fix": change("core.project_ownership", o[1], company_id=o[2], share_pct=o[3], source_document_id=did)
        else: c.execute("INSERT INTO core.project_ownership (project_id, company_id, owner_name, share_pct, as_of_year, source_document_id, created_by) VALUES (%s,%s,%s,%s,%s,%s,%s)", (pid, COMP.get(o[1], o[1]), o[2], o[3], o[4], did, TAG))
    for k, n in (("rows", d["rows"]), ("facts", d["facts"]), ("notes", d["notes"]), ("owners", d["own"])): tot[k] += len(n)
# 4. SEC addresses for five earlier summaries
for did, u in S.SEC.items():
    c.execute("SELECT source_url FROM docs.documents WHERE document_id=%s", (did,)); was = c.fetchone()[0]; change("docs.documents", did, source_url=u); print(f"address of document {did}: {was} -> SEC copy")
    c.execute("SELECT extracted_fact_id FROM docs.extracted_facts WHERE document_id=%s AND fact_type='full_report_reference'", (did,))
    for (i,) in c.fetchall(): change("docs.extracted_facts", i, fact_value_text=u)
    c.execute("SELECT count(*) FROM docs.document_chunks WHERE document_id=%s AND content ~* 'cameco\\.com|denisonmines\\.com'", (did,)); n = c.fetchone()[0]
    if n: print("   text still names the company site in", n, "part(s)")
layers = {}
for t in LAYERS:
    c.execute(f"SELECT row_to_json(x) FROM {t} x WHERE occurrence_id = ANY(%s)", (MOVED,)); layers[t] = [r[0] for r in c.fetchall()]; c.execute(f"DELETE FROM {t} WHERE occurrence_id = ANY(%s)", (MOVED,))
# 5. checks inside the transaction
P = list(PID.values())
c.execute("SELECT project_id, sum(share_pct) FROM core.project_ownership WHERE is_active AND project_id=ANY(%s) GROUP BY 1 HAVING sum(share_pct)>100.01", (P,)); assert not c.fetchall()
c.execute("SELECT project, company, study_date, npv_posttax, npv_pretax, irr_posttax, initial_capex, price_case FROM core.v_project_latest_study WHERE project_id=ANY(%s) ORDER BY 1", (P,)); [print("study:", " | ".join(str(x) for x in r)) for r in c.fetchall()]
c.execute("SELECT p.project_id, p.name, round(ST_Distance(p.geom::geography,o.geom::geography)/1000) FROM core.projects p JOIN core.occurrences o USING(occurrence_id) WHERE p.project_id=ANY(%s) AND p.geom IS NOT NULL", (P,)); print("project to site, km, over 2:", [r for r in c.fetchall() if r[2] and r[2] > 2])
c.execute("""SELECT p.name, p.status, o.name, o.status, count(r.*), round(sum(r.contained_metal) FILTER (WHERE r.classification IN ('Measured','Indicated')),1), round(sum(r.contained_metal) FILTER (WHERE r.classification='Inferred'),1) FROM core.projects p JOIN core.occurrences o USING(occurrence_id)
             JOIN docs.documents d ON d.project_id=p.project_id AND d.created_by=%s JOIN core.resource_estimates r ON r.source_document_id=d.document_id GROUP BY 1,2,3,4 ORDER BY 1""", (TAG,)); [print("project:", " | ".join(str(x) for x in r)) for r in c.fetchall()]
c.execute("SELECT name, company_id FROM core.companies WHERE created_by=%s", (TAG,)); print("new companies:", [r[0] for r in c.fetchall()])
print("TOTAL documents", len(S.DOCS), tot, "| records changed", len(old), "| new projects", sum(d["prj"] == "NEW" for d in S.DOCS))
if MODE == "--run": json.dump({"rows": old, "layers": layers}, open(BK, "w", encoding="utf-8"), indent=1, default=str); g.commit(); print("SAVED", ids)
else: g.rollback(); print("TRIAL RUN: nothing saved")
