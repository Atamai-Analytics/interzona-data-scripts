"""Ontario Mineral Inventory (OMI) assay samples -> geochem (source ONTARIO_OMI_ASSAY, own partitions; rollback = --undo).
Licence: King's Printer for Ontario licence C/N 0275/26/A to Interzona.ai LLC (countersigned 2026-12-08) covers the OMI occurrence records;
the assays belong to OMI occurrence records (ASSAY_SAMPLE.MD_ID). Same citation + legend as ONTARIO_OMI.
Input: D:/CriticalMineralsDB/Canada/Ontario_OMI_20261207/extracted/db/OMI.accdb (Dec 2, 2026 update), read via the MS Access ODBC driver.

What is loaded: ASSAY_SAMPLE (1,081) + ASSAY_RESULT (5,505), samples with at least one usable result. These are mostly grab samples taken
at known showings by OGS geologists on property visits - biased to mineralisation, NOT regional background geochemistry.
  Position: LAT_DEC/LNG_DEC (NAD83) if given, else UTM (zone + datum NAD27/NAD83 -> WGS84 with pyproj), else the OMI deposit point
            (flagged 'position = OMI deposit point' in comments, sample_context OTHER).
  Values:   qualifier 'BDL' -> '<' with LIMIT (or RESULT) as the limit; BDL with neither value nor limit is skipped (no information).
            'ADL' / 'Above DL' / 'Upper lim.' -> '>' (value = upper limit). Oxide qualifiers (CaO, Li2O, U3O8 ...) -> the oxide analyte
            (OMI's own RESULT_PPM wrongly treats them as the element). TA2O5 -> Ta, BaSO4 -> Ba (converted, noted). oz/T, oz/ton -> g/t
            (x 34.2857, short ton, as for OMI resources); g/t stored as ppm (identical). Results with no unit (except BDL), zero or negative values, and mineral
            commodities with no analyte (graphite, calcite, dolomite, sulphur/pyrite, fluorite, total REE) are skipped and counted.
  Methods:  OMI method x digestion -> packages OMI-*; 92% of results have method 'Unknown' -> basis P (partial) like other unknown-method
            compilations, so they never mix with total (fusion / XRF / fire assay) values in the wide table.
  Link:     samples.occurrence_id and results.occurrence_id = the OMI occurrence (core.external_ids ONTARIO_OMI).
Usage: python load_ontario_omi_assays.py [--check] | --undo
"""
import collections, csv, datetime, io, os, sys, time
import psycopg2, pyodbc
from pyproj import Transformer

CHECK, UNDO = "--check" in sys.argv, "--undo" in sys.argv
TAG = "ontario_omi_assay_20261208"
SRC = "ONTARIO_OMI_ASSAY"
PART = "ontario_omi_assay"
XID = "ONTARIO_OMI_ASSAY_SAMPLE"
ACCDB = r"D:/CriticalMineralsDB/Canada/Ontario_OMI_20261207/extracted/db/OMI.accdb"
HERE = os.path.dirname(os.path.abspath(__file__))
ENV = {}
for l in open(os.path.join(HERE, "..", ".env"), encoding="utf-8"):
    l = l.strip()
    if l and not l.startswith("#") and "=" in l:
        k, v = l.split("=", 1); ENV[k.strip()] = v.strip().strip('"').strip("'")
N = "\\N"
OZ_T = 34.2857


def log(*a):
    print(time.strftime("%H:%M:%S"), *a, flush=True)


g = psycopg2.connect(host=ENV["LITHODAT_DB_HOST"], port=ENV["LITHODAT_DB_PORT"], dbname="interzona_cm", user=ENV["LITHODAT_DB_USER"],
                     password=ENV["LITHODAT_DB_PASSWORD"], keepalives=1, keepalives_idle=60, keepalives_interval=15, keepalives_count=4)
c = g.cursor()
c.execute("SET statement_timeout = 0")

