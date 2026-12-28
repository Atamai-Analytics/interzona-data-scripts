"""Give newer sites their water-risk unit (WRI Aqueduct 4.0) and geology-map unit (18 Dec 2026 map layer): fills MISSING rows only, never changes one.
Same rule as the two loaders: point in polygon, smallest polygon first; placeholder positions (REGIONAL, UNRELIABLE) are left out.
Run it after any load of new occurrences.   --dry | --apply | --undo      Log for undo: core.site_layer_fill_log; give each run its own --tag=name (undo takes the same tag)"""
import sys, time
from load_gbase_grids_20261222 import connect
MODE = [a for a in ("--dry", "--apply", "--undo") if a in sys.argv]; assert len(MODE) == 1, __doc__
MODE = MODE[0]; TAG = next((a[6:] for a in sys.argv if a.startswith("--tag=")), "fill_site_layers_20261228"); con, c = connect(); con.rollback(); con.autocommit = False; c.execute("SET statement_timeout = 0")
T = {"water": "core.occurrence_water_risk", "geology": "core.occurrence_geology_map"}
if MODE == "--undo":
    for k, t in T.items(): c.execute(f"DELETE FROM {t} x USING core.site_layer_fill_log l WHERE l.tag=%s AND l.layer=%s AND l.occurrence_id=x.occurrence_id", (TAG, k)); print(k, "removed", c.rowcount)
    c.execute("DELETE FROM core.site_layer_fill_log WHERE tag=%s", (TAG,)); con.commit(); sys.exit()
OK = "o.is_active AND o.geom IS NOT NULL AND coalesce(o.position_accuracy,'') NOT IN ('REGIONAL','UNRELIABLE')"
for k, t in T.items():
    t0 = time.time(); c.execute(f"CREATE TEMP TABLE m_{k} AS SELECT o.occurrence_id, o.created_by, o.country_name, o.geom FROM core.occurrences o WHERE {OK} AND NOT EXISTS (SELECT 1 FROM {t} x WHERE x.occurrence_id=o.occurrence_id)")
    n = c.rowcount
    if k == "water": c.execute("CREATE TEMP TABLE f_water AS SELECT DISTINCT ON (o.occurrence_id) o.occurrence_id, o.created_by, u.string_id, u.pfaf_id FROM m_water o JOIN core.water_risk_units u ON ST_Intersects(u.geom,o.geom) ORDER BY o.occurrence_id, u.area_km2")
    else: c.execute("CREATE TEMP TABLE f_geology AS SELECT DISTINCT ON (o.occurrence_id) o.occurrence_id, o.created_by, p.unit_id, p.polygon_id FROM m_geology o JOIN core.geology_map_polygons p ON ST_Intersects(p.geom,o.geom) ORDER BY o.occurrence_id, ST_Area(p.geom)")
    print(f"{k}: {n:,} sites without a row, {c.rowcount:,} can be filled ({time.time()-t0:.0f} s)")
    c.execute(f"SELECT m.created_by, count(*), count(f.occurrence_id) FROM m_{k} m LEFT JOIN f_{k} f USING (occurrence_id) GROUP BY 1 ORDER BY 3 DESC, 2 DESC LIMIT 14")
    for r in c.fetchall(): print("   %-42s missing %6d  fill %6d" % r)
if MODE == "--dry":
    c.execute("""SELECT o.name, o.jurisdiction_path, u.unit_name, u.lithology_group, u.age_text, o.comments FROM f_geology f JOIN core.occurrences o USING (occurrence_id) JOIN core.geology_map_units u USING (unit_id) WHERE f.created_by='novascotia_20261227' ORDER BY md5(o.name) LIMIT 8""")
    for r in c.fetchall(): h = r[5].find("host "); print("  check:", r[0], "| map:", r[2], "/", r[3], "/", r[4], "| register:", r[5][h:h + 110] if h > 0 else "-")
    c.execute("""SELECT o.jurisdiction_path[2], count(*), count(DISTINCT f.string_id), min(split_part(f.string_id,'-',2)), max(split_part(f.string_id,'-',2)), count(*) FILTER (WHERE split_part(f.string_id,'-',2) NOT LIKE 'CAN%%') FROM f_water f JOIN core.occurrences o USING (occurrence_id) WHERE o.country_name='Canada' GROUP BY 1 ORDER BY 2 DESC LIMIT 8""")
    for r in c.fetchall(): print("  water check:", r)
    con.rollback(); print("DRY RUN: nothing written"); sys.exit()
c.execute("CREATE TABLE IF NOT EXISTS core.site_layer_fill_log (tag text NOT NULL, layer text NOT NULL, occurrence_id integer NOT NULL, created_date timestamptz DEFAULT now(), PRIMARY KEY (tag, layer, occurrence_id))"); c.execute("GRANT SELECT ON core.site_layer_fill_log TO cm_app_readonly")
c.execute("INSERT INTO core.occurrence_water_risk (occurrence_id,string_id,pfaf_id) SELECT occurrence_id,string_id,pfaf_id FROM f_water"); print("water written", c.rowcount)
c.execute("INSERT INTO core.occurrence_geology_map (occurrence_id,unit_id,polygon_id) SELECT occurrence_id,unit_id,polygon_id FROM f_geology"); print("geology written", c.rowcount)
for k in T: c.execute(f"INSERT INTO core.site_layer_fill_log (tag,layer,occurrence_id) SELECT %s,%s,occurrence_id FROM f_{k}", (TAG, k))
con.commit(); print("COMMITTED")
