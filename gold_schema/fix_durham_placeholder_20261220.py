"""Move six USGS MRDS North Pennine mines off a Durham-city placeholder point (20 Dec 2026).

MRDS gives these six records one shared point, 54.7823 -1.5642 (Durham city, about 25 km east of the orefield), and the
18 Dec placeholder fix (fix_placeholder_positions_20261218.py) did not catch it. The site positions below come from
the BGS Borehole Index (OGL, snapshot Oct 2026; holes and shafts named after the mine), converted from British National Grid:

  467221 Groverake        GROVERAKE U/G A & B                                  NY 89825 44108  site
  467971 Redburn Mine     REDBURN MINE E1-E3 (underground holes)               NY 91334 43825  site
  447050 Burtree Pasture  BURTREE PASTURE B-1 / B-2                            NY 85625 41108  site
  467271 Rookhope         ROOKHOPE W.B PB MINE BOLTS BURN ENGINE SHAFT         NY 93670 42803  site (Boltsburn, the Rookhope mine)
  488399 Beaumont         ALLENHEADS No. 1 (1969-70); the 1970s Beaumont Mine was the reopened Allenheads mine
                                                                               NY 86041 45385  AREA_CENTROID (Allenheads mine area)
  447079 Whiteheaps       no sourced site position (the BGS 'Whiteheaps' shaft is a coal shaft near Tow Law) -> REGIONAL, position kept

Derived rows held by these records: core.occurrence_water_risk (rebuilt here at the new positions, not for REGIONAL) and
core.conflict_proximity (rebuilt by the UCDP step). Backup core.occurrences_position_bak_20261220 + core.durham_fix_links_20261220.

  python fix_durham_placeholder_20261220.py --dry     apply and roll back
  python fix_durham_placeholder_20261220.py           apply, then: load_ucdp_ged_20261214.py --derive, build_conflict_exposure.py,
                                                      build_facility_clusters.py, build_facility_supersede.py
  python fix_durham_placeholder_20261220.py --undo    restore positions, flags, comments and water-risk rows (then the same rebuilds)
"""
import os, sys
import psycopg2
from pyproj import Transformer

TAG = "fix_durham_placeholder_20261220"
BAK = "core.occurrences_position_bak_20261220"
LINKS = "core.durham_fix_links_20261220"
HERE = os.path.dirname(os.path.abspath(__file__))
DRY, UNDO = "--dry" in sys.argv, "--undo" in sys.argv
OLD = (54.7823, -1.5642)
SRC = "BGS Borehole Index (Open Government Licence)"
FIX = [  # occurrence_id, name, easting, northing, position_accuracy, BGS record
    (467221, "Groverake", 389825, 544108, None, "GROVERAKE U/G A & B (NY 89825 44108)"),
    (467971, "Redburn Mine", 391334, 543825, None, "REDBURN MINE E1-E3 (NY 91334 43825)"),
    (447050, "Burtree Pasture Mine", 385625, 541108, None, "BURTREE PASTURE B-1 and B-2 (NY 856 411)"),
    (467271, "Rookhope", 393670, 542803, None, "ROOKHOPE W.B PB MINE BOLTS BURN ENGINE SHAFT (NY 93670 42803); the Rookhope (Boltsburn) mine"),
    (488399, "Beaumont", 386041, 545385, "AREA_CENTROID", "ALLENHEADS No. 1 (NY 86041 45385); the 1970s Beaumont Mine was the reopened Allenheads mine, so the position is the Allenheads mine area"),
    (447079, "Whiteheaps", None, None, "REGIONAL", None),
]
IDS = [f[0] for f in FIX]


def connect():
    e = {}
    for l in open(os.path.join(HERE, "..", ".env"), encoding="utf-8"):
        l = l.strip()
        if l and not l.startswith("#") and "=" in l:
            k, v = l.split("=", 1); e[k.strip()] = v.strip().strip('"').strip("'")
    g = psycopg2.connect(host=e["LITHODAT_DB_HOST"], port=e["LITHODAT_DB_PORT"], dbname="interzona_cm", user=e["LITHODAT_DB_USER"], password=e["LITHODAT_DB_PASSWORD"])
    return g, g.cursor()


def note(name, rec, pa):
    if pa == "REGIONAL":
        return (f"POSITION (20 Dec 2026): the source point ({OLD[0]}, {OLD[1]}) is Durham city, shared by six MRDS North Pennine mines - not the site. "
                f"No site position was found (Whiteheaps is in the Derwent valley part of the North Pennine orefield). Do not use it for distances or map overlays.")
    return (f"POSITION (20 Dec 2026): the source point ({OLD[0]}, {OLD[1]}) was Durham city, shared by six MRDS North Pennine mines. Moved to the {SRC} "
            f"record {rec}.")