if UNDO:
    c.execute(f"DELETE FROM geochem.sample_occurrence_links WHERE sample_id IN (SELECT sample_id FROM geochem.samples WHERE created_by = '{TAG}')"); log("links", c.rowcount)
    c.execute(f"DELETE FROM geochem.sample_chemistry_wide WHERE source_system = '{SRC}'"); log("wide", c.rowcount)
    c.execute(f"DELETE FROM geochem.result_classifications WHERE source_system = '{SRC}'"); log("classifications", c.rowcount)
    c.execute(f"DELETE FROM geochem.analytical_results WHERE source_system = '{SRC}'"); log("results", c.rowcount)
    c.execute(f"DELETE FROM core.external_ids WHERE source_system = '{XID}' AND created_by = '{TAG}'"); log("external ids", c.rowcount)
    c.execute(f"DELETE FROM geochem.samples WHERE created_by = '{TAG}'"); log("samples", c.rowcount)
    c.execute(f"DELETE FROM geochem.classification_batches WHERE source_system = '{SRC}'")
    c.execute(f"DELETE FROM geochem.source_package_rules WHERE source_system = '{SRC}'")
    c.execute(f"UPDATE core.data_sources SET is_loaded = false WHERE source_system = '{SRC}'")
    g.commit(); log("UNDONE", TAG); sys.exit(0)

# OMI method x digestion -> (package code, gold method code, basis, priority, description)
PKG = {
    ("Unknown", None): ("OMI-UNKNOWN", "UNKNOWN-UNKNOWN", "P", 9, "method not recorded in OMI"),
    ("Unknown", "Lead Fire Assay"): ("OMI-FA", "FA-AAS", "T", 2, "lead fire assay, finish not recorded"),
    ("ICP-MS", None): ("OMI-ICPMS", "UNK-ICPMS", "P", 3, "ICP-MS, digestion not recorded"),
    ("ICP-MS", "Peroxide fusion"): ("OMI-NAPEROX-ICPMS", "NAPEROX-ICPMS", "T", 1, "sodium peroxide fusion / ICP-MS"),
    ("ICP-MS", "Aqua regia"): ("OMI-AR-ICPMS", "AR-ICPMS", "P", 1, "aqua regia / ICP-MS"),
    ("ICP-MS", "Multi Acid"): ("OMI-4A-ICPMS", "4A-ICPMS", "T", 2, "multi-acid / ICP-MS"),
    ("ICP-AES", None): ("OMI-ICPAES", "ACIDP-ICPOES", "P", 4, "ICP-AES, digestion not recorded"),
    ("ICP-AES", "Lead Fire Assay"): ("OMI-FA-ICPAES", "FA-ICPOES", "T", 1, "lead fire assay / ICP-AES"),
    ("Atomic Absorption AA", None): ("OMI-AAS", "ACIDP-AAS", "P", 4, "AAS, digestion not recorded"),
    ("Atomic Absorption AA", "Multi Acid"): ("OMI-4A-AAS", "4A-AAS", "T", 3, "multi-acid / AAS"),
    ("Atomic Absorption AA", "Lead Fire Assay"): ("OMI-FA-AAS", "FA-AAS", "T", 1, "lead fire assay / AAS"),
    ("Atomic Absorption AA", "Ni Sulphide Fire Assay"): ("OMI-NISFA-AAS", "FA-AAS", "T", 1, "nickel sulphide fire assay / AAS"),
    ("XRF", None): ("OMI-XRF", "NONE-XRF", "T", 3, "XRF"),
    ("XRF", "Multi Acid"): ("OMI-XRF", "NONE-XRF", "T", 3, "XRF"),
    ("Gravimetric", None): ("OMI-GRAV", "NONE-GRAV", "T", 4, "gravimetric"),
    ("Gravimetric", "Multi Acid"): ("OMI-GRAV", "NONE-GRAV", "T", 4, "gravimetric"),
    ("Gravimetric", "Lead Fire Assay"): ("OMI-FA-GRAV", "FA-GRAV", "T", 1, "lead fire assay / gravimetric"),
    ("Tot Carbon & Sulphur", None): ("OMI-LECO", "NONE-LECO", "T", 1, "total carbon and sulphur (combustion)"),
}
SPECIAL = {"BARM": "Ba", "MGNS": "Mg", "BARI": "Ba", "SILI": "SiO2", "PHOS": None}
SKIP_COM = {"GRAP", "CALC", "DL", "SULP", "FLUO", "TREM"}
OXIDE = {"Al2O3": "Al2O3", "CaO": "CaO", "Fe2O3": "Fe2O3", "K2O": "K2O", "MgO": "MgO", "MnO": "MnO", "Na2O": "Na2O", "P2O5": "P2O5",
         "SiO2": "SiO2", "TiO2": "TiO2", "Li2O": "Li2O", "wt% Li2O": "Li2O", "U3O8": "U3O8", "ThO2": "ThO2"}
