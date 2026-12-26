"""Australian Resources and Energy Major Projects 2026 (Department of Industry, Science and Resources; CC BY 4.0; data as at 31 October 2026).
Approved by the user 26 Dec 2026 after the review workbook data/au_major_projects_match_20261226.xlsx.
 - core.au_major_projects: all 455 rows as published, linked to core.projects where matched (match_type same / part / new)
 - 94 new core.projects (stage blank where the file only says 'Publicly announced')
 - three corrections: Tabba Tabba -> DEVELOPMENT, Balranald -> PRODUCER, Caravel Copper moved from a gold prospect of the same name
   (occurrence 817611) to Bindi (814796) together with its document, text chunks, extracted facts and 21 resource rows
  python -X utf8 load_au_major_projects_2026.py --dry | (none) | --undo"""
import json, os, re, sys
import openpyxl
from psycopg2.extras import execute_values
from load_gbase_grids_20261222 import connect
sys.stdout.reconfigure(encoding="utf-8")
HERE = os.path.dirname(os.path.abspath(__file__)); TAG = "claude_au_major_projects_20261226"; SRC = "AU_MAJOR_PROJECTS_2026"
XLSX = "D:/CriticalMineralsDB/Australia/resources-and-energy-major-projects-2026-data.xlsx"
WRONG, RIGHT, CARAVEL = 817611, 814796, 3685
MOVED = ["core.resource_estimates", "docs.documents", "docs.document_chunks", "docs.extracted_facts"]
con, c = connect(); c.execute("SET lock_timeout='15s'")
def one(s, a=None): c.execute(s, a); return c.fetchone()[0]
def move(a, b):
    for t in MOVED:
        w = "source_document_id=788" if t == "core.resource_estimates" else "document_id=788"
        c.execute(f"UPDATE {t} SET occurrence_id=%s WHERE occurrence_id=%s AND {w}", (b, a)); print("  moved", t, c.rowcount)
    c.execute("UPDATE core.conflict_proximity SET occurrence_id=%s WHERE site_type='project' AND site_id=%s AND occurrence_id=%s", (b, CARAVEL, a))
    c.execute("UPDATE core.projects SET occurrence_id=%s, geom=(SELECT ST_SetSRID(ST_MakePoint(lon,lat),4326) FROM core.occurrences WHERE occurrence_id=%s), modified_by=%s, modified_date=now() WHERE project_id=%s AND occurrence_id=%s",
              (b, b, TAG if b == RIGHT else None, CARAVEL, a)); assert c.rowcount == 1
def end():
    if "--dry" in sys.argv: con.rollback(); print("DRY - rolled back")
    else: con.commit(); print("COMMITTED")
    sys.exit()
before = one("SELECT count(*) FROM core.projects")
if "--undo" in sys.argv:
    c.execute("DROP TABLE core.au_major_projects"); c.execute("DELETE FROM core.projects WHERE created_by=%s", (TAG,)); print("projects removed", c.rowcount)
    for p, s in ((727, "EXPLORATION"), (126, "DEVELOPMENT")): c.execute("UPDATE core.projects SET status=%s, modified_by=NULL, modified_date=now() WHERE project_id=%s AND modified_by=%s", (s, p, TAG))
    move(RIGHT, WRONG); c.execute("DELETE FROM core.data_sources WHERE source_system=%s", (SRC,)); end()

# --- read the file
H, P = None, []
for r in openpyxl.load_workbook(XLSX, read_only=True, data_only=True)["Consolidated"].iter_rows(values_only=True):
    if H is None:
        if "Project" in r: H = [str(x).strip() if x else None for x in r]
        continue
    d = {h: v for h, v in zip(H, r) if h}
    if d.get("Project"): P.append(d)
assert len(P) == 455
txt = lambda v: None if v is None or str(v).strip() == "" else str(v).strip()
def num(v, zero_ok=False):
    v = txt(v)
    if v is None or not re.fullmatch(r"-?\d+(\.\d+)?", v): return None
    return float(v) if float(v) != 0 or zero_ok else None
J = json.load(open(f"{HERE}/data/au_major_projects_match_20261226.json", encoding="utf-8"))
MATCH = {r: (rel, ids) for r, rel, ids in J["match"]}; NEW = [g for g in J["new"] if g["scope"] == "ADD"]; OUT = {r for g in J["new"] if g["scope"] != "ADD" for r in g["rows"]}
assert len(MATCH) == 112 and len(NEW) == 94 and len(OUT) == 110