def apply(c):
    c.execute("SELECT to_regclass(%s)", (BAK,))
    if c.fetchone()[0]: sys.exit(f"{BAK} exists - already applied (run --undo first)")
    c.execute("SELECT occurrence_id, round(lat::numeric, 4), round(lon::numeric, 4) FROM core.occurrences WHERE occurrence_id = ANY(%s)", (IDS,))
    bad = [r for r in c.fetchall() if (float(r[1]), float(r[2])) != OLD]
    if bad: sys.exit(f"records not at the Durham point any more: {bad}")
    c.execute(f"""CREATE TABLE {BAK} AS SELECT occurrence_id, geom, position_accuracy, comments, modified_by, modified_date
                  FROM core.occurrences WHERE occurrence_id = ANY(%s)""", (IDS,))
    c.execute(f"COMMENT ON TABLE {BAK} IS %s", (f"{TAG}: positions, flags and comments before the fix; restore with {TAG}.py --undo",))
    c.execute(f"CREATE TABLE {LINKS} AS SELECT * FROM core.occurrence_water_risk WHERE occurrence_id = ANY(%s)", (IDS,))
    c.execute("DELETE FROM core.occurrence_water_risk WHERE occurrence_id = ANY(%s)", (IDS,)); print("water-risk rows removed", c.rowcount)
    T = Transformer.from_crs(27700, 4326, always_xy=True)
    for oid, name, e, n, pa, rec in FIX:
        if e is None:
            c.execute("""UPDATE core.occurrences SET position_accuracy = %s, comments = CASE WHEN coalesce(comments, '') = '' THEN %s ELSE comments || E'\\n' || %s END,
                         modified_by = %s, modified_date = now() WHERE occurrence_id = %s""", (pa, note(name, rec, pa), note(name, rec, pa), TAG, oid))
        else:
            lon, lat = T.transform(e, n)
            c.execute("""UPDATE core.occurrences SET geom = ST_SetSRID(ST_MakePoint(%s, %s), 4326), position_accuracy = %s,
                         comments = CASE WHEN coalesce(comments, '') = '' THEN %s ELSE comments || E'\\n' || %s END, modified_by = %s, modified_date = now()
                         WHERE occurrence_id = %s""", (round(lon, 6), round(lat, 6), pa, note(name, rec, pa), note(name, rec, pa), TAG, oid))
        assert c.rowcount == 1, oid
    moved = [f[0] for f in FIX if f[2] is not None]
    c.execute("""INSERT INTO core.occurrence_water_risk (occurrence_id, string_id, pfaf_id)
                 SELECT DISTINCT ON (o.occurrence_id) o.occurrence_id, u.string_id, u.pfaf_id
                 FROM core.occurrences o JOIN core.water_risk_units u ON ST_Intersects(u.geom, o.geom)
                 WHERE o.occurrence_id = ANY(%s) ORDER BY o.occurrence_id, u.area_km2""", (moved,)); print("water-risk rows rebuilt", c.rowcount)
    c.execute(f"GRANT SELECT ON {BAK}, {LINKS} TO cm_app_readonly")
    c.execute("""SELECT occurrence_id, name, round(lat::numeric, 4), round(lon::numeric, 4), position_accuracy,
                        round((ST_Distance(geog, ST_MakePoint(-2.13, 54.78)::geography) / 1000)::numeric, 1) km_from_rookhope_area
                 FROM core.occurrences WHERE occurrence_id = ANY(%s) ORDER BY 1""", (IDS,))
    for r in c.fetchall(): print("  ", r)


def undo(c):
    c.execute("SELECT to_regclass(%s)", (BAK,))
    if not c.fetchone()[0]: sys.exit("nothing to undo")
    c.execute("DELETE FROM core.occurrence_water_risk WHERE occurrence_id = ANY(%s)", (IDS,))
    c.execute(f"INSERT INTO core.occurrence_water_risk SELECT * FROM {LINKS}"); print("water-risk rows restored", c.rowcount)
    c.execute(f"""UPDATE core.occurrences o SET geom = b.geom, position_accuracy = b.position_accuracy, comments = b.comments,
                         modified_by = b.modified_by, modified_date = b.modified_date
                  FROM {BAK} b WHERE b.occurrence_id = o.occurrence_id AND o.modified_by = %s""", (TAG,)); print("occurrences restored", c.rowcount)
    c.execute(f"DROP TABLE {LINKS}, {BAK}")


if __name__ == "__main__":
    g, c = connect()
    if UNDO:
        undo(c); g.commit(); print("UNDONE - now rerun the UCDP and facility rebuilds"); sys.exit()
    apply(c)
    if DRY:
        g.rollback(); print("DRY - rolled back"); sys.exit()
    g.commit(); print("COMMITTED - now run the UCDP and facility rebuilds")
