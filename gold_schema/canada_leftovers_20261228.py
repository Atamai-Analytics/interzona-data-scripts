"""Provinces for the Canadian sites still filed only under 'Canada', and positions for the ones plotted in the wrong place.   --dry | --apply | --undo
Province: from the record's own text, checked against the position, or a public source (see WHY). The other 19 are merged by merge_canada_leftovers_20261228.py.
Positions: GeoNames points (CC BY 4.0), marked approximate. Undo restores every changed row from the backup file.
After --apply: load_ucdp_ged_20261214.py --derive, build_conflict_exposure.py, build_facility_clusters.py, build_facility_supersede.py, fill_site_layers (new TAG)."""
import json, os, sys
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
from load_gbase_grids_20261222 import connect
TAG, BK = "canada_leftovers_20261228", os.path.join(HERE, "canada_leftovers_backup_20261228.json")
MODE = [a for a in ("--dry", "--apply", "--undo") if a in sys.argv]; assert len(MODE) == 1, __doc__
MODE = MODE[0]; con, c = connect(); con.rollback(); con.autocommit = False; c.execute("SET statement_timeout = '60s'")
QC, NL, ON, NS, SK, AB, BC, MB, NU, YT = 1082, 1078, 1080, 1079, 1083, 1074, 1075, 1076, 1085, 1086
PROV = {QC: [1244863, 1244865, 1244874, 1244899, 1244901, 1244917, 1244923, 1244926, 1244946, 1244954], NL: [1244902, 1248107, 324467, 1275821], ON: [1244912, 339233],
        NS: [1244931, 1244936], SK: [1248113, 1248118, 549224], AB: [528941], BC: [466441], MB: [339277], NU: [1274697, 1275741], YT: [528965, 569190, 487707]}
# id: (lat, lon, accuracy, GeoNames place)
MOVE = {1244865: (45.65009, -74.63258, "TOWN_CENTROID", "Grenville-sur-la-Rouge"), 1244874: (45.36678, -73.56588, "TOWN_CENTROID", "Saint-Constant"),
        1244899: (54.80022, -66.83183, "TOWN_CENTROID", "Schefferville"), 1244901: (50.15811, -66.48718, "TOWN_CENTROID", "Pointe-Noire (Sept-Iles)"),
        1244917: (45.40008, -73.58248, "TOWN_CENTROID", "Sainte-Catherine"), 1244923: (47.85095, -74.34757, "AREA_CENTROID", "Lac Letondal"),
        1244926: (47.83334, -69.39897, "TOWN_CENTROID", "Saint-Modeste"), 1244946: (47.83334, -69.39897, "TOWN_CENTROID", "Saint-Modeste"),
        1244954: (45.25008, -74.13253, "TOWN_CENTROID", "Salaberry-de-Valleyfield"), 549224: (50.33332, -102.26769, "TOWN_CENTROID", "Whitewood"),
        339233: (48.36687, -80.98309, "AREA_CENTROID", "Carman Bay"), 466441: (59.69944, -133.37027, "AREA_CENTROID", "Ruby Mountain, near Atlin")}
WHY = {1244923: "the Quebec government's mine list names this mine 'Lac Letondal'", 339233: "the source latitude 78.38 is a typing error for 48.38",
       466441: "the source position is in Idaho", 549224: "the source position is in Manitoba, the record's text and references are for Saskatchewan",
       339277: "the source text says Ontario, but the site is in Manitoba's Thompson nickel belt", 528941: "the source text says Ontario, but the plant is at Redwater, Alberta",
       1275821: "Global Energy Monitor lists the mine in Newfoundland and Labrador; the site is close to the Quebec border", 324467: "the deposit lies across the Quebec border; the source record says Newfoundland and Labrador"}
LAYERS = ["core.occurrence_geology_map", "core.occurrence_water_risk"]     # per-point rows of a moved site: removed here, refilled by fill_site_layers
COLS = ["jurisdiction_id", "comments", "position_accuracy", "modified_by", "modified_date"]
IDS = sorted(i for v in PROV.values() for i in v); assert len(IDS) == len(set(IDS)) == 29 and set(MOVE) <= set(IDS)


