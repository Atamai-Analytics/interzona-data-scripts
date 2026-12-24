"""Apply the reviewed positions of USGS Minerals Yearbook 2024 facilities placed at a same-named town in the wrong state (23 Dec 2026).

data/myb2024_state_decisions_20261223.csv holds one decision per record (146; the two in fix_myb2024_state_20261223.py are done):
  SITE           position of a surveyed record already in core.occurrences (ref_occurrence); position_accuracy NULL
  TOWN_CENTROID  the right town (GeoNames)      AREA_CENTROID  district, city or locality      REGIONAL  only the province is known
  KEEP           plotted town is right, the published state is not; nothing written
Geology unit, water-risk unit and mine-footprint links are rebuilt here, except for REGIONAL, which gets none.

  python fix_myb2024_state_review_20261223.py --dry | (none) | --undo
  then: load_ucdp_ged_20261214.py --derive ; build_conflict_exposure.py ; build_facility_clusters.py ; build_facility_supersede.py
"""
import csv, os, sys
import psycopg2
from fix_myb2024_state_20261223 import connect

TAG = "fix_myb2024_state_review_20261223"
HERE = os.path.dirname(os.path.abspath(__file__))
BAK = "core.occurrences_position_bak_20261223b"
LINKS = {"core.occurrence_geology_map": "core.myb2024_review_geology_20261223", "core.occurrence_water_risk": "core.myb2024_review_water_20261223", "core.occurrence_footprints": "core.myb2024_review_footprints_20261223"}
DATE = "23 Dec 2026"
DRY, UNDO = "--dry" in sys.argv, "--undo" in sys.argv
ROWS = [r for r in csv.DictReader(open(os.path.join(HERE, "data", "myb2024_state_decisions_20261223.csv"), encoding="utf-8")) if r["decision"] != "KEEP"]
IDS = [int(r["occurrence_id"]) for r in ROWS]
LINKED = [int(r["occurrence_id"]) for r in ROWS if r["decision"] != "REGIONAL"]


def apply(c):
    c.execute("SELECT to_regclass(%s)", (BAK,))
    if c.fetchone()[0]: sys.exit("already applied (run --undo first)")
    c.execute(f"CREATE TABLE {BAK} AS SELECT occurrence_id, geom, position_accuracy, comments, modified_by, modified_date FROM core.occurrences WHERE occurrence_id = ANY(%s)", (IDS,))
    c.execute(f"COMMENT ON TABLE {BAK} IS %s", (f"{TAG}: before the fix; restore with {TAG}.py --undo",))
    for t, b in LINKS.items():
        c.execute(f"CREATE TABLE {b} AS SELECT * FROM {t} WHERE occurrence_id = ANY(%s)", (IDS,))
        c.execute(f"DELETE FROM {t} WHERE occurrence_id = ANY(%s)", (IDS,)); print(t, "old rows", c.rowcount)
    for r in ROWS:
        d, ref = r["decision"], r["ref_occurrence"]
        what = {"SITE": f"Now the site position of occurrence {ref}: ", "TOWN_CENTROID": "Now the town point: ", "AREA_CENTROID": "Now an area point, not the site: ", "REGIONAL": "Now a province point only: "}[d]
        note = f"POSITION CORRECTED ({DATE}): was at {r['old_town']}, {r['old_state']} ({r['old_lat']}, {r['old_lon']}), which {r.get('problem') or 'does not match the published location'}. {what}{r['reason']}."
        c.execute("""UPDATE core.occurrences SET geom = ST_SetSRID(ST_MakePoint(%s, %s), 4326), position_accuracy = %s, comments = concat_ws(E'\\n', nullif(comments, ''), %s), modified_by = %s, modified_date = now()
                     WHERE occurrence_id = %s AND is_active AND position_accuracy = 'TOWN_CENTROID' AND abs(lat - %s) < 0.0001 AND abs(lon - %s) < 0.0001""",
                  (float(r["new_lon"]), float(r["new_lat"]), None if d == "SITE" else d, note, TAG, r["occurrence_id"], float(r["old_lat"]), float(r["old_lon"])))
        if c.rowcount != 1: sys.exit(f"{r['occurrence_id']}: not at the reviewed point - nothing written")
    print("moved", len(ROWS))
    c.execute("""INSERT INTO core.occurrence_geology_map (occurrence_id, unit_id, polygon_id) SELECT DISTINCT ON (o.occurrence_id) o.occurrence_id, p.unit_id, p.polygon_id
                 FROM core.occurrences o JOIN core.geology_map_polygons p ON ST_Intersects(p.geom, o.geom) WHERE o.occurrence_id = ANY(%s) ORDER BY o.occurrence_id, ST_Area(p.geom)""", (LINKED,)); print("geology rows", c.rowcount)
    c.execute("""INSERT INTO core.occurrence_water_risk (occurrence_id, string_id, pfaf_id) SELECT DISTINCT ON (o.occurrence_id) o.occurrence_id, u.string_id, u.pfaf_id
                 FROM core.occurrences o JOIN core.water_risk_units u ON ST_Intersects(u.geom, o.geom) WHERE o.occurrence_id = ANY(%s) ORDER BY o.occurrence_id, u.area_km2""", (LINKED,)); print("water-risk rows", c.rowcount, "of", len(LINKED))
    c.execute("""INSERT INTO core.occurrence_footprints (occurrence_id, footprint_id, distance_m) SELECT o.occurrence_id, f.footprint_id, round(ST_Distance(o.geog, f.geom::geography)::numeric, 0)
                 FROM core.occurrences o JOIN core.mine_footprints f ON ST_DWithin(f.geom::geography, o.geog, 1000) WHERE o.occurrence_id = ANY(%s)""", (LINKED,)); print("footprint links", c.rowcount)
    c.execute(f"GRANT SELECT ON {', '.join([BAK, *LINKS.values()])} TO cm_app_readonly")


def undo(c):
    c.execute("SELECT to_regclass(%s)", (BAK,))
    if not c.fetchone()[0]: sys.exit("nothing to undo")
    for t, b in LINKS.items():
        c.execute(f"DELETE FROM {t} WHERE occurrence_id = ANY(%s)", (IDS,)); c.execute(f"INSERT INTO {t} SELECT * FROM {b}"); print(t, "restored", c.rowcount)
    c.execute(f"""UPDATE core.occurrences o SET geom = b.geom, position_accuracy = b.position_accuracy, comments = b.comments, modified_by = b.modified_by, modified_date = b.modified_date
                  FROM {BAK} b WHERE b.occurrence_id = o.occurrence_id AND o.modified_by = %s""", (TAG,)); print("restored", c.rowcount)
    c.execute(f"DROP TABLE {', '.join([BAK, *LINKS.values()])}")


if __name__ == "__main__":
    g, c = connect()
    (undo if UNDO else apply)(c)
    if DRY: g.rollback(); print("DRY - rolled back")
    else: g.commit(); print("COMMITTED")
