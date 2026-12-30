"""Vedanta Resources and three companies it controls, with their USGS sites (prepared 29 Dec 2026; list: data/vedanta_group_20261229.json, review workbook data/vedanta_group_review_20261229.xlsx).
Adds 4 companies, sets Vedanta Resources as parent of 4 (Vedanta Limited included), links reviewed ownership rows, adds notes and replaces 9 of our own notes with a better source.
Owner names, shares and years stay as published; existing links are never touched.
  python -X utf8 link_vedanta_group_20261229.py --dry | --apply | --undo      (then build_knowledge_graph.py)"""
import json, os, sys
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
from load_gbase_grids_20261222 import connect
MODE = [a for a in sys.argv[1:] if a in ("--dry", "--apply", "--undo")]; assert len(MODE) == 1, __doc__
MODE = MODE[0]; TAG = "vedanta_group_20261229"; VEDL = 1107
D = json.load(open(os.path.join(HERE, "data", "vedanta_group_20261229.json"), encoding="utf-8")); BAK = os.path.join(HERE, "data", "vedanta_group_before_20261229.json")
g, c = connect(); c.execute("SET lock_timeout = '10s'"); c.execute("SET statement_timeout = '60s'")
def rows(q, a=()): c.execute(q, a); return c.fetchall()
RID = [r["ownership_id"] for r in D["links"] + D["notes"]]; assert len(RID) == len(set(RID))
COUNT = """SELECT (SELECT count(*) FROM core.companies), (SELECT count(parent_company_id) FROM core.companies), (SELECT count(*) FROM core.external_ids WHERE entity_type = 'company' AND source_system = 'GLEIF_LEI'),
  count(company_id), count(DISTINCT company_id), count(link_note) FROM core.occurrence_ownership WHERE is_active"""
SNAP = "SELECT ownership_id, company_id, link_basis, link_note FROM core.occurrence_ownership WHERE ownership_id = ANY(%s) ORDER BY 1"
VED = "SELECT parent_company_id, modified_by, modified_date::text FROM core.companies WHERE company_id = %s"
def undo(b):
    for i, k, basis, note in b["rows"]: c.execute("UPDATE core.occurrence_ownership SET company_id = %s, link_basis = %s, link_note = %s WHERE ownership_id = %s", (k, basis, note, i)); assert c.rowcount == 1
    c.execute("UPDATE core.companies SET parent_company_id = %s, modified_by = %s, modified_date = %s WHERE company_id = %s AND modified_by = %s", (*b["ved"], VEDL, TAG)); assert c.rowcount == 1
    c.execute("DELETE FROM core.external_ids WHERE created_by = %s", (TAG,)); c.execute("UPDATE core.companies SET parent_company_id = NULL WHERE created_by = %s", (TAG,)); c.execute("DELETE FROM core.companies WHERE created_by = %s", (TAG,)); return c.rowcount
if MODE == "--undo": print("companies removed", undo(json.load(open(BAK, encoding="utf-8")))); g.commit(); sys.exit()
start = rows(COUNT)[0]; b = {"rows": rows(SNAP, (RID,)), "ved": rows(VED, (VEDL,))[0]}; assert len(b["rows"]) == len(RID) and b["ved"][0] is None
now = {r[0]: r for r in b["rows"]}
for r in D["links"]: assert now[r["ownership_id"]][1] is None and now[r["ownership_id"]][3] is None, r
for r in D["notes"]: assert now[r["ownership_id"]][1] is None and now[r["ownership_id"]][3] == r["old_note"], r
assert not rows("SELECT name FROM core.companies WHERE lower(name) = ANY(%s)", ([o["name"].lower() for o in D["companies"]],))
LEI = [o["lei"] for o in D["companies"] if o["lei"]]; assert not rows("SELECT source_id FROM core.external_ids WHERE source_system = 'GLEIF_LEI' AND source_id = ANY(%s)", (LEI,))
if MODE == "--apply": json.dump(b, open(BAK, "x", encoding="utf-8"), ensure_ascii=False)
J = dict(rows("SELECT iso_code, jurisdiction_id FROM core.jurisdictions WHERE level = 'COUNTRY' AND iso_code IS NOT NULL")); ids = {"Vedanta": VEDL}
for o in D["companies"]:
    ids[o["short_name"]] = k = rows("INSERT INTO core.companies (name, short_name, ticker, exchange, hq_jurisdiction_id, parent_company_id, is_active, created_by) VALUES (%s,%s,%s,%s,%s,%s,true,%s) RETURNING company_id",
        (o["name"], o["short_name"], o["ticker"], o["exchange"], J[o["hq"]], ids[o["parent"]] if o["parent"] else None, TAG))[0][0]
    if o["lei"]: c.execute("INSERT INTO core.external_ids (entity_type, entity_id, source_system, source_id, match_confidence, created_by) VALUES ('company', %s, 'GLEIF_LEI', %s, 'EXACT', %s)", (k, o["lei"], TAG))
