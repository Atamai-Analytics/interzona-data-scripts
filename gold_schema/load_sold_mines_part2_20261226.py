"""Sold mines, part 2 (26 Dec 2026, approved by the user after reviewing sold_mines_part2_review_20261226.xlsx): the sites left "still to check" by
load_sold_mines_20261226.py. 15 ownership rows unlinked with a dated, sourced link_note (Vale phosphate -> Mosaic, Glencore Bolivia, Sable, Metalloys...),
10 rows noted only (closed mines, Taranto, Traelen, Rustenburg, old Northam stake), 4 buyer rows (Mosaic x3, Magna) and 3 mines set to CLOSED.
  python -X utf8 load_sold_mines_part2_20261226.py --dry | (none) | --undo      (then build_knowledge_graph.py)"""
import json, os, sys
from load_gbase_grids_20261222 import connect
sys.stdout.reconfigure(encoding="utf-8")
D = json.load(open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "data", "sold_mines_part2_20261226.json"), encoding="utf-8")); TAG, SRC = "sold_mines_part2_20261226", "COMPANY_SALES_2026"
X = D["changes"]; ids = [x["ownership_id"] for x in X]; assert len(ids) == len(set(ids)) == 25 and len(D["new_owners"]) == 4 and len(D["status"]) == 3
g, c = connect(); c.execute("SET lock_timeout='15s'")
if "--undo" in sys.argv:
    for x in X: c.execute("UPDATE core.occurrence_ownership SET company_id=%s, share_pct=%s, link_note=NULL WHERE ownership_id=%s AND link_note=%s", (x["company_id"], x["share_pct"], x["ownership_id"], x["note"]))
    for z in D["status"]: c.execute("UPDATE core.occurrences SET status=%s, modified_by=%s, modified_date=now() WHERE occurrence_id=%s AND status=%s", (z["was"], TAG + "_undo", z["occurrence_id"], z["now"]))
    c.execute("DELETE FROM core.occurrence_ownership WHERE created_by=%s", (TAG,)); print("deleted", c.rowcount); g.commit(); print("UNDONE"); sys.exit()
count = "SELECT count(*), count(company_id) FROM core.occurrence_ownership WHERE is_active"
c.execute(count); before = c.fetchone(); n = {"UNLINK": 0, "NOTE ONLY": 0}
for x in X:
    new_id, share = (None if x["action"] == "UNLINK" else x["company_id"]), x["share_pct"]
    c.execute("""UPDATE core.occurrence_ownership SET company_id=%s, share_pct=%s, link_note=%s WHERE ownership_id=%s AND occurrence_id=%s AND company_id=%s AND owner_name=%s
                 AND share_pct IS NOT DISTINCT FROM %s::numeric AND link_note IS NULL AND is_active""", (new_id, share, x["note"], x["ownership_id"], x["occurrence_id"], x["company_id"], x["owner_name"], x["share_pct"]))
    assert c.rowcount == 1, x; n[x["action"]] += 1
for o in D["new_owners"]:
    c.execute("SELECT count(*) FROM core.occurrence_ownership WHERE occurrence_id=%s AND company_id=%s AND is_active", (o["occurrence_id"], o["company_id"])); assert c.fetchone()[0] == 0, o
    c.execute("""INSERT INTO core.occurrence_ownership (occurrence_id,owner_name,company_id,ownership_role,share_pct,as_of_year,source_system,link_note,is_active,created_by,created_date,link_basis)
                 SELECT %s, name, company_id, 'EQUITY_OWNER', %s, %s, %s, %s, true, %s, now(), 'same_company' FROM core.companies WHERE company_id=%s""", (o["occurrence_id"], o["share_pct"], o["as_of_year"], SRC, o["note"], TAG, o["company_id"])); assert c.rowcount == 1
c.execute(count); after = c.fetchone(); print(n, "rows, linked:", before, "->", after); assert after == (before[0] + 4, before[1] - n["UNLINK"] + 4)
for z in D["status"]:
    c.execute("UPDATE core.occurrences SET status=%s, modified_by=%s, modified_date=now() WHERE occurrence_id=%s AND name=%s AND status=%s", (z["now"], TAG, z["occurrence_id"], z["site"], z["was"])); assert c.rowcount == 1, z
print("status changes:", len(D["status"]))
if "--dry" in sys.argv: g.rollback(); print("DRY - rolled back")
else: g.commit(); print("COMMITTED")
