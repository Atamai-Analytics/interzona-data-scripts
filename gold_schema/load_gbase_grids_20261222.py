"""BGS G-BASE gridded geochemistry (Open Government Licence) -> interzona_cm, 22 Dec 2026.

Only the OPEN gridded products are loaded - the underlying sample (point) data is BGS-licensed and is NOT here (licence email drafted
22 Dec: D:/CriticalMineralsDB/Documents/Licence_Evidence/BGS_UK).

  1. UK stream sediment geochemistry (G-BASE + TellusNI): ordinary-kriged 500 m ASCII grids for 18 analytes with a kriging standard
     deviation grid each; Great Britain and Northern Ireland. https://www.bgs.ac.uk/datasets/uk-stream-sediment-geochemistry/
  2. UK Compiled Topsoil dataset (UKTS, Aug 2024): 500 m GeoTIFFs for 41 XRF analytes from 57,966 topsoil samples (1978-2014); England,
     Wales, Northern Ireland and part of Scotland. https://www.bgs.ac.uk/datasets/uk-topsoil-geochemistry/
  Both: "Gridded data free for commercial, research and public use under the Open Government Licence."
  Credit: "Contains British Geological Survey materials (c) UKRI 2026".

Tables (all British National Grid 500 m cells; the two grids are offset by 250 m, so they are kept apart):
  core.gbase_layers                (layer_id, product, analyte, name, units, column_name, sd_column, percentile_breaks, source_url)
  core.gbase_stream_sediment_cells (cell_id, x_bng, y_bng, geom point 4326, <analyte> + <analyte>_sd ...)
  core.gbase_topsoil_cells         (cell_id, x_bng, y_bng, geom, <analyte> ...)
  core.occurrence_gbase            (occurrence_id, ss_cell_id, ts_cell_id) for active UK occurrences with a site position
Files: D:/CriticalMineralsDB/UK/G-BASE_grids/raw (zips as downloaded), unz/ (extracted).

  python load_gbase_grids_20261222.py --dry     build everything, check, roll back
  python load_gbase_grids_20261222.py           load
  python load_gbase_grids_20261222.py --undo    drop the four tables and the data_sources rows
"""
import csv, io, os, re, sys, zipfile, glob
import numpy as np
import psycopg2
import rasterio
from pyproj import Transformer

TAG = "load_gbase_grids_20261222"
ROOT = "D:/CriticalMineralsDB/UK/G-BASE_grids"
DRY, UNDO = "--dry" in sys.argv, "--undo" in sys.argv
CREDIT = "Contains British Geological Survey materials (c) UKRI 2026"
SS_URL = "https://www.bgs.ac.uk/datasets/uk-stream-sediment-geochemistry/"
TS_URL = "https://www.bgs.ac.uk/datasets/uk-topsoil-geochemistry/"
HERE = os.path.dirname(os.path.abspath(__file__))
# stream sediment download names -> analyte (oxides are reported as wt% oxide)
SS = {"arsenic": "As", "barium": "Ba", "calcium": "CaO", "chromium": "Cr", "cobalt": "Co", "copper": "Cu", "iron": "Fe2O3", "lanthanum": "La",
      "lead": "Pb", "magnesium": "MgO", "manganese": "MnO", "nickel": "Ni", "potassium": "K2O", "rubidium": "Rb", "uranium": "U",
      "vanadium": "V", "zinc": "Zn", "zirconium": "Zr"}
TS_OXIDE = {"Al2O3", "CaO", "Fe2O3", "K2O", "MgO", "MnO", "Na2O", "P2O5", "SiO2", "TiO2"}
NAMES = {"As": "arsenic", "Ba": "barium", "Br": "bromine", "Cd": "cadmium", "Ce": "cerium", "Co": "cobalt", "Cr": "chromium", "Cs": "caesium",
         "Cu": "copper", "Ga": "gallium", "Hf": "hafnium", "I": "iodine", "La": "lanthanum", "Mo": "molybdenum", "Nb": "niobium", "Nd": "neodymium",
         "Ni": "nickel", "Pb": "lead", "Rb": "rubidium", "Sb": "antimony", "Sc": "scandium", "Se": "selenium", "Sn": "tin", "Sr": "strontium",
         "Th": "thorium", "U": "uranium", "V": "vanadium", "W": "tungsten", "Y": "yttrium", "Zn": "zinc", "Zr": "zirconium",
         "Al2O3": "aluminium (as Al2O3)", "CaO": "calcium (as CaO)", "Fe2O3": "iron (as Fe2O3)", "K2O": "potassium (as K2O)",
         "MgO": "magnesium (as MgO)", "MnO": "manganese (as MnO)", "Na2O": "sodium (as Na2O)", "P2O5": "phosphorus (as P2O5)",
         "SiO2": "silicon (as SiO2)", "TiO2": "titanium (as TiO2)"}
