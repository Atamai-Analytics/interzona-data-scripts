"""Links USGS mines and plants to the owner companies added on 29 Dec 2026, and adds our own notes to rows whose site was since sold or split off.
Every reviewed row, also those left alone, is in data/new_owner_site_links_20261229.csv (review workbook: data/new_owner_site_links_review_20261229.xlsx).
Owner names, shares and years stay as published; rows that already have a company or a note are never touched.
  python -X utf8 link_new_owner_sites_20261229.py --dry | --apply | --undo      (then build_knowledge_graph.py)"""
import csv, os, sys
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
from psycopg2.extras import execute_values
from load_gbase_grids_20261222 import connect
MODE = [a for a in sys.argv[1:] if a in ("--dry", "--apply", "--undo")]; assert len(MODE) == 1, __doc__
MODE = MODE[0]; BASIS = {"SAME": "same_company", "SUBSIDIARY": "subsidiary"}
R = list(csv.DictReader(open(os.path.join(HERE, "data", "new_owner_site_links_20261229.csv"), encoding="utf-8")))
L = [r for r in R if r["decision"] in BASIS]; N = [r for r in R if r["note"]]; assert not {r["ownership_id"] for r in L} & {r["ownership_id"] for r in N}
con, c = connect(); c.execute("SET lock_timeout = '10s'"); c.execute("SET statement_timeout = '60s'")
def rows(q, a=()): c.execute(q, a); return c.fetchall()
c.execute("CREATE TEMP TABLE m(ownership_id bigint PRIMARY KEY, company_id int, company text, owner_name text, occurrence_id int, basis text, note text)")
execute_values(c, "INSERT INTO m VALUES %s", [(r["ownership_id"], r["company_id"] if r in L else None, r["company"], r["owner_name"], r["occurrence_id"], BASIS.get(r["decision"]), r["note"] or None) for r in L + N], page_size=1000)
COUNT = "SELECT count(*), count(company_id), count(DISTINCT company_id), count(link_note) FROM core.occurrence_ownership WHERE is_active"
SNAP = "SELECT o.ownership_id, o.company_id, o.link_basis, o.link_note FROM core.occurrence_ownership o JOIN m USING (ownership_id) ORDER BY 1"
SITES = """SELECT p.company_id, coalesce(p.short_name, p.name), count(DISTINCT w.occurrence_id) FROM core.companies p JOIN core.companies k ON k.company_id = p.company_id OR (k.parent_company_id = p.company_id AND k.is_active)
  LEFT JOIN core.occurrence_ownership w ON w.company_id = k.company_id AND w.is_active WHERE p.company_id IN (SELECT company_id FROM m) GROUP BY 1, 2 ORDER BY 2"""
def undo():
    c.execute("UPDATE core.occurrence_ownership o SET company_id = NULL, link_basis = NULL FROM m WHERE o.ownership_id = m.ownership_id AND m.basis IS NOT NULL AND o.company_id = m.company_id AND o.link_basis = m.basis"); a = c.rowcount
    c.execute("UPDATE core.occurrence_ownership o SET link_note = NULL FROM m WHERE o.ownership_id = m.ownership_id AND m.note IS NOT NULL AND o.link_note = m.note"); return a, c.rowcount
if MODE == "--undo": print("unlinked, notes removed:", undo()); con.commit(); sys.exit()
start = rows(COUNT)[0]; snap = rows(SNAP); s0 = {r[0]: r[2] for r in rows(SITES)}
bad = rows("""SELECT m.ownership_id FROM m LEFT JOIN core.occurrence_ownership o ON o.ownership_id = m.ownership_id AND o.is_active AND o.owner_name = m.owner_name AND o.occurrence_id = m.occurrence_id AND o.company_id IS NULL AND o.link_note IS NULL
  LEFT JOIN core.companies k ON k.company_id = m.company_id WHERE o.ownership_id IS NULL OR (m.basis IS NOT NULL AND coalesce(k.short_name, k.name) IS DISTINCT FROM m.company)"""); assert not bad, ("changed since the review", bad)
c.execute("UPDATE core.occurrence_ownership o SET company_id = m.company_id, link_basis = m.basis FROM m WHERE o.ownership_id = m.ownership_id AND m.basis IS NOT NULL"); assert c.rowcount == len(L)
c.execute("UPDATE core.occurrence_ownership o SET link_note = m.note FROM m WHERE o.ownership_id = m.ownership_id AND m.note IS NOT NULL"); assert c.rowcount == len(N)
end = rows(COUNT)[0]; assert end[0] == start[0] and end[1] == start[1] + len(L) and end[3] == start[3] + len(N)
print("ownership rows, linked rows, companies with sites, notes:", start, "->", end); print("sites found per owner, own and through subsidiaries (before -> after):")
for i, n, k in rows(SITES): print(f"   {n}: {s0[i]} -> {k}")
if MODE == "--apply": con.commit(); print("SAVED")
else: undo(); print("undo tested:", rows(COUNT)[0] == start and rows(SNAP) == snap); con.rollback(); print("practice run, nothing saved")
print("now in the database:", rows(COUNT)[0])
