"""Load two open global mine-footprint polygon layers and link them to core.occurrences (2026-11-29).

Sources (both CC BY 4.0, downloaded 29 Nov 2026 on user OK into D:/CriticalMineralsDB/Global):
- XU_SURFACE_MINING_2025: Xu et al. (2026) "Global surface mining and land reclamation time series 1985-2022", ESSD 18, 6293;
  Zenodo 10.5281/zenodo.17085099, Global_mine_polygons_74726.shp (EPSG:4326). Each polygon has a status from satellite trends over
  the recent five years to 2022 (bare-soil %, NDVI, night lights): 1 = active (still being disturbed/expanding), 0 = stable (no trend),
  -1 = closed (re-greening / reclamation signal). NOT an operating status reported by any company or government.
- TANG_WERNER_2023: Tang & Werner (2023) "Global mining footprint mapped from high-resolution satellite imagery", Commun. Earth
  Environ. 4:134; Zenodo 10.5281/zenodo.7894216 v2 (EASE-Grid equal-area CRS, reprojected to 4326). No usable attributes (its
  Name field holds digitising labels such as 'Placemark'), so only geometry and area are kept.

Tables
- core.mine_footprints: one row per polygon (source_system, source_ref, status, area_ha, country_name, geom MultiPolygon 4326).
- core.occurrence_footprints: occurrence -> footprint where an active occurrence lies inside the polygon or within 1 km of it
  (distance_m 0 = inside), from both layers.

Rollback: python mine_footprints_20261129.py --undo  (drops both tables and the two data_sources rows).
Occurrences whose position_accuracy is REGIONAL or UNRELIABLE (country/province placeholders, see
fix_placeholder_positions_20261218.py) are never linked: their point is not the site.
Usage: python mine_footprints_20261129.py [--dry | --undo | --link-only]
"""
import io, os, sys, time
import psycopg2
import pyogrio
from shapely import make_valid, wkb, force_2d
from shapely.geometry import MultiPolygon, Polygon, GeometryCollection

DRY = "--dry" in sys.argv
UNDO = "--undo" in sys.argv
LINK_ONLY = "--link-only" in sys.argv
HERE = os.path.dirname(os.path.abspath(__file__))
TAG = "mine_footprints_20261129"
XU = "D:/CriticalMineralsDB/Global/Xu_surface_mining_2025/unz/Global_mine_polygons_74726.shp"
TW = "D:/CriticalMineralsDB/Global/TangWerner_mining_footprint_2023/74548_projected_polygons.shp"
XU_STATUS = {1: "active", 0: "stable", -1: "closed"}

DDL = """
CREATE TABLE core.mine_footprints (
  footprint_id   integer GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  source_system  text NOT NULL,          -- XU_SURFACE_MINING_2025 / TANG_WERNER_2023
  source_ref     text NOT NULL,          -- row id in the source file
  status         text,                   -- Xu only: active / stable / closed (satellite trend, recent 5 years to 2022)
  area_ha        numeric,
  country_name   text,                   -- as given by Xu (NULL for Tang & Werner; use the geometry)
  attrs          jsonb,                  -- other source attributes (Xu trend flags, green-cover shares)
  geom           geometry(MultiPolygon, 4326) NOT NULL,
  created_by     varchar NOT NULL DEFAULT CURRENT_USER,
  created_date   timestamptz NOT NULL DEFAULT now(),
  UNIQUE (source_system, source_ref)
);
COMMENT ON TABLE core.mine_footprints IS 'Satellite-mapped surface mining footprints (pits, dumps, tailings, plant areas) from two open global datasets (CC BY 4.0). Status (Xu only) is a satellite trend class for the recent five years to 2022, not a reported operating status. The two sources overlap heavily: do not add their counts or areas together.';
CREATE TABLE core.occurrence_footprints (
  occurrence_id  integer NOT NULL REFERENCES core.occurrences(occurrence_id),
  footprint_id   integer NOT NULL REFERENCES core.mine_footprints(footprint_id) ON DELETE CASCADE,
  distance_m     numeric NOT NULL,       -- 0 = occurrence point inside the polygon
  PRIMARY KEY (occurrence_id, footprint_id)
);
COMMENT ON TABLE core.occurrence_footprints IS 'Occurrence points inside or within 1 km of a mapped mine footprint. Proximity only: a footprint near a point may belong to a neighbouring mine.';
"""