c.execute("UPDATE core.companies SET parent_company_id = %s, modified_by = %s, modified_date = now() WHERE company_id = %s AND parent_company_id IS NULL", (ids["Vedanta Resources"], TAG, VEDL)); assert c.rowcount == 1
for r in D["links"]: c.execute("UPDATE core.occurrence_ownership SET company_id = %s, link_basis = %s WHERE ownership_id = %s AND owner_name = %s AND is_active", (ids[r["company"]], r["basis"], r["ownership_id"], r["owner_name"])); assert c.rowcount == 1, r
for r in D["notes"]: c.execute("UPDATE core.occurrence_ownership SET link_note = %s WHERE ownership_id = %s AND owner_name = %s AND is_active", (r["note"], r["ownership_id"], r["owner_name"])); assert c.rowcount == 1, r
end = rows(COUNT)[0]; assert end[:4] == (start[0] + 4, start[1] + 4, start[2] + len(LEI), start[3] + len(D["links"])) and end[5] == start[5] + sum(not r["old_note"] for r in D["notes"])
print("companies, with a parent, LEI codes, linked rows, companies with sites, notes:", start, "->", end); print("sites found per company, own and through subsidiaries:")
for n, i in ids.items(): print("  ", n, rows("WITH RECURSIVE f AS (SELECT %s::int k UNION ALL SELECT x.company_id FROM f JOIN core.companies x ON x.parent_company_id = f.k AND x.is_active) SELECT count(DISTINCT w.occurrence_id) FROM core.occurrence_ownership w JOIN f ON f.k = w.company_id WHERE w.is_active", (i,))[0][0])
sys.path.insert(0, os.path.join(HERE, "data"))
for n in ("Vedanta", "Vedanta Ltd", "Vedanta Limited", "Vedanta Resources", "Vedanta Aluminium", "KCM", "Konkola", "Konkola Copper Mines", "Vedanta Iron and Steel"):
    print("   name lookup:", n, "->", rows("""SELECT coalesce(c.short_name, c.name) FROM core.companies c WHERE EXISTS (SELECT 1 FROM core.companies k JOIN core.occurrence_ownership w ON w.company_id = k.company_id AND w.is_active WHERE k.company_id = c.company_id OR k.parent_company_id = c.company_id)
      AND (upper(c.ticker) = upper(%s) OR c.short_name ILIKE %s OR c.name ILIKE %s) ORDER BY coalesce(upper(c.ticker) = upper(%s), false) DESC, coalesce(lower(c.short_name) = lower(%s), false) DESC, (lower(c.name) = lower(%s)) DESC, (c.name ILIKE %s) DESC, c.company_id LIMIT 1""", (n, f"%{n}%", f"%{n}%", n, n, n, f"{n}%")))
if MODE == "--apply": g.commit(); print("SAVED")
else: undo(b); print("undo tested:", rows(COUNT)[0] == start and rows(SNAP, (RID,)) == b["rows"] and rows(VED, (VEDL,))[0] == b["ved"]); g.rollback(); print("practice run, nothing saved")
print("now in the database:", rows(COUNT)[0])
