"""Uranium build-out load, 31 Dec 2026: 21 documents (own-words summaries), resources, study facts, notes, owners; six new projects and companies;
merges the duplicate PLS / Michelin / Roughrider projects; corrects two site positions. Spec: uranium_report_spec_build_20261231.py.
--dry makes every change in one transaction (without embeddings) and rolls back. --undo restores the old rows from uranium_report_backup_20261231.json.
Usage: python -E -X utf8 uranium_report_load_20261231.py [--dry | --undo]
"""
import os, re, sys, json, time, requests
from load_gbase_grids_20261222 import connect
DRY, UNDO = "--dry" in sys.argv, "--undo" in sys.argv
TAG, VERSION = "claude_report_summaries_uranium_20261231", "2026-10-08"
HERE = os.path.dirname(os.path.abspath(__file__)); BK = os.path.join(HERE, "uranium_report_backup_20261231.json")
ROOT = "D:/CriticalMineralsDB/Documents/RAG/Ingest/uranium_20261231"
S = json.load(open(os.path.join(HERE, "uranium_report_spec_20261231.json"), encoding="utf-8"))
URL = {k: v.strip() for k, v in (l.split(None, 1) for l in open(f"{ROOT}/_source_urls.txt", encoding="utf-8").read().split("\n") if l.strip())}
g, c = connect()
KEY = {"core.projects": "project_id", "core.occurrences": "occurrence_id", "core.project_ownership": "project_ownership_id"}
backup = []


def change(table, pk, **kw):
    """update named columns of one row and remember the old values"""
    geom = kw.pop("geom", None); cols = list(kw) + (["geom"] if geom else [])
    c.execute(f"SELECT {', '.join(x if x != 'geom' else 'ST_AsText(geom::geometry)' for x in cols)} FROM {table} WHERE {KEY[table]} = %s FOR UPDATE", (pk,))
    old = c.fetchone(); assert old, (table, pk)
    backup.append([table, pk, dict(zip(cols, [str(x) if x is not None and not isinstance(x, (int, bool, str)) else x for x in old]))])
    c.execute(f"UPDATE {table} SET " + ", ".join([f"{k} = %s" for k in kw] + (["geom = ST_SetSRID(ST_MakePoint(%s,%s),4326)"] if geom else [])) + f" WHERE {KEY[table]} = %s",
              list(kw.values()) + (list(geom) if geom else []) + [pk])
    assert c.rowcount == 1


if UNDO:
    c.execute("DELETE FROM docs.extracted_facts WHERE fact_data->>'loaded_by' = %s", (TAG,))
    for t in ("core.resource_estimates", "core.project_notes", "core.project_ownership"): c.execute(f"DELETE FROM {t} WHERE created_by = %s", (TAG,))
    c.execute("DELETE FROM docs.document_chunks WHERE document_id IN (SELECT document_id FROM docs.documents WHERE created_by = %s)", (TAG,))
    c.execute("DELETE FROM docs.documents WHERE created_by = %s", (TAG,))
    for table, pk, old in reversed(json.load(open(BK, encoding="utf-8"))):
        wkt = old.pop("geom", None)
        if old: c.execute(f"UPDATE {table} SET " + ", ".join(f"{k} = %s" for k in old) + f" WHERE {KEY[table]} = %s", list(old.values()) + [pk])
        if wkt: c.execute(f"UPDATE {table} SET geom = ST_GeomFromText(%s, 4326) WHERE {KEY[table]} = %s", (wkt, pk))
    c.execute("DELETE FROM core.projects WHERE created_by = %s", (TAG,)); c.execute("DELETE FROM core.companies WHERE created_by = %s", (TAG,))
    g.commit(); print("undone"); sys.exit()


def embed(t):
    key = os.environ.get("VOYAGE_API_KEY")
    if not key:
        for f in (os.path.join(HERE, "..", ".env"), r"C:\Users\dean\critical-minerals-ai\.env.local"):
            for l in open(f, encoding="utf-8"):
                if l.startswith("VOYAGE_API_KEY="): key = key or l.split("=", 1)[1].strip().strip("\"'")
    for a in range(4):
        try:
            r = requests.post("https://api.voyageai.com/v1/embeddings", headers={"Authorization": f"Bearer {key}"}, json={"input": t, "model": "voyage-3-large", "input_type": "document"}, timeout=180)
            r.raise_for_status(); return [d["embedding"] for d in r.json()["data"]]
        except Exception as e: print("embed retry", a, type(e).__name__); time.sleep(3 + 3 * a)
    raise RuntimeError("embedding failed")


