"""Move two USGS Minerals Yearbook 2024 facilities off same-named towns in the wrong Australian state (23 Dec 2026).

The 11 Nov load placed facilities at the GeoNames town named in the USGS location text; these two matched a town in another state:
  1244536 McArthur River open pit mine  'McArthur, Northern Territory' -> Macarthur, Canberra. Now Geoscience Australia OZMIN ENO 333587 (occurrence 1096016)
  1244569 Windimurra vanadium mine      'Paynesville, Western Australia' -> Paynesville, Victoria. Now WA MINEDEX site S0223611 (occurrence 810893)
Per-point rows (geology map unit, water risk) are rebuilt here; conflict figures and facility clusters by the scripts below.

  python fix_myb2024_state_20261223.py --dry | (none) | --undo
  then: load_ucdp_ged_20261214.py --derive ; build_conflict_exposure.py ; build_facility_clusters.py ; build_facility_supersede.py
"""
import os, sys
import psycopg2

TAG = "fix_myb2024_state_20261223"
BAK, GEO, WAT = "core.occurrences_position_bak_20261223", "core.myb2024_fix_geology_20261223", "core.myb2024_fix_water_20261223"
DRY, UNDO = "--dry" in sys.argv, "--undo" in sys.argv
FIX = [  # occurrence, wrong point, record that holds the site position, its source
    (1244536, (-35.40885, 149.12696), 1096016, "Macarthur, Canberra", "Geoscience Australia OZMIN record 'McArthur River' (ENO 333587, CC BY 4.0)"),
    (1244569, (-37.91886, 147.71944), 810893, "Paynesville, Victoria", "WA DEMIRS MINEDEX site S0223611 'Windimurra Resources Group' (CC BY 4.0)"),
]
IDS = [f[0] for f in FIX]


def connect():
    e = {}
    for l in open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".env"), encoding="utf-8"):
        if "=" in l and not l.lstrip().startswith("#"):
            k, v = l.split("=", 1); e[k.strip()] = v.strip().strip('"').strip("'")
    g = psycopg2.connect(host=e["LITHODAT_DB_HOST"], port=e["LITHODAT_DB_PORT"], dbname="interzona_cm", user=e["LITHODAT_DB_USER"], password=e["LITHODAT_DB_PASSWORD"])
    return g, g.cursor()


def clear(c):
    for t in ("core.occurrence_geology_map", "core.occurrence_water_risk"):
        c.execute(f"DELETE FROM {t} WHERE occurrence_id = ANY(%s)", (IDS,))


def apply(c):
    c.execute("SELECT to_regclass(%s)", (BAK,))
    if c.fetchone()[0]: sys.exit("already applied (run --undo first)")
    c.execute(f"CREATE TABLE {BAK} AS SELECT occurrence_id, geom, position_accuracy, comments, modified_by, modified_date FROM core.occurrences WHERE occurrence_id = ANY(%s)", (IDS,))
    c.execute(f"CREATE TABLE {GEO} AS SELECT * FROM core.occurrence_geology_map WHERE occurrence_id = ANY(%s)", (IDS,))
    c.execute(f"CREATE TABLE {WAT} AS SELECT * FROM core.occurrence_water_risk WHERE occurrence_id = ANY(%s)", (IDS,))
    c.execute(f"COMMENT ON TABLE {BAK} IS %s", (f"{TAG}: before the fix; restore with {TAG}.py --undo",))
    clear(c)
    for oid, (la, lo), ref, town, src in FIX:
        note = f"POSITION CORRECTED (23 Dec 2026): the town point ({la}, {lo}) was {town}, a same-named place in the wrong state. Now the mine position from {src}, occurrence {ref}."
        c.execute("""UPDATE core.occurrences o SET geom = r.geom, position_accuracy = NULL, comments = concat_ws(E'\\n', nullif(o.comments, ''), %s), modified_by = %s, modified_date = now()
                     FROM core.occurrences r WHERE o.occurrence_id = %s AND r.occurrence_id = %s AND r.is_active AND r.position_accuracy IS NULL
                       AND abs(o.lat - %s) < 0.0001 AND abs(o.lon - %s) < 0.0001""", (note, TAG, oid, ref, la, lo))
        if c.rowcount != 1: sys.exit(f"{oid}: not at the expected wrong point, or reference {ref} not usable - nothing written")
    c.execute("""INSERT INTO core.occurrence_geology_map (occurrence_id, unit_id, polygon_id) SELECT DISTINCT ON (o.occurrence_id) o.occurrence_id, p.unit_id, p.polygon_id
                 FROM core.occurrences o JOIN core.geology_map_polygons p ON ST_Intersects(p.geom, o.geom) WHERE o.occurrence_id = ANY(%s) ORDER BY o.occurrence_id, ST_Area(p.geom)""", (IDS,)); print("geology rows", c.rowcount)
    c.execute("""INSERT INTO core.occurrence_water_risk (occurrence_id, string_id, pfaf_id) SELECT DISTINCT ON (o.occurrence_id) o.occurrence_id, u.string_id, u.pfaf_id
                 FROM core.occurrences o JOIN core.water_risk_units u ON ST_Intersects(u.geom, o.geom) WHERE o.occurrence_id = ANY(%s) ORDER BY o.occurrence_id, u.area_km2""", (IDS,)); print("water-risk rows", c.rowcount)
    c.execute("""SELECT o.occurrence_id, o.name, o.lat, o.lon, o.position_accuracy, m.unit_id, w.string_id FROM core.occurrences o LEFT JOIN core.occurrence_geology_map m USING (occurrence_id)
                 LEFT JOIN core.occurrence_water_risk w USING (occurrence_id) WHERE o.occurrence_id = ANY(%s) ORDER BY 1""", (IDS,))
    for r in c.fetchall(): print("  ", r)


def undo(c):
    c.execute("SELECT to_regclass(%s)", (BAK,))
    if not c.fetchone()[0]: sys.exit("nothing to undo")
    clear(c)
    c.execute(f"INSERT INTO core.occurrence_geology_map SELECT * FROM {GEO}"); c.execute(f"INSERT INTO core.occurrence_water_risk SELECT * FROM {WAT}")
    c.execute(f"""UPDATE core.occurrences o SET geom = b.geom, position_accuracy = b.position_accuracy, comments = b.comments, modified_by = b.modified_by, modified_date = b.modified_date
                  FROM {BAK} b WHERE b.occurrence_id = o.occurrence_id AND o.modified_by = %s""", (TAG,)); print("restored", c.rowcount)
    c.execute(f"DROP TABLE {BAK}, {GEO}, {WAT}")


if __name__ == "__main__":
    g, c = connect()
    (undo if UNDO else apply)(c)
    if DRY: g.rollback(); print("DRY - rolled back")
    else: g.commit(); print("COMMITTED - now run the rebuilds")
