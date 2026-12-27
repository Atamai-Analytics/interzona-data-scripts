"""Apply the link_drillholes.py matches for the Nova Scotia holes only, from its review file (a full --apply would also change other regions).   --apply | --undo"""
import csv, os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from load_gbase_grids_20261222 import connect
from psycopg2.extras import execute_values
con, c = connect(); con.rollback(); con.autocommit = False
if "--undo" in sys.argv:
    c.execute("UPDATE drilling.drillholes SET occurrence_id=NULL, occurrence_link_method=NULL, occurrence_link_detail=NULL WHERE source_system='CANADA_NS_DRILL'"); print(c.rowcount); con.commit(); sys.exit()
assert "--apply" in sys.argv, __doc__
R = [r for r in csv.DictReader(open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "link_drillholes_review.csv"), encoding="utf-8-sig")) if r["source_system"] == "CANADA_NS_DRILL"]
execute_values(c, """UPDATE drilling.drillholes h SET occurrence_id=v.o, occurrence_link_method=v.m, occurrence_link_detail=v.d FROM (VALUES %s) v(h,o,m,d)
    WHERE h.drillhole_id=v.h AND h.source_system='CANADA_NS_DRILL' AND h.occurrence_id IS NULL""", [(int(r["drillhole_id"]), int(r["occurrence_id"]), r["method"], r["evidence"]) for r in R], page_size=20000)
assert c.rowcount == len(R), (c.rowcount, len(R)); con.commit(); print("linked", len(R), "holes to", len({r["occurrence_id"] for r in R}), "occurrences")