OCC_SKIP = ("REGIONAL", "UNRELIABLE", "TOWN_CENTROID", "COUNTY_CENTROID")


def connect():
    e = {}
    for l in open(os.path.join(HERE, "..", ".env"), encoding="utf-8"):
        l = l.strip()
        if l and not l.startswith("#") and "=" in l:
            k, v = l.split("=", 1); e[k.strip()] = v.strip().strip('"').strip("'")
    g = psycopg2.connect(host=e["LITHODAT_DB_HOST"], port=e["LITHODAT_DB_PORT"], dbname="interzona_cm", user=e["LITHODAT_DB_USER"],
                         password=e["LITHODAT_DB_PASSWORD"], keepalives=1, keepalives_idle=30)
    c = g.cursor(); c.execute("SET statement_timeout = 0"); return g, c


def unzip(z, dest):
    if not os.path.isdir(dest) or not os.listdir(dest):
        os.makedirs(dest, exist_ok=True); zipfile.ZipFile(z).extractall(dest)
    return dest


def breaks(csv_path):
    """percentile class breaks from BGS's colour table: 'p5=1; p10=2.9; ...' (upper bound of each class)."""
    out = []
    for r in csv.DictReader(open(csv_path, encoding="utf-8-sig")):
        hi = r["concentration_range"].split("-")[-1].strip(); p = r["percentile_range"].split("-")[-1].strip().split()[0]
        out.append(f"p{p}={hi}")
    return "; ".join(out)


def read(path):
    with rasterio.open(path) as r:
        a = r.read(1).astype("float64"); nd = r.nodata; t = r.transform
    a[(a == nd) | ~np.isfinite(a)] = np.nan
    assert abs(t.a - 500) < 1e-6 and abs(t.e + 500) < 1e-6, (path, t)
    return a, t


def column(analyte):
    return analyte.lower()


def stream_sediment():
    layers, grids, sds, tr = [], {}, {}, None
    for el, an in SS.items():
        d = unzip(f"{ROOT}/raw/ss/{el}_grid.zip", f"{ROOT}/unz/ss_{el}")
        conc = [f for f in glob.glob(f"{d}/*.asc") if "stdev" not in f.lower()]; sd = [f for f in glob.glob(f"{d}/*.asc") if "stdev" in f.lower()]
        assert len(conc) == 1 and len(sd) == 1, (el, os.listdir(d))
        a, t = read(conc[0]); s, t2 = read(sd[0]); assert t == t2 and a.shape == s.shape
        if tr is None: tr = (t, a.shape)
        assert (t, a.shape) == tr, el
        grids[an], sds[an] = a, s
        col = glob.glob(f"{d}/*colour_table*.csv")
        layers.append(("stream_sediment", an, NAMES.get(an, an), "wt% oxide" if an in TS_OXIDE else "mg/kg", column(an), column(an) + "_sd",
                       breaks(col[0]) if col else None, SS_URL))
    return layers, grids, sds, tr


def topsoil():
    layers, grids, tr = [], {}, None
    for z in sorted(glob.glob(f"{ROOT}/raw/topsoil/*.zip")):
        an = os.path.basename(z)[:-4]; an = {"AI2O3": "Al2O3", "Ti": "TiO2"}.get(an, an)
        d = unzip(z, f"{ROOT}/unz/topsoil_{an}")
        tif = glob.glob(f"{d}/*.tif"); assert len(tif) == 1, (z, os.listdir(d))
        a, t = read(tif[0])
        if tr is None: tr = (t, a.shape)
        assert (t, a.shape) == tr, z
        grids[an] = a
        col = glob.glob(f"{d}/*colour_table*.csv")
        layers.append(("topsoil", an, NAMES.get(an, an), "wt% oxide" if an in TS_OXIDE else "mg/kg", column(an), None,
                       breaks(col[0]) if col else None, TS_URL))
    return layers, grids, tr