CONVERT = {"TA2O5": ("Ta", 0.81897), "BaSO4": ("Ba", 0.58840)}
OXIDE_L = {k.lower(): v for k, v in OXIDE.items()}
CONVERT_L = {k.lower(): v for k, v in CONVERT.items()}
STYPE = {"Grab": ("ROCK_GRAB", "SURFACE"), "Chip": ("ROCK_CHIP", "SURFACE"), "Channel": ("CHANNEL_SAMPLE", "SURFACE"), "Float": ("ROCK_FLOAT", "SURFACE"),
         "Muck": ("ROCK_SAMPLE", "OTHER"), "Bulk": ("ROCK_SAMPLE", "OTHER"), "Composite": ("ROCK_COMPOSITE", "SURFACE"),
         "Core": ("CORE_SAMPLE", "OTHER"), "Sludge": ("DRILL_SAMPLE", "OTHER"), "Unknown": ("SAMPLE_UNKNOWN", "OTHER"), None: ("SAMPLE_UNKNOWN", "OTHER")}

a = pyodbc.connect(r"DRIVER={Microsoft Access Driver (*.mdb, *.accdb)};DBQ=" + ACCDB, readonly=True).cursor()
md = {r.ID: (r.MDI_IDENT, float(r.LAT_DEC) if r.LAT_DEC is not None else None, float(r.LNG_DEC) if r.LNG_DEC is not None else None)
      for r in a.execute("SELECT ID, MDI_IDENT, LAT_DEC, LNG_DEC FROM MINERAL_DEPOSIT").fetchall()}
mdname = {}
for r in a.execute("SELECT MD_ID, MD_NAME, RANKING FROM DEPOSIT_NAME ORDER BY MD_ID, RANKING").fetchall():
    mdname.setdefault(r.MD_ID, r.MD_NAME)
c.execute("SELECT source_id, entity_id FROM core.external_ids WHERE source_system = 'ONTARIO_OMI' AND entity_type = 'OCCURRENCE'")
occ = dict(c.fetchall())
tf = {}
def utm(zone, datum, e, n):
    epsg = (26700 if str(datum or "").startswith("NAD27") else 26900) + int(zone)
    if epsg not in tf: tf[epsg] = Transformer.from_crs(f"EPSG:{epsg}", "EPSG:4326", always_xy=True)
    lon, lat = tf[epsg].transform(float(e), float(n))
    return lat, lon

stats = collections.Counter()
samples, results = {}, []
srows = a.execute("""SELECT s.ID, s.MD_ID, s.SAMPLE_NUMBER, s.SAMPLE_DESCR, s.SAMPLE_ROCK_DESCR, s.TEST_SOURCE, s.TEST_YEAR, s.LABORATORY_NAME, s.FIELD_IDENT,
    s.UTM_DATUM, s.UTM_ZONE, s.UTM_EASTING, s.UTM_NORTHING, s.LAT_DEC, s.LNG_DEC, t.SAMPLE_TYPE
    FROM ASSAY_SAMPLE s LEFT JOIN SAMPLE_TYPE_LOV t ON t.ID = s.SAMPLE_TYPE_ID""").fetchall()