c.execute("SELECT count(*) FROM docs.documents WHERE created_by = %s", (TAG,)); assert c.fetchone()[0] == 0, "already loaded"
COMP, PRJ = {}, {}
for k, (name, short, tick, exch, hq, typ) in S["companies"].items():
    c.execute("SELECT company_id, name FROM core.companies WHERE lower(name) = lower(%s) OR name ILIKE %s", (name, short + "%")); assert not c.fetchall(), name
    c.execute("INSERT INTO core.companies (name, short_name, ticker, exchange, hq_jurisdiction_id, company_type, primary_commodity_id, created_by) VALUES (%s,%s,%s,%s,%s,%s,1102,%s) RETURNING company_id",
              (name, short, tick, exch, hq, typ, TAG)); COMP["NEW:" + k] = c.fetchone()[0]
# duplicates: keep the record that holds the site, documents and ownership history
c.execute("SELECT description FROM core.projects WHERE project_id = 138"); d138 = c.fetchone()[0]
c.execute("SELECT description FROM core.projects WHERE project_id = 139"); d139 = c.fetchone()[0]
change("core.projects", 3448, name="Patterson Lake South (PLS)", description=d138, modified_by=TAG); change("core.project_ownership", 140, project_id=3448); change("core.project_ownership", 3558, is_active=False)
change("core.projects", 3269, description=d139, modified_by=TAG); change("core.project_ownership", 141, project_id=3269); change("core.project_ownership", 3370, is_active=False)
c.execute("SELECT description FROM core.projects WHERE project_id = 3438"); d = c.fetchone()[0]
change("core.projects", 3438, description=d + " NRCan Major Projects Inventory lists it as planned, capital cost C$755 million.", modified_by=TAG); change("core.project_ownership", 3694, is_active=False)
for p in (138, 139, 3579): change("core.projects", p, is_active=False, modified_by=TAG)
change("core.occurrences", 611635, is_active=False, modified_by=TAG)
# positions: Kayelekera (USGS record was ~580 km too far south; now at the USGS 'Plant near Kayelekera' point), Pinyon Plain (report p. coordinates)
c.execute("SELECT comments FROM core.occurrences WHERE occurrence_id = 1199642"); k0 = c.fetchone()[0]
c.execute("SELECT ST_X(geom::geometry), ST_Y(geom::geometry) FROM core.occurrences WHERE occurrence_id = 1198574"); kp = c.fetchone()
change("core.occurrences", 1199642, geom=kp, comments=k0 + " | Position corrected 31 Dec 2026: the published point (-15.125, 34.909) is at Kangankunde; now at the USGS 'Plant near Kayelekera' point.", modified_by=TAG)
c.execute("SELECT comments FROM core.occurrences WHERE occurrence_id = 578558"); p0 = c.fetchone()[0] or ""
change("core.occurrences", 578558, geom=(-112.09640, 35.88296), comments=(p0 + " | " if p0 else "") + "Position corrected 31 Dec 2026 to the project centre in the 2024 technical report (35 52 58.65 N, 112 5 47.05 W).", modified_by=TAG)
for i, comp, sh in S["ownfix"]: change("core.project_ownership", i, company_id=comp, share_pct=sh)
c.execute("SELECT description FROM core.projects WHERE project_id = 4208")
change("core.projects", 4208, company_id=COMP["NEW:isoenergy"], modified_by=TAG)
c.execute("INSERT INTO core.project_notes (project_id, kind, note, created_by) VALUES (4208,'study_status',%s,%s)",
          ("IsoEnergy owns the project since taking over Toro Energy in 2026. The Lake Maitland scoping study (Toro, May 2025) is not in the library, so no study figures are stored.", TAG))