# --- new projects
NAME = {328: "Dover Castle Tin Project", 66: "Cadia Copper-Gold Operation - tailings extension", 5: "Aurukun Bauxite Project", 61: "Greater Duchess Copper-Gold (Fountain Range)", 450: "Wiluna Uranium Project"}
COMP = {2: 448, 7: 448, 50: 557, 55: 557, 57: 557, 58: 557, 66: 603, 71: 33, 238: 33, 248: 338, 263: 705, 339: 323, 360: 914, 373: 325, 374: 449, 419: 337, 433: 422, 436: 337, 443: 18, 447: 16, 452: 20, 453: 19, 454: 26, 455: 26}
PLANT = {7: "REFINERY", 248: "REFINERY", 260: "PROCESSING", 268: "PROCESSING", 333: "PROCESSING", 359: "PROCESSING", 393: "PROCESSING", 433: "PROCESSING", 434: "PROCESSING", 445: "PROCESSING"}
CM = {1: 944, 2: 944, 5: 944, 7: 1051, 222: 1114, 237: 1109, 238: 1109, 239: 1109, 240: 1115, 241: 1108, 242: 1109, 243: 1108, 244: 1108, 245: 1108, 247: 1115, 248: 1109, 327: 1034, 328: 1097, 333: 1051, 334: 1123,
      339: 1114, 344: 1090, 345: 972, 347: 972, 348: 972, 353: 1126, 358: 972, 359: 972, 360: 1112, 362: 994, 364: 972, 369: 992, 373: 1123, 374: 972, 375: 1096, 326: 1047, 388: 1047, 389: 1047, 397: 1047, 408: 1047, 424: 1047,
      393: 1107, 433: 1107, 434: 1107, 395: 1123, 403: 946, 435: 946, 407: 953, 422: 953, 446: 953, 419: 974, 436: 974, 443: 972, 445: 1006}
GROUP = {"Copper": 1106, "Lithium": 1089, "Nickel, cobalt": 1107, "Uranium": 1102}
STAGE = {268: "DEVELOPMENT", 256: "PRODUCER", 347: "PRODUCER"}
newid = {}
for g in NEW:
    k = g["key"]; rows = [P[r - 1] for r in g["rows"]]; d = rows[0]
    st = STAGE.get(k) or ("PRODUCER" if g["type"] == "Expansion" or g["top"] == "Completed" else "DEVELOPMENT" if g["top"] in ("Committed", "Definitive feasibility") else None)
    cm = CM.get(k) or GROUP[d["Commodity Group"]]
    stages = "; ".join(dict.fromkeys(x["Status"].replace("_", " ") for x in rows))
    desc = (f"{d['Company']} ({d['State']}). Listed in the Australian Government's Resources and Energy Major Projects 2026 (data as at 31 October 2026) as: {stages}. "
            f"Product: {'; '.join(dict.fromkeys(str(x['Resource']) for x in rows))}. Details as published in core.au_major_projects.")
    c.execute("""INSERT INTO core.projects(name, company_id, jurisdiction_id, status, primary_commodity_id, geom, description, is_active, created_by, created_date, asset_type, location_precision, location_source)
                 VALUES (%s,%s,771,%s,%s,ST_SetSRID(ST_MakePoint(%s,%s),4326),%s,true,%s,now(),%s,'SITE',%s) RETURNING project_id""",
              (NAME.get(k, g["name"].strip()), COMP.get(k), st, cm, num(d["Longitude"]), num(d["Latitude"]), desc, TAG, PLANT.get(k, "PROJECT"),
               "Department of Industry, Science and Resources, Resources and Energy Major Projects 2026 (CC BY 4.0): coordinates as published"))
    pid = c.fetchone()[0]
    for r in g["rows"]: newid[r] = pid

# --- source table
c.execute("""CREATE TABLE core.au_major_projects (
  row_no int PRIMARY KEY, project_id int REFERENCES core.projects(project_id), other_project_ids int[], match_type text CHECK (match_type IN ('same','part','new')),
  commodity_group text NOT NULL, project_name text NOT NULL, company_as_published text, state text, lat double precision, lon double precision, project_type text, stage text NOT NULL,
  new_capacity text, capacity_unit text, resource text, construction_jobs text, operating_jobs text, cost_aud_m numeric, cost_as_published text, start_as_published text, critical_mineral boolean,
  position_note text, as_of date NOT NULL DEFAULT '2026-10-31', source_system text NOT NULL DEFAULT 'AU_MAJOR_PROJECTS_2026', is_active boolean NOT NULL DEFAULT true, created_by text NOT NULL, created_date timestamptz NOT NULL DEFAULT now())""")
