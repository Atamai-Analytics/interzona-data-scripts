"""Sold mines (26 Dec 2026, approved by the user after reviewing sold_mines_review_20261226.xlsx). core.occurrence_ownership: 113 rows / 85 sites unlinked
from a company that no longer owns them (company_id NULL, link_note says who bought it, when and the source), 17 rows noted only (pending, partial or
unconfirmed sales), Porgera corrected to 24.5% each for Barrick and Zijin, and 7 rows added for buyers that have a company record (source_system
COMPANY_SALES_2026). USGS owner names, years and other shares stay as published. data/sold_mines_20261226.json also lists sites still to check.
  python -X utf8 load_sold_mines_20261226.py --dry | (none) | --undo      (then build_knowledge_graph.py)"""
import json, os, sys
from load_gbase_grids_20261222 import connect
sys.stdout.reconfigure(encoding="utf-8")
D = json.load(open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "data", "sold_mines_20261226.json"), encoding="utf-8")); TAG, SRC = "sold_mines_20261226", "COMPANY_SALES_2026"
X = D["changes"]; ids = [x["ownership_id"] for x in X]; assert len(ids) == len(set(ids)) == 132 and len(D["new_owners"]) == 7
g, c = connect(); c.execute("SET lock_timeout='15s'")
if "--undo" in sys.argv:
    for x in X: c.execute("UPDATE core.occurrence_ownership SET company_id=%s, share_pct=%s, link_note=NULL WHERE ownership_id=%s AND link_note=%s", (x["company_id"], x["share_pct"], x["ownership_id"], x["note"]))
    c.execute("DELETE FROM core.occurrence_ownership WHERE created_by=%s", (TAG,)); print("deleted", c.rowcount); g.commit(); print("UNDONE"); sys.exit()
count = "SELECT count(*), count(company_id) FROM core.occurrence_ownership WHERE is_active"
c.execute(count); before = c.fetchone(); n = {"UNLINK": 0, "NOTE ONLY": 0, "CORRECT SHARE": 0}
for x in X:
    new_id, share = (None if x["action"] == "UNLINK" else x["company_id"]), (24.5 if x["action"] == "CORRECT SHARE" else x["share_pct"])
    c.execute("""UPDATE core.occurrence_ownership SET company_id=%s, share_pct=%s, link_note=%s WHERE ownership_id=%s AND occurrence_id=%s AND company_id=%s AND owner_name=%s
                 AND share_pct IS NOT DISTINCT FROM %s::numeric AND link_note IS NULL AND is_active""", (new_id, share, x["note"], x["ownership_id"], x["occurrence_id"], x["company_id"], x["owner_name"], x["share_pct"]))
    assert c.rowcount == 1, x; n[x["action"]] += 1
for o in D["new_owners"]:
    c.execute("SELECT count(*) FROM core.occurrence_ownership WHERE occurrence_id=%s AND company_id=%s AND is_active", (o["occurrence_id"], o["company_id"])); assert c.fetchone()[0] == 0, o
    c.execute("""INSERT INTO core.occurrence_ownership (occurrence_id,owner_name,company_id,ownership_role,share_pct,as_of_year,source_system,link_note,is_active,created_by,created_date,link_basis)
                 SELECT %s, name, company_id, 'EQUITY_OWNER', %s, %s, %s, %s, true, %s, now(), 'same_company' FROM core.companies WHERE company_id=%s""", (o["occurrence_id"], o["share_pct"], o["as_of_year"], SRC, o["note"], TAG, o["company_id"])); assert c.rowcount == 1
c.execute(count); after = c.fetchone(); print(n, "rows, linked:", before, "->", after); assert after == (before[0] + 7, before[1] - n["UNLINK"] + 7)
if "--dry" in sys.argv: g.rollback(); print("DRY - rolled back")
else: g.commit(); print("COMMITTED")