def env():
    e = {}
    for l in open(os.path.join(HERE, "..", ".env"), encoding="utf-8"):
        l = l.strip()
        if l and not l.startswith("#") and "=" in l:
            k, v = l.split("=", 1); e[k.strip()] = v.strip().strip('"').strip("'")
    return e


E = env()
g = psycopg2.connect(host=E["LITHODAT_DB_HOST"], port=E["LITHODAT_DB_PORT"], dbname="interzona_cm", user=E["LITHODAT_DB_USER"],
                     password=E["LITHODAT_DB_PASSWORD"])
c = g.cursor()
c.execute("SET statement_timeout = 0")

if UNDO:
    c.execute("DROP TABLE IF EXISTS core.occurrence_footprints; DROP TABLE IF EXISTS core.mine_footprints;")
    c.execute("DELETE FROM core.data_sources WHERE source_system IN ('XU_SURFACE_MINING_2025','TANG_WERNER_2023') AND created_by=%s", (TAG,))
    g.commit(); print("undone"); sys.exit()


def to_multi(geom):
    if geom is None or geom.is_empty:
        return None
    geom = force_2d(geom)
    if not geom.is_valid:
        geom = make_valid(geom)
    if isinstance(geom, Polygon):
        return MultiPolygon([geom])
    if isinstance(geom, MultiPolygon):
        return geom
    if isinstance(geom, GeometryCollection):
        polys = []
        for p in geom.geoms:
            if isinstance(p, Polygon): polys.append(p)
            elif isinstance(p, MultiPolygon): polys.extend(p.geoms)
        return MultiPolygon(polys) if polys else None
    return None


def clean(s):
    return None if s is None else str(s).replace("\t", " ").replace("\n", " ").replace("\\", "/")


def rows_xu():
    df = pyogrio.read_dataframe(XU)
    import json
    for r in df.itertuples(index=False):
        m = to_multi(r.geometry)
        if m is None: continue
        attrs = {"ndvi_trend": r.NDVI, "bare_soil_trend": r.BSP, "night_lights_trend": r.NTL, "world_region": r.wld_rgn,
                 "stable_green_share": r.stableGree, "green_2021": r.Green2021, "green_2023": r.Green_2023, "ha_erased": r.Ha_erased}
        attrs = {k: (None if v != v else v) for k, v in attrs.items()}
        yield ("XU_SURFACE_MINING_2025", str(r.Row), XU_STATUS.get(int(r.status)), round(float(r.Hectare), 3), clean(r.country_na),
               json.dumps(attrs), wkb.dumps(m, hex=True, srid=4326))


def rows_tw():
    df = pyogrio.read_dataframe(TW).to_crs(4326)
    for r in df.itertuples(index=False):
        m = to_multi(r.geometry)
        if m is None: continue
        yield ("TANG_WERNER_2023", str(r.OBJECTID), None, round(float(r.Shape_Area) / 10000.0, 3), None, None,
               wkb.dumps(m, hex=True, srid=4326))


def copy(rows, batch=5000):
    n = 0; buf = io.StringIO()

    def flush(b):
        b.seek(0)
        if not DRY:
            c.copy_expert("COPY core.mine_footprints (source_system, source_ref, status, area_ha, country_name, attrs, geom) FROM STDIN", b)
    for t in rows:
        buf.write("\t".join("\\N" if v is None else str(v) for v in t) + "\n"); n += 1
        if n % batch == 0:
            flush(buf); buf = io.StringIO()
    flush(buf)
    return n