rows = []
for i, d in enumerate(P, 1):
    rel, ids = MATCH.get(i, (None, []))
    pid = newid.get(i) or (ids[0] if ids else None); mt = "new" if i in newid else {"SAME": "same", "PART": "part"}.get(rel)
    rows.append((i, pid, ids[1:] or None, mt, d["Commodity Group"], txt(d["Project"]), txt(d["Company"]), txt(d["State"]), num(d["Latitude"]), num(d["Longitude"]), txt(d["Type"]), d["Status"].replace("_", " "),
                 txt(d["Annual Estimated New Capacity"]), txt(d["Capacity Unit"]), txt(d["Resource"]), txt(d["Construction Employment Estimate"]), txt(d["Operating Employment Estimate"]), num(d["Cost Estimate $Am"]),
                 txt(d["Cost Estimate $Am"]), txt(d["Estimated Start Commercial Operation"]), {"Yes": True, "No": False}.get(d["Critical mineral"]), "Published longitude is wrong (it falls in the sea)" if i == 270 else None, TAG))
execute_values(c, """INSERT INTO core.au_major_projects(row_no,project_id,other_project_ids,match_type,commodity_group,project_name,company_as_published,state,lat,lon,project_type,stage,new_capacity,capacity_unit,resource,
  construction_jobs,operating_jobs,cost_aud_m,cost_as_published,start_as_published,critical_mineral,position_note,created_by) VALUES %s""", rows)
c.execute("CREATE INDEX ON core.au_major_projects(project_id)"); c.execute("GRANT SELECT ON core.au_major_projects TO cm_app_readonly")
c.execute("""COMMENT ON TABLE core.au_major_projects IS 'Australian Government, Resources and Energy Major Projects 2026 (CC BY 4.0), 455 rows as published, data as at 31 Oct 2026. A project can have several rows (stages). cost_aud_m is A$ million, NULL where the file gives none, 0 or n/a. Values not checked against company reports.'""")
c.execute("""INSERT INTO core.data_sources(source_system,publisher,dataset_name,licence,licence_url,attribution_required,attribution_text,is_loaded,licence_status,caveats,evidence_location,evidence_date,is_active,created_by,created_date)
  VALUES (%s,'Department of Industry, Science and Resources, Commonwealth of Australia','Resources and Energy Major Projects 2026 - projects list (data as at 31 October 2026)','CC BY 4.0','https://creativecommons.org/licenses/by/4.0/',true,
  'Department of Industry, Science and Resources, Commonwealth of Australia, Resources and Energy Major Projects 2026 (CC BY 4.0)',true,
  'Cleared: the About sheet of the workbook licenses the publication under CC BY 4.0, except the Coat of Arms, third-party content, logos and trademarks (read 2026-12-26).',
  'Compiled by the department; it does not guarantee accuracy or completeness. Costs and dates are often missing. Compared with our records by name, company and distance, not checked against company reports.',%s,'2026-12-26',true,%s,now())""", (SRC, XLSX, TAG))

# --- corrections
for p, a, b in ((727, "EXPLORATION", "DEVELOPMENT"), (126, "DEVELOPMENT", "PRODUCER")):
    c.execute("UPDATE core.projects SET status=%s, modified_by=%s, modified_date=now() WHERE project_id=%s AND status=%s", (b, TAG, p, a)); assert c.rowcount == 1
move(WRONG, RIGHT)

# --- checks
assert one("SELECT count(*) FROM core.projects") == before + 94
assert one("SELECT count(*) FROM core.au_major_projects WHERE project_id IS NOT NULL") == 112 + 105
c.execute("SELECT match_type, count(*), count(DISTINCT project_id) FROM core.au_major_projects GROUP BY 1 ORDER BY 1"); print(c.fetchall())
c.execute("SELECT coalesce(status,'(blank)'), count(*), count(company_id), count(geom) FROM core.projects WHERE created_by=%s GROUP BY 1", (TAG,)); print("new projects:", c.fetchall())
c.execute("SELECT p.name, cm.commodity_name, p.status, p.asset_type, k.name FROM core.projects p JOIN core.commodities cm ON cm.commodity_id=p.primary_commodity_id LEFT JOIN core.companies k USING(company_id) WHERE p.created_by=%s ORDER BY p.project_id", (TAG,))
if "--dry" in sys.argv: [print("  ", x) for x in c.fetchall()]
print("Caravel", one("SELECT ST_AsText(geom)||' '||occurrence_id FROM core.projects WHERE project_id=3685"), "left on the gold prospect:", one("SELECT count(*) FROM core.resource_estimates WHERE occurrence_id=%s", (WRONG,)))
end()
