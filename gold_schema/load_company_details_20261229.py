"""Head-office COUNTRY for 141 companies that had none, and 22 parent links where the parent is already in core.companies. Web research of 29 Dec 2026, one source per row.
Input is the reviewed workbook data/company_details_review_20261229.xlsx: all of sheet 1, and group A of sheet 3. Existing values are never overwritten. Cities are not loaded.
A parent link means an owner above 50%; a blank parent does not mean independent.
  python -X utf8 load_company_details_20261229.py --dry | --apply | --undo"""
import collections, json, os, sys
from openpyxl import load_workbook
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
from load_gbase_grids_20261222 import connect
from psycopg2.extras import execute_values
MODE = [a for a in sys.argv[1:] if a in ("--dry", "--apply", "--undo")]; assert len(MODE) == 1, __doc__
MODE = MODE[0]; TAG = "company_details_20261229"; BAK = os.path.join(HERE, "data", "company_details_before_20261229.json")
g, c = connect(); c.execute("SET statement_timeout = '60s'"); c.execute("SET lock_timeout = '10s'")
def rows(q, a=()): c.execute(q, a); return c.fetchall()
if MODE == "--undo":
    n = 0
    for i, hq, par, mb, md in json.load(open(BAK)):
        c.execute("UPDATE core.companies SET hq_jurisdiction_id = %s, parent_company_id = %s, modified_by = %s, modified_date = %s WHERE company_id = %s AND modified_by = %s", (hq, par, mb, md, i, TAG)); n += c.rowcount
    g.commit(); print("undone", n); sys.exit()
wb = load_workbook(os.path.join(HERE, "data", "company_details_review_20261229.xlsx"), read_only=True)
H = [(r[0], r[1], r[2]) for r in wb["1 Head offices to add"].iter_rows(min_row=3, values_only=True)]
P = [(r[0], r[1], r[3]) for r in wb["3 Parents"].iter_rows(min_row=3, values_only=True) if r[2].startswith("A")]
assert len(H) == len({h[0] for h in H}) == 141 and len(P) == len({p[0] for p in P}) == 22, "approved list has changed"
J = dict(rows("SELECT iso_code, jurisdiction_id FROM core.jurisdictions WHERE level = 'COUNTRY' AND iso_code IS NOT NULL"))
CO = {r[0]: r[1:] for r in rows("SELECT company_id, name, hq_jurisdiction_id, parent_company_id, modified_by, modified_date::text FROM core.companies")}
byname = collections.defaultdict(list)
for i, r in CO.items(): byname[r[0]].append(i)
bad = [h for h in H if h[2] not in J]; assert not bad, ("no such country", bad)
bad = [h for h in H if h[0] not in CO or CO[h[0]][1] is not None]; assert not bad, ("head office already filled", bad)
bad = [p for p in P if len(byname[p[2]]) != 1]; assert not bad, ("parent name not found once", bad)
L = [(i, byname[par][0]) for i, _, par in P]
bad = [x for x in L if CO[x[0]][2] is not None or x[0] == x[1]]; assert not bad, ("parent already filled", bad)
up = {i: r[2] for i, r in CO.items()}; up.update(dict(L))
for i in up:
    seen, k = set(), i
    while k is not None: assert k not in seen, ("ownership loop", i); seen.add(k); k = up[k]
b_hq, b_par = rows("SELECT count(*) FILTER (WHERE hq_jurisdiction_id IS NULL), count(parent_company_id) FROM core.companies")[0]
touched = sorted({h[0] for h in H} | {x[0] for x in L})
if MODE == "--apply": json.dump([(i, *CO[i][1:]) for i in touched], open(BAK, "x"))
execute_values(c, "UPDATE core.companies k SET hq_jurisdiction_id = v.j FROM (VALUES %s) v(i, j) WHERE k.company_id = v.i AND k.hq_jurisdiction_id IS NULL", [(h[0], J[h[2]]) for h in H], page_size=500); assert c.rowcount == 141
execute_values(c, "UPDATE core.companies k SET parent_company_id = v.p FROM (VALUES %s) v(i, p) WHERE k.company_id = v.i AND k.parent_company_id IS NULL", L, page_size=500); assert c.rowcount == 22
c.execute("UPDATE core.companies SET modified_by = %s, modified_date = now() WHERE company_id = ANY(%s)", (TAG, touched)); assert c.rowcount == len(touched)
a_hq, a_par = rows("SELECT count(*) FILTER (WHERE hq_jurisdiction_id IS NULL), count(parent_company_id) FROM core.companies")[0]
assert (a_hq, a_par) == (b_hq - 141, b_par + 22)
print("no head office", b_hq, "->", a_hq, "| with a parent", b_par, "->", a_par, "| companies changed", len(touched))
print(rows("SELECT j.name, count(*) FROM core.companies k JOIN core.jurisdictions j ON j.jurisdiction_id = k.hq_jurisdiction_id WHERE k.company_id = ANY(%s) GROUP BY 1 ORDER BY 2 DESC, 1", ([h[0] for h in H],)))
print("sites a parent gains through its new subsidiary:")
for r in rows("SELECT p.name, k.name, count(DISTINCT o.occurrence_id), count(DISTINCT o.occurrence_id) FILTER (WHERE NOT EXISTS (SELECT 1 FROM core.occurrence_ownership q WHERE q.occurrence_id = o.occurrence_id AND q.company_id = p.company_id)) FROM core.companies k JOIN core.companies p ON p.company_id = k.parent_company_id LEFT JOIN core.occurrence_ownership o ON o.company_id = k.company_id WHERE k.company_id = ANY(%s) GROUP BY 1, 2 ORDER BY 1", ([x[0] for x in L],)): print("  ", r)
if MODE == "--apply": g.commit(); print("SAVED")
else: g.rollback(); print("practice run, nothing saved")
print("now in the database:", rows("SELECT count(*) FILTER (WHERE hq_jurisdiction_id IS NULL), count(parent_company_id), count(*) FILTER (WHERE modified_by = %s) FROM core.companies", (TAG,))[0])