tot = dict(rows=0, facts=0, notes=0, owners=0)
if not DRY: V = embed([f"[{d['title'][:90]}] Interzona summary (own words): {d['text']}" for d in S["docs"]])
for n, d in enumerate(S["docs"]):
    occ, comp = d["occ"], COMP.get(d["comp"], d["comp"])
    if d["prj"] == "NEW":
        c.execute("""INSERT INTO core.projects (company_id, name, jurisdiction_id, status, primary_commodity_id, geom, description, occurrence_id, asset_type, created_by)
                     SELECT %s,%s,jurisdiction_id,%s,1102,geom,%s,occurrence_id,'PROJECT',%s FROM core.occurrences WHERE occurrence_id=%s RETURNING project_id""",
                  (comp, d["pname"], d["pstat"], f"Uranium. Latest report in library: {d['title']}.", TAG, occ)); pid = c.fetchone()[0]
    elif str(d["prj"]).startswith("SAME:"): pid = PRJ[d["prj"][5:]]
    else:
        pid = d["prj"]; c.execute("SELECT occurrence_id, company_id FROM core.projects WHERE project_id=%s", (pid,)); o0, c0 = c.fetchone(); kw = {}
        if o0 is None: kw["occurrence_id"] = occ
        if c0 is None: kw["company_id"] = comp
        if pid == 4211: c.execute("SELECT ST_X(geom::geometry), ST_Y(geom::geometry) FROM core.occurrences WHERE occurrence_id=%s", (occ,)); kw["geom"] = c.fetchone()   # government list point is 42 km from the mine
        assert c0 in (None, comp) and o0 in (None, occ), (pid, o0, c0)
        if kw: change("core.projects", pid, modified_by=TAG, **kw)
    PRJ[d["file"]] = pid
    c.execute("SELECT jurisdiction_id FROM core.occurrences WHERE occurrence_id=%s", (occ,)); jur = c.fetchone()[0]
    c.execute("""INSERT INTO docs.documents (title, domain, document_type, company_id, project_id, occurrence_id, commodity_id, jurisdiction_id, publication_date, source_url, file_path, language, is_active, created_by)
                 VALUES (%s,'TECHNICAL_REPORT',%s,%s,%s,%s,1102,%s,%s,%s,%s,'en',true,%s) RETURNING document_id""",
              (d["title"], d["dtype"], comp, pid, occ, jur, d["pdate"], URL[d["file"]], f"{ROOT}/{d['file']}".replace("/", "\\"), TAG)); did = c.fetchone()[0]
    txt = f"[{d['title'][:90]}] Interzona summary (own words): {d['text']}"
    c.execute("""INSERT INTO docs.document_chunks (document_id, domain, chunk_index, content, token_count, embedding, embedding_model, embedding_version, section_type, company_id, project_id, occurrence_id, commodity_id, jurisdiction_id)
                 VALUES (%s,'TECHNICAL_REPORT',0,%s,%s,%s::vector,'voyage-3-large',%s,'BODY',%s,%s,%s,1102,%s)""",
              (did, txt, len(txt.split()), None if DRY else "[" + ",".join(f"{x:.6f}" for x in V[n]) + "]", VERSION, comp, pid, occ, jur))
    for r in d["rows"]:
        c.execute("""INSERT INTO core.resource_estimates (occurrence_id, commodity_id, classification, reporting_standard, effective_date, tonnage, tonnage_unit, grade, grade_unit, contained_metal, contained_metal_unit,
                     source_document_id, is_active, created_by, source_system, zone_name, comments) VALUES (%s,1102,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,true,%s,'COMPANY_STATEMENT',%s,%s)""",
                  (r["occ"] or occ, r["class"], r["standard"], r["eff"] or d["pdate"], r["t"], r["tu"], r["grade"], r["gu"], r["cont"], r["cu"], did, TAG, r["zone"],
                   r["note"] + ("" if r["eff"] else " [effective date not stated; report date used]")))
    study = d["title"].replace(" - Interzona summary (own words)", "")
    for x in d["facts"] + [{"type": "full_report_reference", "text": URL[d["file"]], "value": None, "unit": None}]:
        c.execute("""INSERT INTO docs.extracted_facts (document_id, occurrence_id, project_id, company_id, fact_type, fact_value_text, fact_value_numeric, fact_value_unit, fact_data, extraction_confidence)
                     VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,'HIGH')""", (did, occ, pid, comp, x["type"], x["text"], x["value"], x["unit"], json.dumps({"study": study, "loaded_by": TAG})))
    for kind, note in d["notes"]: c.execute("INSERT INTO core.project_notes (project_id, kind, note, source_document_id, created_by) VALUES (%s,%s,%s,%s,%s)", (pid, kind, note, did, TAG))
    for oc, owner, sh, yr in d["own"]:
        c.execute("INSERT INTO core.project_ownership (project_id, company_id, owner_name, share_pct, as_of_year, source_document_id, created_by) VALUES (%s,%s,%s,%s,%s,%s,%s)", (pid, COMP.get(oc, oc), owner, sh, yr, did, TAG))
    for k, v in (("rows", d["rows"]), ("facts", d["facts"]), ("notes", d["notes"]), ("owners", d["own"])): tot[k] += len(v)
# checks inside the transaction
c.execute("SELECT project_id, sum(share_pct) FROM core.project_ownership WHERE is_active AND project_id = ANY(%s) GROUP BY 1 HAVING sum(share_pct) > 100.01", (list(PRJ.values()) + [3269],)); assert not c.fetchall()
c.execute("SELECT project, company, left(latest_study,48), study_date, npv_posttax, npv_pretax, irr_posttax, initial_capex, price_case FROM core.v_project_latest_study WHERE project_id = ANY(%s) ORDER BY 1", (list(PRJ.values()),))
for r in c.fetchall(): print(" | ".join(str(x) for x in r))
c.execute("SELECT p.project_id, p.name, round(ST_Distance(p.geom::geography,o.geom::geography)/1000) FROM core.projects p JOIN core.occurrences o USING(occurrence_id) WHERE p.project_id = ANY(%s) AND p.geom IS NOT NULL", (list(PRJ.values()),)); print("project-site km", [r for r in c.fetchall() if r[2] and r[2] > 2])
print("TOTAL docs", len(S["docs"]), tot, "changed rows", len(backup), "new companies", len(COMP), "new projects", sum(d["prj"] == "NEW" for d in S["docs"]))
if DRY: g.rollback(); print("DRY: rolled back")
else: json.dump(backup, open(BK, "w", encoding="utf-8"), indent=1); g.commit(); print("COMMITTED")
