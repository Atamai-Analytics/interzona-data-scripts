"""Load the open global mine-production database (Jasansky et al. 2023) for metal and mineral mines (2026-11-29).

Source: Jasansky, S., Lieber, M., Giljum, S., Maus, V. (2023) "An open database on global coal and metal mine production",
Scientific Data 10, 52; Zenodo 10.5281/zenodo.7369478 v1.0.3 (CC BY 4.0). Downloaded 29 Nov 2026 on user OK into
D:/CriticalMineralsDB/Global/Jasansky_mine_production_2023. Values were compiled from company reports 2000-2020; every row carries
the compiler's source_id (citation + URL in core.mine_production_sources). Coal sites and fossil-fuel rows are NOT loaded.

Tables (all new; prefix mine_production_):
- core.mine_production_sites      one row per mine / processing site / sub-site (site_id = source facility_id), MultiPoint 4326,
                                   occurrence_id = matched core.occurrences row (name similarity + within 10 km), link_method.
- core.mine_production            yearly streams: record_type 'material' (ore mined/processed, concentrate: tonnes, overall grade)
                                   and 'commodity' (contained / produced commodity: tonnes, grade, recovery, sold, payable).
- core.mine_production_reserves   reserve figures as compiled (mostly 2018-2019).
- core.mine_production_ownership  owners/operators as compiled (mostly 2018-2019) - historical, never overrides current ownership.
- core.mine_production_sources    source_id -> citation + URL.
Grades are in ppm as compiled (10,000 ppm = 1 %).

Rollback: python mine_production_jasansky_20261129.py --undo   (drops the five tables and the data_sources row)
Usage: python mine_production_jasansky_20261129.py [--dry | --undo | --link-only]
"""
import io, os, sys
import pandas as pd
import psycopg2
import pyogrio
from shapely import wkb
from shapely.geometry import MultiPoint, Point

DRY = "--dry" in sys.argv
UNDO = "--undo" in sys.argv
LINK_ONLY = "--link-only" in sys.argv
HERE = os.path.dirname(os.path.abspath(__file__))
TAG = "mine_production_jasansky_20261129"
D = "D:/CriticalMineralsDB/Global/Jasansky_mine_production_2023/unz/data/"
SS = "JASANSKY_MINE_PRODUCTION_2023"