for s in srows:
    mdi, dlat, dlon = md[s.MD_ID]
    stype, ctx = STYPE.get(s.SAMPLE_TYPE, STYPE[None])
    pos = "sample"
    if s.LAT_DEC is not None and s.LNG_DEC is not None:
        lat, lon = float(s.LAT_DEC), float(s.LNG_DEC)
    elif s.UTM_EASTING and s.UTM_NORTHING and s.UTM_ZONE:
        lat, lon = utm(s.UTM_ZONE, s.UTM_DATUM, s.UTM_EASTING, s.UTM_NORTHING); pos = "utm"
    elif dlat is not None:
        lat, lon = dlat, dlon; pos = "deposit"; ctx = "OTHER"
    else:
        stats["no position"] += 1; continue
    if not (41.5 < lat < 57.0 and -95.5 < lon < -74.0):
        stats["position outside Ontario - skipped"] += 1; continue
    stats["position " + pos] += 1
    yr = s.TEST_YEAR if s.TEST_YEAR and s.TEST_YEAR > 1800 else None
    note = "; ".join(x for x in [
        f"OMI assay {mdi} {mdname.get(s.MD_ID, '')}".strip(),
        f"sample {s.SAMPLE_NUMBER}" if s.SAMPLE_NUMBER else "",
        f"{s.SAMPLE_TYPE or 'type not recorded'} sample" + (" (drill core; hole and depth not recorded in OMI)" if s.SAMPLE_TYPE == "Core" else ""),
        str(s.SAMPLE_DESCR or "").strip()[:200], str(s.SAMPLE_ROCK_DESCR or "").strip()[:120],
        f"source {s.TEST_SOURCE}" if s.TEST_SOURCE else "", f"year {yr}" if yr else "",
        "position = OMI deposit point (sample position not recorded)" if pos == "deposit" else ("position from UTM " + str(s.UTM_DATUM or "datum not stated") if pos == "utm" else ""),
        "Ontario Mineral Inventory (King's Printer licence C/N 0275/26/A)"] if x)
    samples[s.ID] = [s.ID, stype, f"OMI: {s.SAMPLE_TYPE or 'unknown'}"[:100], lat, lon, s.FIELD_IDENT or s.SAMPLE_NUMBER, s.SAMPLE_NUMBER or str(s.ID),
                     note, ctx, None, occ.get(mdi), s.LABORATORY_NAME or "Not recorded"]

rrows = a.execute("""SELECT r.ASSAY_SAMPLE_ID, r.COMMODITY_ID, m.NAME AS METH, d.NAME AS DIG, r.RESULT, r.LIMIT, r.UNIT, r.QUALIFIER, r.NOTES, r.COMMENTS
    FROM (ASSAY_RESULT r LEFT JOIN ANALYTICAL_METHOD_LOV m ON m.ID = r.ANALYTICAL_METHOD_ID) LEFT JOIN DIGESTION_METHOD_LOV d ON d.ID = r.DIGESTION_METHOD_ID""").fetchall()