def load_cells(c, table, grids, sds, tr):
    (t, (nr, nc)) = tr
    valid = np.zeros((nr, nc), bool)
    for a in grids.values(): valid |= ~np.isnan(a)
    iy, ix = np.nonzero(valid)
    x = t.c + (ix + 0.5) * 500; y = t.f - (iy + 0.5) * 500
    lon, lat = Transformer.from_crs(27700, 4326, always_xy=True).transform(x, y)
    cell = iy.astype(np.int64) * nc + ix
    cols = []
    for an in grids: cols.append(column(an)); cols += [column(an) + "_sd"] if sds else []
    c.execute(f"""CREATE TABLE {table} (cell_id integer PRIMARY KEY, x_bng integer NOT NULL, y_bng integer NOT NULL, geom geometry(Point, 4326) NOT NULL,
                  {', '.join(f'"{k}" real' for k in cols)})""")
    buf = io.StringIO()
    vals = []
    for an, a in grids.items():
        vals.append(a[iy, ix])
        if sds: vals.append(sds[an][iy, ix])
    M = np.vstack(vals).T
    for i in range(len(cell)):
        row = [str(int(cell[i])), str(int(x[i])), str(int(y[i])), f"SRID=4326;POINT({lon[i]:.6f} {lat[i]:.6f})"]
        row += ["\\N" if np.isnan(v) else f"{v:.6g}" for v in M[i]]
        buf.write("\t".join(row) + "\n")
    buf.seek(0)
    c.copy_expert(f"COPY {table} (cell_id, x_bng, y_bng, geom, {', '.join(chr(34) + k + chr(34) for k in cols)}) FROM STDIN", buf)
    n = c.rowcount
    c.execute(f"CREATE INDEX ON {table} USING gist (geom)")
    c.execute(f"COMMENT ON TABLE {table} IS %s", (f"{TAG}: BGS G-BASE 500 m grid cells (British National Grid; cell_id = row * {nc} + col of a grid "
                                                     f"with top-left corner x={t.c:.0f} y={t.f:.0f}); OGL - {CREDIT}",))
    return n, (t.c, t.f, nc)


def undo(c):
    c.execute("DROP TABLE IF EXISTS core.occurrence_gbase, core.gbase_stream_sediment_cells, core.gbase_topsoil_cells, core.gbase_layers")
    c.execute("DELETE FROM core.data_sources WHERE created_by = %s", (TAG,)); print("data sources deleted", c.rowcount)


