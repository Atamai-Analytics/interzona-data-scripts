"""Merges USGS SW Asia deposit PKd089 'Loe Shilman' (occurrence 1222858) into PKd052 'Loe Shilman' (occurrence 1222830), 2026-12-17.
Both are the Loe Shilman carbonatite (Khyber District, Pakistan), loaded from the same USGS Southwest Asia GIS compilation at the same point
(34.2208 N, 71.1411 E), with the same commodities (phosphate rock, Sr); they differ only in province naming (FATA vs North-West Frontier) and
deposit-type wording. Same procedure as merge_lippenwerke_lunen.py: move the USGS external id (so a reload does not recreate it), deactivate
the duplicate and its commodity rows, drop its derived rows (conflict_proximity, occurrence_water_risk), note it in both comments.
A before-snapshot goes to loe_shilman_merge_backup_20261217.json; --undo restores from it. Usage: python merge_loe_shilman_20261217.py [--dry | --undo]
"""
import os, sys, json, psycopg2
from pathlib import Path
DRY, UNDO = "--dry" in sys.argv, "--undo" in sys.argv
OLD, NEW, TAG = 1222858, 1222830, "merge_loe_shilman_20261217"
HERE = Path(__file__).resolve().parent
BAK = HERE / "loe_shilman_merge_backup_20261217.json"
ENV = {k.strip(): v.strip().strip('"').strip("'") for k, v in (l.split("=", 1) for l in (HERE.parent / ".env").read_text(encoding="utf-8").splitlines() if "=" in l and not l.startswith("#"))}
g = psycopg2.connect(host=ENV["LITHODAT_DB_HOST"], port=ENV["LITHODAT_DB_PORT"], dbname="interzona_cm", user=ENV["LITHODAT_DB_USER"], password=ENV["LITHODAT_DB_PASSWORD"])
c = g.cursor()
DERIVED = ["core.conflict_proximity", "core.occurrence_water_risk"]

def rows(tbl, oid):
    c.execute(f"SELECT row_to_json(t) FROM {tbl} t WHERE occurrence_id = %s", (oid,)); return [r[0] for r in c.fetchall()]

if UNDO:
    b = json.loads(BAK.read_text(encoding="utf-8"))
    c.execute("UPDATE core.external_ids SET entity_id = %s WHERE entity_type = 'OCCURRENCE' AND entity_id = %s AND source_id = 'dep:PKd089'", (OLD, NEW))
    for oid in (OLD, NEW):
        o = b["occurrences"][str(oid)]
        c.execute("UPDATE core.occurrences SET is_active = %s, comments = %s, modified_by = %s, modified_date = %s WHERE occurrence_id = %s",
                  (o["is_active"], o["comments"], o["modified_by"], o["modified_date"], oid))
    for r in b["commodities"]:
        c.execute("UPDATE core.occurrence_commodities SET is_active = %s WHERE occurrence_id = %s AND commodity_id = %s", (r["is_active"], OLD, r["commodity_id"]))
    for tbl in DERIVED:
        for r in b["derived"][tbl]:
            c.execute(f"INSERT INTO {tbl} SELECT * FROM json_populate_record(NULL::{tbl}, %s)", (json.dumps(r),))
    g.commit(); print("restored"); sys.exit()

c.execute("SELECT occurrence_id, name, is_active FROM core.occurrences WHERE occurrence_id IN (%s, %s)", (OLD, NEW))
assert sorted(c.fetchall()) == [(NEW, "Loe Shilman", True), (OLD, "Loe Shilman", True)], "unexpected state (already merged?)"
bak = {"occurrences": {str(o): rows("core.occurrences", o)[0] for o in (OLD, NEW)},
       "commodities": rows("core.occurrence_commodities", OLD), "derived": {t: rows(t, OLD) for t in DERIVED}}
for o in bak["occurrences"].values():
    o.pop("geom", None); o.pop("geog", None)
log = []
c.execute("UPDATE core.external_ids SET entity_id = %s WHERE entity_type = 'OCCURRENCE' AND entity_id = %s AND source_id = 'dep:PKd089'", (NEW, OLD)); log.append(("move external id dep:PKd089", c.rowcount))
c.execute("UPDATE core.occurrence_commodities SET is_active = false WHERE occurrence_id = %s AND is_active", (OLD,)); log.append(("deactivate commodities", c.rowcount))
for tbl in DERIVED:
    c.execute(f"DELETE FROM {tbl} WHERE occurrence_id = %s", (OLD,)); log.append((f"delete {tbl}", c.rowcount))
c.execute("""UPDATE core.occurrences SET is_active = false, modified_by = %s, modified_date = now(), comments = coalesce(comments, '') || %s WHERE occurrence_id = %s""",
          (TAG, f" | MERGED 2026-12-17 into occurrence {NEW} (USGS PKd052, same Loe Shilman carbonatite, same point and commodities)", OLD)); log.append(("deactivate duplicate", c.rowcount))
c.execute("""UPDATE core.occurrences SET modified_by = %s, modified_date = now(), comments = coalesce(comments, '') || %s WHERE occurrence_id = %s""",
          (TAG, " | Also USGS deposit PKd089 (same compilation; deposit type 'Magmatic, carbonatite', province given as North-West Frontier; merged 2026-12-17). "
                "Now Khyber District, Khyber Pakhtunkhwa. Literature also reports REE, Nb, U and Th here (library doc 1052).", NEW)); log.append(("note on keeper", c.rowcount))
for r in log: print(r)
if DRY: g.rollback(); print("DRY RUN - rolled back")
else:
    BAK.write_text(json.dumps(bak, default=str, indent=1), encoding="utf-8"); g.commit(); print("merged", OLD, "->", NEW, "| backup", BAK.name)