for r in rrows:
    if r.ASSAY_SAMPLE_ID not in samples: stats["result of skipped sample"] += 1; continue
    com, qual = r.COMMODITY_ID, (r.QUALIFIER or "").strip() or None
    if com in SKIP_COM: stats["skipped mineral commodity " + com] += 1; continue
    meth = r.METH or "Unknown"
    pk = PKG.get((meth, r.DIG)) or PKG.get((meth, None))
    assert pk, (meth, r.DIG)
    ul = str(r.UNIT or "").strip().lower()
    unit = "oz" if ul in ("oz/t", "oz/ton") else {"%": "%", "ppm": "ppm", "ppb": "ppb", "g/t": "g/t", "": None}.get(ul, r.UNIT)
    q, factor, an, extra = None, 1.0, None, []
    ql = (qual or "").lower()
    if ql in OXIDE_L: an = OXIDE_L[ql]
    elif ql in CONVERT_L: an, factor = CONVERT_L[ql]; extra.append(f"reported as {qual}, converted to {an}")
    elif ql == "w": an = "W"
    elif ql == "bdl": q = "<"
    elif ql in ("adl", "above dl", "upper lim."): q = ">"
    elif qual: raise SystemExit(f"unhandled qualifier {qual}")
    if an is None:
        an = SPECIAL[com] if com in SPECIAL else com[:1] + com[1:].lower()
        if an is None: stats["skipped PHOS without oxide"] += 1; continue
    val = r.RESULT if r.RESULT is not None else (r.LIMIT if q == "<" else None)
    if q == "<" and r.LIMIT is not None: val = r.LIMIT
    if val is None: stats["no value" + (" (BDL without limit)" if q == "<" else "")] += 1; continue
    val = float(val)
    if val <= 0: stats["zero or negative"] += 1; continue
    if unit is None: stats["no unit"] += 1; continue
    if unit == "oz": val, unit = val * OZ_T, "ppm"; extra.append(f"converted from {r.UNIT} to g/t (x {OZ_T}), stored as ppm")
    elif unit == "g/t": unit = "ppm"; extra.append("reported in g/t (= ppm)")
    if factor != 1.0: val *= factor
    if unit not in ("%", "ppm", "ppb", "g/t"): raise SystemExit(f"unit {unit}")
    note = "; ".join(x for x in [f"OMI {meth}" + (f" / {r.DIG}" if r.DIG else ""), *extra, str(r.NOTES or "").strip()[:150], str(r.COMMENTS or "").strip()[:150]] if x)
    results.append([r.ASSAY_SAMPLE_ID, pk[0], an, unit, q, round(val, 6), val if q == "<" else None, val if q == ">" else None, note])
    stats["below detection" if q == "<" else "above range" if q == ">" else "detected"] += 1
log("staged samples", len(samples), "results", len(results)); [print("   ", k, v) for k, v in sorted(stats.items())]

if not CHECK:
    g.commit()
    g.autocommit = True
    for t in ("analytical_results", "result_classifications"):
        g.cursor().execute(f"CREATE TABLE IF NOT EXISTS geochem.{t}_{PART} PARTITION OF geochem.{t} FOR VALUES IN ('{SRC}')")
    g.autocommit = False
    c = g.cursor(); c.execute("SET statement_timeout = 0")
c.execute("SELECT count(*) FROM geochem.samples WHERE source_system = %s", (SRC,))
assert c.fetchone()[0] == 0, "source already has samples: --undo first"
for (meth, dig), (pk, mcode, basis, prio, desc) in PKG.items():
    c.execute("""INSERT INTO geochem.analytical_packages (package_code, package_name, lab_id, method_id, description, is_active, created_by, created_date)
                 VALUES (%s,%s,(SELECT lab_id FROM geochem.laboratories WHERE lab_code = 'UNK'),(SELECT method_id FROM geochem.analytical_methods WHERE method_code = %s),
                 %s,true,%s,now()) ON CONFLICT (package_code) DO NOTHING""", (pk, f"Ontario Mineral Inventory assays: {desc}", mcode,
                 f"Ontario Mineral Inventory assay results ({desc}); laboratory per sample", TAG))
    c.execute("""INSERT INTO geochem.package_wide_rules (package_id, basis, priority, note)
                 SELECT package_id, %s, %s, 'Ontario OMI assays' FROM geochem.analytical_packages WHERE package_code = %s ON CONFLICT DO NOTHING""", (basis, prio, pk))
    c.execute("""INSERT INTO geochem.source_package_rules (source_system, package_id, basis, priority, note)
                 SELECT %s, package_id, %s, %s, %s FROM geochem.analytical_packages WHERE package_code = %s
                 ON CONFLICT (source_system, package_id) DO UPDATE SET basis = excluded.basis, priority = excluded.priority, note = excluded.note""",
              (SRC, basis, prio, "Ontario OMI assays " + TAG, pk))