def undo(b):
    for r in b["occ"]:
        c.execute(f"UPDATE core.occurrences SET geom=%s::geometry, {', '.join(k + '=%s' for k in COLS)} WHERE occurrence_id=%s", [r["geom"]] + [r[k] for k in COLS] + [r["occurrence_id"]])
    for t, rows in b["layers"].items():
        c.execute(f"DELETE FROM {t} WHERE occurrence_id = ANY(%s)", (list(MOVE),))
        c.execute(f"INSERT INTO {t} OVERRIDING SYSTEM VALUE SELECT (x::{t}).* FROM unnest(%s::text[]) x", (rows,))


def fp():
    out = []
    for t in ["core.occurrences"] + LAYERS:
        c.execute(f"SELECT md5(string_agg(x::text,'|' ORDER BY x::text)), count(*) FROM {t} x WHERE occurrence_id = ANY(%s)", (IDS,)); out.append(c.fetchone())
    return out


if MODE == "--undo":
    undo(json.load(open(BK, encoding="utf-8"))); con.commit(); print("restored", len(IDS)); sys.exit()
f0 = fp()
c.execute(f"SELECT occurrence_id, name, is_active, jurisdiction_id, geom::text, comments, position_accuracy, modified_by, modified_date::text FROM core.occurrences WHERE occurrence_id = ANY(%s) FOR UPDATE", (IDS,))
occ = {r[0]: dict(zip(["occurrence_id", "name", "is_active", "jurisdiction_id", "geom", "comments", "position_accuracy", "modified_by", "modified_date"], r)) for r in c.fetchall()}
assert len(occ) == 29 and all(r["is_active"] and r["jurisdiction_id"] == 796 for r in occ.values())
backup = {"occ": [occ[i] for i in IDS], "layers": {}}
for t in LAYERS:
    c.execute(f"DELETE FROM {t} x WHERE occurrence_id = ANY(%s) RETURNING x::text", (list(MOVE),)); backup["layers"][t] = [r[0] for r in c.fetchall()]; print(t, "removed", c.rowcount)
names = {}; c.execute("SELECT jurisdiction_id, name FROM core.jurisdictions WHERE parent_jurisdiction_id = 796"); names = dict(c.fetchall())
OLDTXT = "placed at the GeoNames town point (GeoNames 'Québec' from 'Province of Quebec'); the facility is somewhere near that town"
for j, ids in PROV.items():
    for i in ids:
        com = occ[i]["comments"]; note = f" | Province set to {names[j]} 28 Dec 2026" + (f" ({WHY[i]})" if i in WHY else "") + "."
        c.execute("UPDATE core.occurrences SET jurisdiction_id=%s, modified_by=%s, modified_date=now() WHERE occurrence_id=%s", (j, TAG, i))
        if i in MOVE:
            la, lo, acc, place = MOVE[i]
            if i > 1244000:
                assert com.count(OLDTXT) == 1, i; com = com.replace(OLDTXT, f"placed at the GeoNames point for {place}; the facility is somewhere near there")
            note += f" Position moved 28 Dec 2026 to the GeoNames point for {place} (CC BY 4.0): approximate."
            c.execute("UPDATE core.occurrences SET geom=ST_SetSRID(ST_MakePoint(%s,%s),4326), position_accuracy=%s WHERE occurrence_id=%s", (lo, la, acc, i))
        c.execute("UPDATE core.occurrences SET comments=%s WHERE occurrence_id=%s", (com + note, i))
c.execute("""SELECT o.occurrence_id, o.name, j.name, round(o.lat::numeric,3), round(o.lon::numeric,3), o.position_accuracy, round((ST_Distance(o.geog, (b.g::geometry)::geography)/1000)::numeric)::int
             FROM core.occurrences o JOIN core.jurisdictions j USING (jurisdiction_id) JOIN unnest(%s::int[], %s::text[]) b(i,g) ON b.i=o.occurrence_id ORDER BY j.name, 2""",
          (IDS, [occ[i]["geom"] for i in IDS]))
for r in c.fetchall(): print("  ", *r[:6], f"moved {r[6]} km" if r[6] else "")
c.execute("SELECT count(*) FROM core.occurrences WHERE is_active AND jurisdiction_id=796"); print("still without a province (before merges):", c.fetchone()[0])
if MODE == "--dry":
    undo(json.loads(json.dumps(backup))); print("UNDO TEST:", "OK" if fp() == f0 else "FAILED"); con.rollback(); print("DRY RUN - rolled back")
else:
    assert not os.path.exists(BK), BK; json.dump(backup, open(BK, "w", encoding="utf-8"), ensure_ascii=False); con.commit(); print("COMMITTED")
