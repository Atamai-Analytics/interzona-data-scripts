"""Load WRI Aqueduct 4.0 water risk and link it to core.occurrences (2026-12-01).

Source: World Resources Institute, Aqueduct 4.0 (Kuzma et al. 2023, "Aqueduct 4.0: Updated decision-relevant global water risk
indicators", Technical Note, doi:10.46830/writn.23.00061), CC BY 4.0. aqueduct-4-0-water-risk-data.zip (261.5 MB, release
Y2023M07D05) downloaded 1 Dec 2026 on user OK into D:/CriticalMineralsDB/Global/WRI_Aqueduct40. Data dictionary:
github.com/wri/Aqueduct40/blob/master/data_dictionary_water-risk-atlas.md.

Tables (new):
- core.water_risk_units      68,506 baseline polygons (HydroBASINS level-6 basin x GADM province x WHYMAP aquifer; key string_id):
                              the 13 baseline indicators (raw / score 0-5 / cat -1..4 / label) as columns, the overall and grouped
                              water-risk scores for the DEFAULT and MINING weighting schemes, everything else in attrs (jsonb), geom.
                              Baseline = long-term conditions 1979-2019.
- core.water_risk_future     projections per basin (pfaf_id), long format: scenario bau (SSP3-RCP7.0) / opt (SSP1-RCP2.6) /
                              pes (SSP5-RCP8.5), year 2030 (2015-2045) / 2050 (2035-2065) / 2080 (2065-2095), indicator ws water stress /
                              wd depletion / iv interannual variability / sv seasonal variability / ba available blue water cm/yr /
                              ww gross demand cm/yr, raw, score, cat, label (median of 5 GCMs).
- core.occurrence_water_risk occurrence -> string_id + pfaf_id (point in polygon).

Rollback: python water_risk_aqueduct_20261201.py --undo
Occurrences whose position_accuracy is REGIONAL or UNRELIABLE (country/province placeholders, see
fix_placeholder_positions_20261218.py) are never linked: their point is not the site.
Usage: python water_risk_aqueduct_20261201.py [--dry | --undo | --link-only]
"""
import io, json, os, re, sys, time
import pandas as pd
import psycopg2
import pyogrio
from shapely import make_valid, wkb, force_2d
from shapely.geometry import MultiPolygon, Polygon, GeometryCollection

DRY = "--dry" in sys.argv
UNDO = "--undo" in sys.argv
LINK_ONLY = "--link-only" in sys.argv
HERE = os.path.dirname(os.path.abspath(__file__))
TAG = "water_risk_aqueduct_20261201"
SS = "WRI_AQUEDUCT_40"
B = "D:/CriticalMineralsDB/Global/WRI_Aqueduct40/unz/Aqueduct40_waterrisk_download_Y2023M07D05/"
GDB = B + "GDB/Aq40_Y2023D07M05.gdb"
FUT = B + "CVS/Aqueduct40_future_annual_y2023m07d05.csv"

IND = ["bws", "bwd", "iav", "sev", "gtd", "rfr", "cfr", "drr", "ucw", "cep", "udw", "usa", "rri"]
GROUPED = [f"w_awr_{s}_{g}_{t}" for s in ("def", "min") for g in ("qan", "qal", "rrr", "tot") for t in ("score", "cat", "label")]

cols_ind = []
for i in IND:
    cols_ind += [f"{i}_raw numeric", f"{i}_score numeric", f"{i}_cat integer", f"{i}_label text"]