DDL = """
CREATE TABLE core.mine_production_sources (
  source_id   text PRIMARY KEY,
  citation    text,
  url         text
);
CREATE TABLE core.mine_production_sites (
  site_id               text PRIMARY KEY,
  name                  text NOT NULL,
  other_names           text,
  sub_site_name         text,
  facility_type         text,      -- Mine / Smelter / Refinery / Concentrator ... as compiled
  primary_commodity     text,
  commodities_products  text,
  equipment             text,      -- Open pit / Underground ...
  production_start      integer,
  production_end        integer,
  activity_status       text,      -- sparse, as compiled
  activity_status_year  integer,
  surface_area_km2      numeric,
  concession_area_km2   numeric,
  country_name          text,
  gid_0                 text,
  source_id             text,
  comment               text,
  geom                  geometry(MultiPoint, 4326),
  occurrence_id         integer REFERENCES core.occurrences(occurrence_id),
  link_method           text,      -- 'name+distance' (trigram similarity >= 0.35 within 10 km) / NULL = not linked
  link_distance_m       numeric,
  created_by            varchar NOT NULL DEFAULT CURRENT_USER,
  created_date          timestamptz NOT NULL DEFAULT now()
);
CREATE TABLE core.mine_production (
  production_id        integer GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  site_id              text NOT NULL REFERENCES core.mine_production_sites(site_id) ON DELETE CASCADE,
  year                 integer NOT NULL,   -- year in which the reporting period ends
  record_type          text NOT NULL,      -- 'material' (ore / concentrate stream) or 'commodity' (contained or produced commodity)
  stream               text,               -- material rows: Ore mined / Ore processed / Concentrate / NM Mineral
  material_id          text,
  material_name        text,
  commodity_id         text,               -- commodity rows only
  commodity_name       text,
  value_tonnes         numeric,
  grade_ppm            numeric,            -- material rows: overall grade; commodity rows: grade of that commodity
  recovery_rate        numeric,
  yield_ppm            numeric,
  amount_sold_tonnes   numeric,
  payable_tonnes       numeric,
  mine_processing      text,
  reporting_period     text,               -- blank = calendar year
  source_id            text,
  comment              text,
  src_row_id           integer
);
CREATE INDEX mine_production_site_idx ON core.mine_production (site_id, year);
CREATE INDEX mine_production_commodity_idx ON core.mine_production (commodity_name, year);
CREATE TABLE core.mine_production_reserves (
  site_id                 text NOT NULL REFERENCES core.mine_production_sites(site_id) ON DELETE CASCADE,
  year                    integer,
  material_id             text,
  material_name           text,
  commodity_id            text,
  commodity_name          text,
  ore_tonnes              numeric,
  commodity_tonnes        numeric,
  grade_ppm               numeric,
  source_id               text,
  comment                 text
);
CREATE TABLE core.mine_production_ownership (
  site_id     text NOT NULL REFERENCES core.mine_production_sites(site_id) ON DELETE CASCADE,
  year        integer,
  owners      text,
  operators   text,
  source_id   text,
  comment     text
);
COMMENT ON TABLE core.mine_production IS 'Mine-level production 2000-2020 compiled from company reports by Jasansky et al. (2023), CC BY 4.0; coal excluded. Coverage is partial (about 1,170 mines with data, years vary by mine) and ends in 2020: never present as current output or as a complete national total.';
COMMENT ON TABLE core.mine_production_ownership IS 'Owners/operators as compiled by Jasansky et al. (mostly 2018-2019). Historical: check current ownership elsewhere.';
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

if UNDO:
    c.execute("""DROP TABLE IF EXISTS core.mine_production, core.mine_production_reserves, core.mine_production_ownership,
                 core.mine_production_sites, core.mine_production_sources""")
    c.execute("DELETE FROM core.data_sources WHERE source_system=%s AND created_by=%s", (SS, TAG))
    g.commit(); print("undone"); sys.exit()


def nz(v):
    if v is None: return None
    try:
        if v != v: return None
    except Exception: pass
    s = str(v).replace("\t", " ").replace("\r", " ").replace("\n", " ").replace("\\", "/").strip()
    return s if s != "" and s.upper() != "NA" else None


def ival(v):
    v = nz(v)
    return None if v is None else int(float(v))


def copy(table, cols, rows):
    buf = io.StringIO(); n = 0
    for t in rows:
        buf.write("\t".join("\\N" if v is None else str(v) for v in t) + "\n"); n += 1
    buf.seek(0)
    if not DRY:
        c.copy_expert(f"COPY {table} ({', '.join(cols)}) FROM STDIN", buf)
    print(table, n)


if not LINK_ONLY:
    mats = pd.read_csv(D + "material_ids.csv")
    mname = dict(zip(mats.material_id, mats.material_name))
    fossil = set(mats[mats.material_category.str.startswith("ff_")].material_id)
    fac = pyogrio.read_dataframe(D + "facilities.gpkg")
    fac = fac[fac.primary_commodity.fillna("") != "Coal"]
    keep = set(fac.facility_id)
    print("sites kept (coal excluded):", len(keep))
    if not DRY:
        c.execute(DDL)

    def geom(gm):
        if gm is None or gm.is_empty: return None
        if isinstance(gm, Point): gm = MultiPoint([gm])
        return wkb.dumps(gm, hex=True, srid=4326)

    copy("core.mine_production_sites",
         ["site_id", "name", "other_names", "sub_site_name", "facility_type", "primary_commodity", "commodities_products", "equipment",
          "production_start", "production_end", "activity_status", "activity_status_year", "surface_area_km2", "concession_area_km2",
          "country_name", "gid_0", "source_id", "comment", "geom"],
         ((nz(r.facility_id), nz(r.facility_name), nz(r.facility_other_names), nz(r.sub_site_name), nz(r.facility_type),
           nz(r.primary_commodity), nz(r.commodities_products), nz(r.facility_equipment), ival(r.production_start), ival(r.production_end),
           nz(r.activity_status), ival(r.activity_status_year), nz(r.surface_area_sq_km), nz(r.concession_area_sq_km), nz(r.country),
           nz(r.GID_0), nz(r.source_id), nz(r.comment), geom(r.geometry)) for r in fac.itertuples(index=False)))

    mi = pd.read_csv(D + "minerals.csv", low_memory=False)
    mi = mi[mi.facility_id.isin(keep) & ~mi.material.isin(fossil)]
    co = pd.read_csv(D + "commodities.csv", low_memory=False)
    co = co[co.facility_id.isin(keep) & ~co.material.isin(fossil) & ~co.commodity.isin(fossil)]
    cols = ["site_id", "year", "record_type", "stream", "material_id", "material_name", "commodity_id", "commodity_name", "value_tonnes",
            "grade_ppm", "recovery_rate", "yield_ppm", "amount_sold_tonnes", "payable_tonnes", "mine_processing", "reporting_period",
            "source_id", "comment", "src_row_id"]
    rows = [(r.facility_id, ival(r.year), "material", nz(r.type), nz(r.material), mname.get(r.material), None, None, nz(r.value_tonnes),
             nz(r.overall_grade_ppm), None, None, nz(r.amount_sold_tonnes), None, nz(r.mine_processing), nz(r.reporting_period),
             nz(r.source_id), nz(r.comment), int(r.id)) for r in mi.itertuples(index=False)]
    rows += [(r.facility_id, ival(r.year), "commodity", None, nz(r.material), mname.get(r.material), nz(r.commodity), mname.get(r.commodity),
              nz(r.value_tonnes), nz(r.grade_ppm), nz(r.recovery_rate), nz(r.yield_ppm), nz(r.amount_sold_tonnes), nz(r.metal_payable_tonnes),
              nz(r.mine_processing), nz(r.reporting_period), nz(r.source_id), nz(r.comment), int(r.id)) for r in co.itertuples(index=False)]
    copy("core.mine_production", cols, rows)

    rs = pd.read_csv(D + "reserves.csv", low_memory=False)
    rs = rs[rs.facility_id.isin(keep) & ~rs.material.isin(fossil)]
    copy("core.mine_production_reserves",
         ["site_id", "year", "material_id", "material_name", "commodity_id", "commodity_name", "ore_tonnes", "commodity_tonnes", "grade_ppm",
          "source_id", "comment"],
         ((r.facility_id, ival(r.year), nz(r.material), mname.get(r.material), nz(r.commodity), mname.get(r.commodity),
           nz(r.mineral_value_tonnes), nz(r.commodity_value_tonnes), nz(r.grade_ppm), nz(r.source_id), nz(r.comment))
          for r in rs.itertuples(index=False)))

    ow = pd.read_csv(D + "ownership.csv", low_memory=False)
    ow = ow[ow.facility_id.isin(keep)]
    copy("core.mine_production_ownership", ["site_id", "year", "owners", "operators", "source_id", "comment"],
         ((r.facility_id, ival(r.year), nz(r.owners), nz(r.operators), nz(r.source_id), nz(r.comment)) for r in ow.itertuples(index=False)))

    src = pd.read_csv(D + "source_ids.csv")
    copy("core.mine_production_sources", ["source_id", "citation", "url"],
         ((nz(r.source_id), nz(r.sources), nz(r.source_urls)) for r in src.drop_duplicates("source_id").itertuples(index=False)))
    if DRY:
        print("dry run: nothing written"); sys.exit()
    c.execute("CREATE INDEX mine_production_sites_geom_idx ON core.mine_production_sites USING gist (geom)")
    c.execute("""INSERT INTO core.data_sources (source_system, publisher, dataset_name, licence, licence_url, attribution_required,
                 attribution_text, is_loaded, licence_status, caveats, evidence_location, evidence_date, is_active, created_by, created_date)
                 VALUES (%s, 'Jasansky, Lieber, Giljum & Maus (2023), Scientific Data 10, 52 (WU Vienna)',
                 'Open database on global coal and metal mine production, v1.0.3: metal/mineral mines only (core.mine_production*)',
                 'CC BY 4.0', 'https://zenodo.org/records/7369478', true,
                 'Source: Jasansky et al. (2023), An open database on global coal and metal mine production, Scientific Data 10:52, doi:10.5281/zenodo.7369478 (CC BY 4.0); original company reports per row.',
                 true, 'Cleared: CC BY 4.0 on the Zenodo record',
                 'Compiled from company reports 2000-2020; partial coverage (years vary by mine) and ends 2020; ownership mostly 2018-2019; coal excluded on load. Not current output and not national totals.',
                 'D:/CriticalMineralsDB/Global/Jasansky_mine_production_2023', '2026-11-29', true, %s, now())""", (SS, TAG))
    c.execute("""GRANT SELECT ON core.mine_production, core.mine_production_sites, core.mine_production_reserves,
                 core.mine_production_ownership, core.mine_production_sources TO cm_app_readonly""")
    g.commit()

# Link sites to occurrences: best trigram name match within 10 km (similarity on name or other names >= 0.35).
c.execute("UPDATE core.mine_production_sites SET occurrence_id=NULL, link_method=NULL, link_distance_m=NULL")
c.execute("""
WITH cand AS (
  SELECT s.site_id, o.occurrence_id,
         ST_Distance(s.geom::geography, o.geog) AS d,
         greatest(similarity(lower(o.name), lower(s.name)),
                  coalesce(similarity(lower(o.name), lower(s.sub_site_name)), 0),
                  coalesce((SELECT max(similarity(lower(o.name), lower(trim(x)))) FROM unnest(string_to_array(s.other_names, ',')) x), 0)) AS sim
  FROM core.mine_production_sites s
  JOIN core.occurrences o ON o.is_active AND o.geog IS NOT NULL AND ST_DWithin(o.geog, s.geom::geography, 10000)
  WHERE s.geom IS NOT NULL
), best AS (
  SELECT DISTINCT ON (site_id) site_id, occurrence_id, d FROM cand WHERE sim >= 0.35 ORDER BY site_id, sim DESC, d
)
UPDATE core.mine_production_sites s SET occurrence_id = b.occurrence_id, link_method = 'name+distance', link_distance_m = round(b.d::numeric)
FROM best b WHERE b.site_id = s.site_id""")
print("sites linked:", c.rowcount)
g.commit()