def main():
    g, c = connect()
    if UNDO:
        undo(c); g.commit(); print("UNDONE"); return
    c.execute("SELECT to_regclass('core.gbase_layers')")
    if c.fetchone()[0]: sys.exit("already loaded - run --undo first")
    ssl, ssg, sss, sst = stream_sediment(); tsl, tsg, tst = topsoil()
    print("stream sediment analytes", len(ssg), "| topsoil analytes", len(tsg), sorted(tsg))
    c.execute("""CREATE TABLE core.gbase_layers (layer_id serial PRIMARY KEY, product text NOT NULL, analyte text NOT NULL, name text, units text,
                 column_name text NOT NULL, sd_column text, percentile_breaks text, source_url text, UNIQUE (product, analyte))""")
    c.executemany("""INSERT INTO core.gbase_layers (product, analyte, name, units, column_name, sd_column, percentile_breaks, source_url)
                     VALUES (%s,%s,%s,%s,%s,%s,%s,%s)""", ssl + tsl)
    n1, g1 = load_cells(c, "core.gbase_stream_sediment_cells", ssg, sss, sst); print("stream sediment cells", n1)
    n2, g2 = load_cells(c, "core.gbase_topsoil_cells", tsg, None, tst); print("topsoil cells", n2)
    c.execute("COMMENT ON TABLE core.gbase_layers IS %s", (f"{TAG}: one row per G-BASE grid layer; percentile_breaks = upper bound of BGS's map classes "
                                                            "(p5..p100) from its colour tables; OGL - " + CREDIT,))
    # occurrence -> cell (active UK occurrences with a site position)
    c.execute(f"""CREATE TABLE core.occurrence_gbase AS
        WITH o AS (SELECT occurrence_id, ST_Transform(geom, 27700) p FROM core.occurrences
                   WHERE is_active AND country_name = 'United Kingdom' AND geom IS NOT NULL
                     AND coalesce(position_accuracy, '') NOT IN {OCC_SKIP!r}),
             k AS (SELECT occurrence_id,
                          floor(({g1[1]} - ST_Y(p)) / 500)::int * {g1[2]} + floor((ST_X(p) - {g1[0]}) / 500)::int ss,
                          floor(({g2[1]} - ST_Y(p)) / 500)::int * {g2[2]} + floor((ST_X(p) - {g2[0]}) / 500)::int ts FROM o)
        SELECT k.occurrence_id, s.cell_id ss_cell_id, t.cell_id ts_cell_id FROM k
        LEFT JOIN core.gbase_stream_sediment_cells s ON s.cell_id = k.ss LEFT JOIN core.gbase_topsoil_cells t ON t.cell_id = k.ts
        WHERE s.cell_id IS NOT NULL OR t.cell_id IS NOT NULL""")
    c.execute("ALTER TABLE core.occurrence_gbase ADD PRIMARY KEY (occurrence_id)")
    c.execute("SELECT count(*), count(ss_cell_id), count(ts_cell_id) FROM core.occurrence_gbase"); print("occurrences linked (all, ss, topsoil)", c.fetchone())
    c.execute("COMMENT ON TABLE core.occurrence_gbase IS %s", (f"{TAG}: the G-BASE 500 m cells an active UK occurrence (site position) falls in",))
    for t in ("core.gbase_layers", "core.gbase_stream_sediment_cells", "core.gbase_topsoil_cells", "core.occurrence_gbase"):
        c.execute(f"GRANT SELECT ON {t} TO cm_app_readonly")
    for src, name, url, cav in [
        ("UK_BGS_GBASE_STREAM_SEDIMENT_GRID", "BGS UK stream sediment geochemistry - kriged 500 m grids (G-BASE + TellusNI)", SS_URL,
         "Interpolated (ordinary kriging) 500 m grids with kriging standard deviation, not sample values; Great Britain and Northern Ireland; "
         "the underlying sample data is BGS-licensed and not loaded."),
        ("UK_BGS_UKTS_TOPSOIL_GRID", "BGS UK Compiled Topsoil dataset (UKTS, Aug 2024) - 500 m grids, 41 XRF analytes", TS_URL,
         "Interpolated 500 m grids from 57,966 topsoil samples (1978-2014), not sample values; England, Wales, Northern Ireland and part of "
         "Scotland; the underlying sample data is BGS-licensed and not loaded.")]:
        c.execute("""INSERT INTO core.data_sources (source_system, publisher, dataset_name, licence, licence_url, attribution_required, attribution_text,
                     is_loaded, licence_status, caveats, evidence_location, evidence_date, is_active, created_by, created_date)
                     VALUES (%s, 'British Geological Survey (BGS, UKRI)', %s, 'Open Government Licence v3.0',
                     'https://www.nationalarchives.gov.uk/doc/open-government-licence/version/3/', true, %s, true, %s, %s, %s, '2026-12-22', true, %s, now())
                     ON CONFLICT DO NOTHING""",
                  (src, name, CREDIT, f"Cleared: {url} states 'Gridded data free for commercial, research and public use under the Open Government "
                   "Licence' - checked 2026-12-22.", cav, "D:/CriticalMineralsDB/Documents/Licence_Evidence/BGS_UK/EVIDENCE.md", TAG))
    # checks: a few known places
    for nm, lon, lat in [("Hemerdon (W-Sn)", -4.01, 50.405), ("Parys Mountain (Cu)", -4.346, 53.389), ("London (urban)", -0.12, 51.51),
                         ("Leadhills (Pb)", -3.76, 55.42), ("Wheal Jane (Sn)", -5.12, 50.24)]:
        c.execute(f"""SELECT s.cu, s.pb, s.zn, s.u, t.sn, t.w, t.cu, t.pb FROM (SELECT ST_Transform(ST_SetSRID(ST_MakePoint(%s,%s),4326),27700) p) q
                      LEFT JOIN core.gbase_stream_sediment_cells s ON s.cell_id = floor(({g1[1]} - ST_Y(q.p)) / 500)::int * {g1[2]} + floor((ST_X(q.p) - {g1[0]}) / 500)::int
                      LEFT JOIN core.gbase_topsoil_cells t ON t.cell_id = floor(({g2[1]} - ST_Y(q.p)) / 500)::int * {g2[2]} + floor((ST_X(q.p) - {g2[0]}) / 500)::int""",
                  (lon, lat))
        print(f"  {nm:22} ss Cu/Pb/Zn/U, topsoil Sn/W/Cu/Pb {c.fetchone()}")
    c.execute("SELECT product, analyte, units, percentile_breaks FROM core.gbase_layers WHERE analyte IN ('Cu','Sn','W','CaO') ORDER BY 1, 2")
    for r in c.fetchall(): print("  ", r)
    if DRY:
        g.rollback(); print("DRY RUN - rolled back"); return
    g.commit(); print("COMMITTED")


if __name__ == "__main__":
    main()
