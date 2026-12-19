"""See-also notes on the two Young-Davidson records (2026-12-19).

1276208 'Young Davidson' (current lode-gold mine, OMI MDI41P15NE00014, ICMM, MYB 2024) and 1410565 'Young-Davidson Mine' (historic
1934-1957 mine, OMI MDI41P15NE00017, porphyry) are separate Ontario Mineral Inventory records about 1.1 km apart. They stay separate
(user decision 19 Dec 2026); each gets a note naming the other so answers do not treat them as unrelated mines or as one record.

Previous comments are saved in young_davidson_see_also_bak_20261219.json next to this script; --undo restores them.
Usage: python add_young_davidson_see_also_20261219.py [--dry] | --undo
"""
import sys, json, psycopg2
from pathlib import Path

DRY, UNDO = "--dry" in sys.argv, "--undo" in sys.argv
TAG = "add_young_davidson_see_also_20261219"
HERE = Path(__file__).resolve().parent
BAK = HERE / "young_davidson_see_also_bak_20261219.json"
ENV = {k.strip(): v.strip().strip('"').strip("'") for k, v in (l.split("=", 1) for l in (HERE.parent / ".env").read_text(encoding="utf-8").splitlines()
                                                                 if "=" in l and not l.startswith("#"))}
g = psycopg2.connect(host=ENV["LITHODAT_DB_HOST"], port=ENV["LITHODAT_DB_PORT"], dbname="interzona_cm", user=ENV["LITHODAT_DB_USER"],
                     password=ENV["LITHODAT_DB_PASSWORD"])
c = g.cursor()

NOTES = {
    1276208: ("See also occurrence 1410565 'Young-Davidson Mine' (OMI MDI41P15NE00017): the historic Young-Davidson mine, worked 1934-1957, "
              "a separate Ontario Mineral Inventory record about 1.1 km away. This record is the current operation; the 1934-1957 production "
              "belongs to that record, not this one."),
    1410565: ("See also occurrence 1276208 'Young Davidson' (OMI MDI41P15NE00014): the current Young-Davidson gold mine (Alamos Gold), "
              "a separate Ontario Mineral Inventory record about 1.1 km away. This record is the historic 1934-1957 mine only; recent "
              "production, resources, capacity and ownership are on that record."),
}

if UNDO:
    if not BAK.exists(): sys.exit("nothing to undo: " + BAK.name + " not found")
    for r in json.loads(BAK.read_text(encoding="utf-8")):
        c.execute("UPDATE core.occurrences SET comments = %s, modified_by = %s, modified_date = %s WHERE occurrence_id = %s",
                  (r["comments"], r["modified_by"], r["modified_date"], r["occurrence_id"]))
        print("restored", r["occurrence_id"], c.rowcount)
    if DRY: g.rollback(); print("DRY RUN - rolled back")
    else: g.commit(); BAK.unlink(); print("COMMITTED - backup removed")
    sys.exit()

if BAK.exists(): sys.exit(BAK.name + " exists: already applied (run --undo first)")
c.execute("SELECT occurrence_id, comments, modified_by, modified_date::text, is_active FROM core.occurrences WHERE occurrence_id = ANY(%s)", (list(NOTES),))
rows = c.fetchall()
assert len(rows) == 2 and all(r[4] for r in rows), "both records must exist and be active"
assert not any("See also occurrence" in (r[1] or "") for r in rows), "a see-also note is already there"
for oid, note in NOTES.items():
    c.execute("""UPDATE core.occurrences SET comments = coalesce(comments || ' | ', '') || %s, modified_by = %s, modified_date = now()
                 WHERE occurrence_id = %s""", (note, TAG, oid))
    print("note added", oid, c.rowcount)
if DRY: g.rollback(); print("DRY RUN - rolled back")
else:
    BAK.write_text(json.dumps([dict(zip(["occurrence_id", "comments", "modified_by", "modified_date"], r[:4])) for r in rows], indent=1), encoding="utf-8")
    g.commit(); print("COMMITTED - backup", BAK.name)