if not LINK_ONLY:
    t0 = time.time()
    if not DRY:
        c.execute(DDL)
    nx = copy(rows_xu()); print("Xu polygons", nx, round(time.time() - t0), "s")
    nt = copy(rows_tw()); print("Tang & Werner polygons", nt, round(time.time() - t0), "s")
    if DRY:
        print("dry run: nothing written"); sys.exit()
    c.execute("CREATE INDEX mine_footprints_geom_idx ON core.mine_footprints USING gist (geom)")
    c.execute("CREATE INDEX mine_footprints_geog_idx ON core.mine_footprints USING gist ((geom::geography))")
    c.execute("CREATE INDEX mine_footprints_src_idx ON core.mine_footprints (source_system, status)")
    for ss, pub, name, url, doi in [
        ("XU_SURFACE_MINING_2025", "Xu et al. (2026), Earth System Science Data 18, 6293",
         "Global surface mining and land reclamation time series 1985-2022: 74,726 mine polygons with satellite activity status (core.mine_footprints)",
         "https://zenodo.org/records/17085099", "10.5281/zenodo.17085099"),
        ("TANG_WERNER_2023", "Tang, L. & Werner, T.T. (2023), Communications Earth & Environment 4, 134",
         "Global mining footprint mapped from high-resolution satellite imagery: 74,548 polygons, v2 (core.mine_footprints)",
         "https://zenodo.org/records/7894216", "10.5281/zenodo.7894216")]:
        c.execute("""INSERT INTO core.data_sources (source_system, publisher, dataset_name, licence, licence_url, attribution_required,
                     attribution_text, is_loaded, licence_status, caveats, evidence_location, evidence_date, is_active, created_by, created_date)
                     VALUES (%s,%s,%s,'CC BY 4.0',%s,true,%s,true,'Cleared: CC BY 4.0 on the Zenodo record',%s,%s,'2026-11-29',true,%s,now())""",
                  (ss, pub, name, url, f"Source: {pub}, doi:{doi} (CC BY 4.0).",
                   "Satellite-mapped footprints, not licence or concession boundaries. Xu status is a trend class for the recent five years to 2022 (bare soil, NDVI, night lights), not a reported operating status. The two layers overlap: never add their counts or areas.",
                   url, TAG))
    c.execute("GRANT SELECT ON core.mine_footprints, core.occurrence_footprints TO cm_app_readonly")
    g.commit()

# Links: active occurrences inside or within 1 km of a footprint, from BOTH layers (each misses mines the other has: Xu lacks Escondida's main pit).
t0 = time.time()
c.execute("SET statement_timeout = 0")
c.execute("TRUNCATE core.occurrence_footprints")
for ss, extra in [("XU_SURFACE_MINING_2025", ""),
                  ("TANG_WERNER_2023", "")]:
    c.execute(f"""INSERT INTO core.occurrence_footprints (occurrence_id, footprint_id, distance_m)
                  SELECT o.occurrence_id, f.footprint_id, round(ST_Distance(o.geog, f.geom::geography)::numeric, 0)
                  FROM core.occurrences o JOIN core.mine_footprints f
                    ON f.source_system = %s AND ST_DWithin(f.geom::geography, o.geog, 1000)
                  WHERE o.is_active AND o.geog IS NOT NULL AND coalesce(o.position_accuracy, '') NOT IN ('REGIONAL', 'UNRELIABLE') {extra}""", (ss,))
    print(ss, "links", c.rowcount, round(time.time() - t0), "s")
c.execute("CREATE INDEX IF NOT EXISTS occurrence_footprints_fp_idx ON core.occurrence_footprints (footprint_id)")
g.commit()
c.execute("""SELECT count(DISTINCT occurrence_id), count(DISTINCT footprint_id) FROM core.occurrence_footprints""")
print("occurrences linked, footprints linked:", c.fetchone())