cols_grp = [f"{c} {'text' if c.endswith('label') else ('integer' if c.endswith('cat') else 'numeric')}" for c in GROUPED]
DDL = f"""
CREATE TABLE core.water_risk_units (
  string_id   text PRIMARY KEY,
  aq30_id     integer,
  pfaf_id     bigint,
  gid_1       text,
  aqid        integer,
  gid_0       text,
  name_0      text,
  name_1      text,
  area_km2    numeric,
  {', '.join(cols_ind)},
  {', '.join(cols_grp)},
  attrs       jsonb,
  geom        geometry(MultiPolygon, 4326)
);
CREATE TABLE core.water_risk_future (
  pfaf_id     bigint NOT NULL,
  scenario    text NOT NULL,     -- bau = business as usual (SSP3-RCP7.0), opt = optimistic (SSP1-RCP2.6), pes = pessimistic (SSP5-RCP8.5)
  year        integer NOT NULL,  -- 2030 (2015-2045), 2050 (2035-2065), 2080 (2065-2095)
  indicator   text NOT NULL,     -- ws, wd, iv, sv, ba (cm/yr), ww (cm/yr)
  raw         numeric,
  score       numeric,
  cat         integer,
  label       text,
  PRIMARY KEY (pfaf_id, scenario, year, indicator)
);
CREATE TABLE core.occurrence_water_risk (
  occurrence_id integer PRIMARY KEY REFERENCES core.occurrences(occurrence_id),
  string_id     text NOT NULL REFERENCES core.water_risk_units(string_id) ON DELETE CASCADE,
  pfaf_id       bigint
);
COMMENT ON TABLE core.water_risk_units IS 'WRI Aqueduct 4.0 baseline water risk (1979-2019 conditions) by basin x province x aquifer unit, CC BY 4.0. Scores 0-5; cat -1 = arid and low water use / no data. Modelled indicators, not validated measurements.';
COMMENT ON TABLE core.water_risk_future IS 'WRI Aqueduct 4.0 projections by HydroBASINS level-6 basin (pfaf_id): three scenarios x 2030/2050/2080, median of 5 GCMs. CC BY 4.0.';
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
    c.execute("DROP TABLE IF EXISTS core.occurrence_water_risk, core.water_risk_future, core.water_risk_units")
    c.execute("DELETE FROM core.data_sources WHERE source_system=%s AND created_by=%s", (SS, TAG))
    g.commit(); print("undone"); sys.exit()


def to_multi(geom):
    if geom is None or geom.is_empty: return None
    geom = force_2d(geom)
    if not geom.is_valid: geom = make_valid(geom)
    if isinstance(geom, Polygon): return MultiPolygon([geom])
    if isinstance(geom, MultiPolygon): return geom
    if isinstance(geom, GeometryCollection):
        ps = []
        for p in geom.geoms:
            if isinstance(p, Polygon): ps.append(p)
            elif isinstance(p, MultiPolygon): ps.extend(p.geoms)
        return MultiPolygon(ps) if ps else None
    return None


def val(v):
    if v is None: return None
    try:
        if v != v: return None
    except Exception: pass
    s = str(v).replace("\t", " ").replace("\n", " ").replace("\\", "/")
    return s if s != "" else None


def copy_rows(table, cols, rows, batch=5000):
    n = 0; buf = io.StringIO()

    def flush(b):
        b.seek(0)
        if not DRY: c.copy_expert(f"COPY {table} ({', '.join(cols)}) FROM STDIN", b)
    for t in rows:
        buf.write("\t".join("\\N" if v is None else v for v in t) + "\n"); n += 1
        if n % batch == 0: flush(buf); buf = io.StringIO()
    flush(buf)
    print(table, n)


if not LINK_ONLY:
    t0 = time.time()
    if not DRY: c.execute(DDL)
    df = pyogrio.read_dataframe(GDB, layer="baseline_annual")
    print("baseline polygons read", len(df), round(time.time() - t0), "s")
    key = ["string_id", "aq30_id", "pfaf_id", "gid_1", "aqid", "gid_0", "name_0", "name_1", "area_km2"]
    indc = [f"{i}_{t}" for i in IND for t in ("raw", "score", "cat", "label")]
    typed = set(key + indc + GROUPED + ["geometry"])
    other = [col for col in df.columns if col not in typed and not col.startswith(("Shape_", "string_id_", "aq30_id_"))]

    def intish(v):
        v = val(v)
        return None if v is None else str(int(float(v)))

    def rows():
        for r in df.itertuples(index=False):
            d = r._asdict()
            m = to_multi(d["geometry"])
            attrs = {k: (None if (isinstance(d[k], float) and d[k] != d[k]) else d[k]) for k in other}
            out = [val(d["string_id"]), intish(d["aq30_id"]), intish(d["pfaf_id"]), val(d["gid_1"]), intish(d["aqid"]), val(d["gid_0"]),
                   val(d["name_0"]), val(d["name_1"]), val(d["area_km2"])]
            for col in indc: out.append(intish(d[col]) if col.endswith("_cat") else val(d[col]))
            for col in GROUPED: out.append(intish(d.get(col)) if col.endswith("_cat") else val(d.get(col)))
            out.append(json.dumps(attrs, default=str).replace("\\", "\\\\"))
            out.append(wkb.dumps(m, hex=True, srid=4326) if m is not None else None)
            yield out
    copy_rows("core.water_risk_units", key + indc + GROUPED + ["attrs", "geom"], rows())

    fu = pd.read_csv(FUT, low_memory=False)
    pat = re.compile(r"^(bau|opt|pes)(30|50|80)_(ws|wd|iv|sv|ba|ww)_x_([rslc])$")
    recs = {}
    for col in fu.columns:
        m = pat.match(col)
        if m: recs.setdefault(m.groups()[:3], {})[m.group(4)] = col

    def frows():
        for r in fu.itertuples(index=False):
            d = r._asdict()
            pf = intish(d["pfaf_id"])
            for (sc, yr, ind), cs in recs.items():
                vals = {k: d.get(cn) for k, cn in cs.items()}
                if all(v is None or (isinstance(v, float) and v != v) for v in vals.values()): continue
                yield [pf, sc, str(2000 + int(yr)), ind, val(vals.get("r")), val(vals.get("s")), intish(vals.get("c")), val(vals.get("l"))]
    copy_rows("core.water_risk_future", ["pfaf_id", "scenario", "year", "indicator", "raw", "score", "cat", "label"], frows())
    if DRY:
        print("dry run: nothing written"); sys.exit()
    c.execute("CREATE INDEX water_risk_units_geom_idx ON core.water_risk_units USING gist (geom)")
    c.execute("CREATE INDEX water_risk_units_pfaf_idx ON core.water_risk_units (pfaf_id)")
    c.execute("CREATE INDEX water_risk_units_gid0_idx ON core.water_risk_units (gid_0)")
    c.execute("""INSERT INTO core.data_sources (source_system, publisher, dataset_name, licence, licence_url, attribution_required,
                 attribution_text, is_loaded, licence_status, caveats, evidence_location, evidence_date, is_active, created_by, created_date)
                 VALUES (%s, 'World Resources Institute (WRI)', 'Aqueduct 4.0 water risk: baseline annual indicators, grouped risk (default and mining weightings) and 2030/2050/2080 projections (core.water_risk_units, core.water_risk_future, core.occurrence_water_risk)',
                 'CC BY 4.0', 'https://www.wri.org/data/aqueduct-global-maps-40-data', true,
                 'Source: WRI Aqueduct 4.0 (Kuzma et al. 2023, doi:10.46830/writn.23.00061), CC BY 4.0.', true,
                 'Cleared: CC BY 4.0 stated on wri.org/aqueduct and in the GitHub data dictionary',
                 'Modelled indicators (PCR-GLOBWB 2 and earlier Aqueduct 3.0 inputs), not validated measurements; baseline 1979-2019; no inter-basin transfers; a deposit gets the value of the polygon it falls in.',
                 'D:/CriticalMineralsDB/Global/WRI_Aqueduct40', '2026-12-01', true, %s, now())""", (SS, TAG))
    c.execute("GRANT SELECT ON core.water_risk_units, core.water_risk_future, core.occurrence_water_risk TO cm_app_readonly")
    g.commit()
    print("loaded", round(time.time() - t0), "s")

t0 = time.time()
c.execute("TRUNCATE core.occurrence_water_risk")
c.execute("""INSERT INTO core.occurrence_water_risk (occurrence_id, string_id, pfaf_id)
             SELECT DISTINCT ON (o.occurrence_id) o.occurrence_id, u.string_id, u.pfaf_id
             FROM core.occurrences o JOIN core.water_risk_units u ON ST_Intersects(u.geom, o.geom)
             WHERE o.is_active AND o.geom IS NOT NULL AND coalesce(o.position_accuracy, '') NOT IN ('REGIONAL', 'UNRELIABLE')
             ORDER BY o.occurrence_id, u.area_km2""")
print("occurrences linked", c.rowcount, round(time.time() - t0), "s")
c.execute("CREATE INDEX IF NOT EXISTS occurrence_water_risk_sid_idx ON core.occurrence_water_risk (string_id)")
g.commit()
