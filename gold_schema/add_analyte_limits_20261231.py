"""geochem.analytes: add the two plausibility limits from result_limits.py beside the original plausible_max_* columns (which stay as they are).
Usage: python -X utf8 add_analyte_limits_20261231.py [--apply]     (without --apply: rolled back). Safe to rerun after editing result_limits.py.
Undo: ALTER TABLE geochem.analytes DROP COLUMN impossible_above_pct, DROP COLUMN unusual_above_pct, DROP COLUMN limit_basis;"""
import sys
from load_gbase_grids_20261222 import connect
from result_limits import L, E, O
g, c = connect(); c.execute("SET lock_timeout = '10s'")
c.execute("""ALTER TABLE geochem.analytes ADD COLUMN IF NOT EXISTS impossible_above_pct numeric, ADD COLUMN IF NOT EXISTS unusual_above_pct numeric, ADD COLUMN IF NOT EXISTS limit_basis varchar(300)""")
c.execute("COMMENT ON COLUMN geochem.analytes.impossible_above_pct IS 'In percent. A result above this cannot be real (richest natural mineral + 3 % assay tolerance): kept, marked SUSPECT, not used in statistics'")
c.execute("COMMENT ON COLUMN geochem.analytes.unusual_above_pct IS 'In percent. A result above this is beyond normal ore grade: still used, but listed for review (real ore, or a unit or element label error)'")
n = 0
for a, (h, u) in L.items():
    c.execute("UPDATE geochem.analytes SET impossible_above_pct = %s, unusual_above_pct = %s, limit_basis = %s WHERE analyte_code = %s",
              (round(h, 6), round(u, 6), E[a][2] if a in E else f"from {O[a][0]}, which is {O[a][1]:.1%} of {a}" if a in O else "pure compound or total", a)); n += c.rowcount
    if not c.rowcount: print("not in the table:", a)
c.execute("SELECT count(*), count(impossible_above_pct), count(*) FILTER (WHERE impossible_above_pct < unusual_above_pct), count(*) FILTER (WHERE plausible_max_value IS NOT NULL AND impossible_above_pct IS NULL) FROM geochem.analytes")
print("updated", n, "| analytes, with limits, wrong order, had the old limit but no new one:", c.fetchone())
if "--apply" in sys.argv: g.commit(); print("SAVED")
else: g.rollback(); print("rolled back")