def copy(table, cols_sql, data):
    c.execute(f"CREATE TEMP TABLE {table} ({cols_sql}) ON COMMIT DROP")
    buf = io.StringIO(); wr = csv.writer(buf)
    for r in data:
        wr.writerow([N if x is None or x == "" else x for x in r])
    buf.seek(0)
    c.copy_expert(f"COPY {table} FROM STDIN WITH (FORMAT csv, NULL '\\N')", buf)


copy("st_sample", "k bigint, stype text, stype_local text, lat float8, lon float8, field_no text, sample_no text, comments text, ctx text, sdate date, occ bigint, lab text", samples.values())
copy("st_result", "k bigint, pkg text, analyte text, unit text, qual text, val numeric, ldl numeric, udl numeric, comment text", results)
for label, sql in [("analyte", "SELECT DISTINCT r.analyte FROM st_result r LEFT JOIN geochem.analytes a ON a.analyte_code = r.analyte WHERE a.analyte_id IS NULL"),
                   ("unit", "SELECT DISTINCT r.unit FROM st_result r LEFT JOIN geochem.units u ON u.unit_code = r.unit WHERE u.unit_id IS NULL"),
                   ("package", "SELECT DISTINCT r.pkg FROM st_result r LEFT JOIN geochem.analytical_packages p ON p.package_code = r.pkg WHERE p.package_id IS NULL"),
                   ("sample type", "SELECT DISTINCT s.stype FROM st_sample s LEFT JOIN geochem.sample_types t ON t.sample_type_code = s.stype WHERE t.sample_type_id IS NULL")]:
    c.execute(sql); miss = [r[0] for r in c.fetchall()]
    assert not miss, (label, miss)
c.execute("""CREATE TEMP TABLE st_map ON COMMIT DROP AS SELECT s.k, nextval('geochem.samples_sample_id_seq') AS sample_id FROM st_sample s
             WHERE EXISTS (SELECT 1 FROM st_result r WHERE r.k = s.k)""")
c.execute(f"""
INSERT INTO geochem.samples (sample_id, occurrence_id, geom, field_id, sample_number, sample_type_id, sample_type_local, sample_context, comments, sample_date, is_active,
  created_by, created_date, source_system)
OVERRIDING SYSTEM VALUE
SELECT m.sample_id, s.occ, ST_SetSRID(ST_MakePoint(s.lon, s.lat), 4326), s.field_no, s.sample_no, t.sample_type_id, s.stype_local, s.ctx, s.comments, s.sdate, true,
  '{TAG}', now(), '{SRC}'
FROM st_sample s JOIN st_map m USING (k) JOIN geochem.sample_types t ON t.sample_type_code = s.stype""")
nsamp = c.rowcount
log("samples inserted", nsamp, "| staged without usable results", len(samples) - nsamp)
c.execute(f"""INSERT INTO core.external_ids (entity_type, entity_id, source_system, source_id, created_by, created_date)
              SELECT 'SAMPLE', sample_id, '{XID}', k::text, '{TAG}', now() FROM st_map""")
if CHECK:
    c.execute("SELECT pkg, count(*), count(*) FILTER (WHERE qual = '<'), count(*) FILTER (WHERE qual = '>') FROM st_result GROUP BY 1 ORDER BY 2 DESC"); log("per package", c.fetchall())
    c.execute("SELECT analyte, unit, count(*) FROM st_result GROUP BY 1, 2 ORDER BY 3 DESC LIMIT 25"); log("top analytes", c.fetchall())
    c.execute("SELECT count(*), count(occ) FROM st_sample s JOIN st_map USING (k)"); log("samples / linked to OMI occurrence", c.fetchone())
    g.rollback(); g.close(); log("CHECK RUN - rolled back"); sys.exit(0)
