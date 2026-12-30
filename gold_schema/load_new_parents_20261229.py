"""27 owners that had no record of their own, linked to 30 companies we already hold. Reviewed list: data/new_parents_review_20261229.xlsx (input: data/new_parents_20261229.json).
Also clearer short names for 5 subsidiaries that carried their owner's name, and LEI codes from GLEIF (CC0). Existing parents are never overwritten; countries only where a source was found.
  python -X utf8 load_new_parents_20261229.py --dry | --apply | --undo      (then build_knowledge_graph.py)"""
import json, os, sys
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
from load_gbase_grids_20261222 import connect
MODE = [a for a in sys.argv[1:] if a in ("--dry", "--apply", "--undo")]; assert len(MODE) == 1, __doc__
MODE = MODE[0]; TAG = "new_parents_20261229"; BAK = os.path.join(HERE, "data", "new_parents_before_20261229.json")
g, c = connect(); c.execute("SET statement_timeout = '60s'"); c.execute("SET lock_timeout = '10s'")
def rows(q, a=()): c.execute(q, a); return c.fetchall()
COUNT = "SELECT count(*), count(parent_company_id), (SELECT count(*) FROM core.external_ids WHERE entity_type = 'company' AND source_system = 'GLEIF_LEI') FROM core.companies"
def undo(before):
    for i, par, short, mb, md in before:
        c.execute("UPDATE core.companies SET parent_company_id = %s, short_name = %s, modified_by = %s, modified_date = %s WHERE company_id = %s AND modified_by = %s", (par, short, mb, md, i, TAG)); assert c.rowcount == 1, i
    c.execute("DELETE FROM core.external_ids WHERE created_by = %s", (TAG,)); c.execute("DELETE FROM core.companies WHERE created_by = %s", (TAG,)); return c.rowcount
if MODE == "--undo": print("companies removed", undo(json.load(open(BAK, encoding="utf-8")))); g.commit(); sys.exit()
D = json.load(open(os.path.join(HERE, "data", "new_parents_20261229.json"), encoding="utf-8")); OW = D["owners"]; SN = D["short_names"]
subs = [i for o in OW for i in o["subs"]]; assert len(OW) == 27 and len(subs) == len(set(subs)) == 30 and {s[0] for s in SN} <= set(subs), "approved list has changed"
J = dict(rows("SELECT iso_code, jurisdiction_id FROM core.jurisdictions WHERE level = 'COUNTRY' AND iso_code IS NOT NULL")); start = rows(COUNT)[0]
before = rows("SELECT company_id, parent_company_id, short_name, modified_by, modified_date::text FROM core.companies WHERE company_id = ANY(%s)", (subs,)); assert len(before) == 30 and all(r[1] is None for r in before), "a parent is already filled"
bad = rows("SELECT name FROM core.companies WHERE lower(name) = ANY(%s) OR lower(short_name) = ANY(%s) AND NOT company_id = ANY(%s)", ([o["name"].lower() for o in OW], [o["short_name"].lower() for o in OW], [s[0] for s in SN])); assert not bad, ("owner may already exist", bad)
bad = rows("SELECT source_id FROM core.external_ids WHERE source_system = 'GLEIF_LEI' AND source_id = ANY(%s)", ([o["lei"] for o in OW if o["lei"]],)); assert not bad, ("LEI already used", bad)
if MODE == "--apply": json.dump(before, open(BAK, "x", encoding="utf-8"), ensure_ascii=False)
ids = {}
for o in OW:
    c.execute("INSERT INTO core.companies (name, short_name, ticker, exchange, hq_jurisdiction_id, is_active, created_by) VALUES (%s,%s,%s,%s,%s,true,%s) RETURNING company_id", (o["name"], o["short_name"], o["ticker"], o["exchange"], J[o["hq"]] if o["hq"] else None, TAG)); k = ids[o["name"]] = c.fetchone()[0]
    c.execute("UPDATE core.companies SET parent_company_id = %s, modified_by = %s, modified_date = now() WHERE company_id = ANY(%s) AND parent_company_id IS NULL", (k, TAG, o["subs"])); assert c.rowcount == len(o["subs"])
    if o["lei"]: c.execute("INSERT INTO core.external_ids (entity_type, entity_id, source_system, source_id, match_confidence, created_by) VALUES ('company', %s, 'GLEIF_LEI', %s, 'EXACT', %s)", (k, o["lei"], TAG))
for i, was, now in SN: c.execute("UPDATE core.companies SET short_name = %s WHERE company_id = %s AND short_name = %s", (now, i, was)); assert c.rowcount == 1, i
end = rows(COUNT)[0]; nlei = sum(1 for o in OW if o["lei"]); assert end == (start[0] + 27, start[1] + 30, start[2] + nlei)
print("companies, with a parent, LEI codes:", start, "->", end)
print("owner | country | companies linked | projects reached | sites reached")
for r in rows("""SELECT p.name, j.iso_code, string_agg(DISTINCT coalesce(k.short_name, k.name), '; '), count(DISTINCT q.project_id), count(DISTINCT w.occurrence_id) FROM core.companies p JOIN core.companies k ON k.parent_company_id = p.company_id LEFT JOIN core.jurisdictions j ON j.jurisdiction_id = p.hq_jurisdiction_id
  LEFT JOIN core.projects q ON q.company_id = k.company_id AND q.is_active LEFT JOIN core.occurrence_ownership w ON w.company_id = k.company_id AND w.is_active WHERE p.created_by = %s GROUP BY 1, 2 ORDER BY 1""", (TAG,)): print("  ", *r, sep=" | ")
if MODE == "--apply": g.commit(); print("SAVED")
else:
    undo(before); print("undo tested:", rows(COUNT)[0] == start and rows("SELECT company_id, parent_company_id, short_name, modified_by, modified_date::text FROM core.companies WHERE company_id = ANY(%s)", (subs,)) == before)
    g.rollback(); print("practice run, nothing saved")
print("now in the database:", rows(COUNT)[0])
