"""Fix the Red Dog Mine silver capacity row (core.facility_capacity 2495, USGS 2026 US facilities worksheet row U970).

The worksheet gives 6,500,000 'mt' Ag content. That is 6.5 million troy ounces (Red Dog's 2024 silver output reported
by the Alaska Department of Labor), not metric tons: 6.5 Moz x 31.1034768 g = 202.2 t. The next-largest US silver
mine rows are 200-640 t, so 202 t is in line. Usage: python fix_red_dog_silver_20261215.py [--dry | --undo]
"""
import sys, psycopg2
from pathlib import Path

ENV = {}
for line in (Path(__file__).resolve().parent.parent / ".env").read_text(encoding="utf-8").splitlines():
    if "=" in line and not line.lstrip().startswith("#"):
        k, v = line.split("=", 1); ENV[k.strip()] = v.strip().strip('"').strip("'")

ID, OLD, NEW = 2495, 6500000.0, round(6.5e6 * 31.1034768 / 1e6, 1)
NOTE = ("Source worksheet gives 6,500,000 mt; this is 6.5 million troy ounces (Red Dog 2024 silver output), "
        f"converted to {NEW} t by Interzona 15 Dec 2026 (fix_red_dog_silver_20261215)")
dry, undo = "--dry" in sys.argv, "--undo" in sys.argv

g = psycopg2.connect(host=ENV["LITHODAT_DB_HOST"], port=ENV["LITHODAT_DB_PORT"], dbname="interzona_cm",
                     user=ENV["LITHODAT_DB_USER"], password=ENV["LITHODAT_DB_PASSWORD"])
c = g.cursor()
c.execute("SELECT commodity_name, source_row_id, annual_capacity, capacity_unit, capacity_notes FROM core.facility_capacity WHERE facility_capacity_id = %s", (ID,))
row = c.fetchone(); print("before:", row)
assert row[0] == "Silver" and row[1] == "U970", "unexpected row"
if undo:
    c.execute("UPDATE core.facility_capacity SET annual_capacity = %s, capacity_notes = NULL WHERE facility_capacity_id = %s AND annual_capacity = %s", (OLD, ID, NEW))
else:
    c.execute("UPDATE core.facility_capacity SET annual_capacity = %s, capacity_notes = %s WHERE facility_capacity_id = %s AND annual_capacity = %s", (NEW, NOTE, ID, OLD))
print("rows changed:", c.rowcount)
# log it with the other capacity fixes so loaders re-apply it (capacity_checks.reapply_logged_fixes)
c.execute("DELETE FROM core.facility_capacity_fixes WHERE tag = 'fix_red_dog_silver_20261215'")
if not undo:
    c.execute("""INSERT INTO core.facility_capacity_fixes (facility_capacity_id, source_system, source_row_id, old_capacity, old_basis, old_notes, new_capacity, new_basis, new_notes, reason, tag)
                 SELECT facility_capacity_id, source_system, source_row_id, %s, capacity_basis, NULL, annual_capacity, capacity_basis, capacity_notes,
                        '6,500,000 mt is 6.5 million troy ounces (Red Dog 2024 silver output) -> 202.2 t', 'fix_red_dog_silver_20261215'
                 FROM core.facility_capacity WHERE facility_capacity_id = %s""", (OLD, ID))
c.execute("SELECT annual_capacity, capacity_unit, capacity_notes FROM core.facility_capacity WHERE facility_capacity_id = %s", (ID,)); print("after:", c.fetchone())
if dry: g.rollback(); print("dry run - rolled back")
else: g.commit()