c.execute(f"""
INSERT INTO geochem.analytical_results (sample_id, occurrence_id, source_system, package_id, analyte_id, analyte_name, analyte_symbol,
  unit_id, unit_code, qualifier_id, qualifier_code, laboratory, method_code, method_name, digest_name,
  value, lower_detection_limit, upper_detection_limit, report_number, date_analysed, reviewed, is_active, created_by, created_date,
  source_result_id, fraction, result_comment)
SELECT m.sample_id, s.occ, '{SRC}', p.package_id, a.analyte_id, a.analyte_name, a.element_symbol, u.unit_id, u.unit_code, q.qualifier_id, q.qualifier_code,
  s.lab, meth.method_code, p.package_name, meth.digest_name, r.val, r.ldl, r.udl, NULL, NULL, false, true, '{TAG}', now(),
  NULL, NULL, r.comment
FROM st_result r
JOIN st_map m ON m.k = r.k
JOIN st_sample s ON s.k = r.k
JOIN geochem.analytes a ON a.analyte_code = r.analyte
JOIN geochem.units u ON u.unit_code = r.unit
JOIN geochem.analytical_packages p ON p.package_code = r.pkg
LEFT JOIN geochem.analytical_methods meth ON meth.method_id = p.method_id
LEFT JOIN geochem.qualifiers q ON q.qualifier_code = r.qual""")
nins = c.rowcount
log("results inserted", nins, "of", len(results))
assert nins == len(results)
c.execute(f"""
INSERT INTO geochem.result_classifications (result_id, source_system, result_status, dl_value, dl_source, use_in_statistics)
SELECT r.result_id, r.source_system,
  CASE WHEN r.qualifier_code = '<' THEN 'BELOW_DL_QUALIFIED' WHEN r.qualifier_code = '>' THEN 'ABOVE_UDL' ELSE 'DETECTED' END,
  CASE WHEN r.qualifier_code = '<' THEN r.lower_detection_limit END, CASE WHEN r.qualifier_code = '<' THEN 'QUALIFIER_LDL' END,
  r.qualifier_code IS NULL
FROM geochem.analytical_results_{PART} r""")
log("classified", c.rowcount)
c.execute("""INSERT INTO geochem.classification_batches (source_system, classified_by, first_classified_at, last_classified_at, n_rows, note)
 VALUES (%s, %s, now(), now(), %s, 'rule-based classification at load (BDL -> <, ADL -> >)')
 ON CONFLICT (source_system, classified_by) DO UPDATE SET last_classified_at = now(), n_rows = excluded.n_rows""", (SRC, "rule_" + TAG, nins))
c.execute("SELECT licence, licence_url, attribution_text, evidence_location FROM core.data_sources WHERE source_system = 'ONTARIO_OMI'")
lic, lurl, attr, ev = c.fetchone()
c.execute("""INSERT INTO core.data_sources (source_system, publisher, dataset_name, licence, licence_url, attribution_required, attribution_text, is_loaded,
  licence_status, caveats, evidence_location, evidence_date, is_active, created_by, created_date)
 VALUES (%s, %s, %s, %s, %s, true, %s, true, %s, %s, %s, now(), true, %s, now())
 ON CONFLICT (source_system) DO UPDATE SET is_loaded = true, licence = excluded.licence, attribution_text = excluded.attribution_text, caveats = excluded.caveats""",
          (SRC, "Ontario Geological Survey (King's Printer for Ontario)", "Ontario Mineral Inventory - assay samples attached to OMI occurrence records (December 2026 update)",
           lic, lurl, attr, "Licensed under C/N 0275/26/A (OMI occurrence records, countersigned 2026-12-08); same citation and copyright legend as the OMI occurrences.",
           "Mostly grab samples from property visits at known showings (biased to mineralisation; not regional background). 92% of results have no method recorded "
           "(treated as partial basis). Some positions are the OMI deposit point. oz/ton converted to g/t (x 34.2857).", ev, TAG))
c.execute(f"""SELECT count(*) FROM geochem.samples s WHERE s.created_by = '{TAG}'
              AND NOT EXISTS (SELECT 1 FROM geochem.analytical_results r WHERE r.sample_id = s.sample_id AND r.source_system = '{SRC}')""")
assert c.fetchone()[0] == 0
g.commit(); log("COMMITTED", TAG)
c.execute(f"ANALYZE geochem.analytical_results_{PART}"); c.execute(f"ANALYZE geochem.result_classifications_{PART}"); g.commit()
g.close()
