"""Load the USGS northern Rocky Mountains intrusive geochronology compilation (Gaynor, Schwartz, Lund, San Juan, Rosera and Anderson,
2026, 'Compilation and recalculation of Cretaceous-Miocene intrusive igneous crystallization geochronology from the northern Rocky
Mountains, Montana and Idaho, USA', USGS data release doi:10.5066/P14R7XK3, CC0) into interzona_cm (2026-12-08).

Source files: D:/CriticalMineralsDB/USA/Exports December 2026/NRMChronComp.csv (1,042 dated samples, all with coordinates and a
recalculated age) + NRMChronRefs.csv (104 long references). Licence evidence D:/CriticalMineralsDB/Documents/Licence_Evidence/USGS_NRM_GEOCHRON.

Per row: geochem.samples (source_system USA_USGS_NRM_GEOCHRON, ROCK_SAMPLE point, no chemistry), geochem.age_measured with the USGS
RECALCULATED age and 2-sigma uncertainty (common decay constants and monitor ages; original published age kept in comments),
geochem.age_reference (one per short reference, with the long citation where it can be matched), geochem.lithology_observations
(unit name as local lithology text), core.external_ids (USGS_NRM_GEOCHRON -> 'row <n> <sample id>').
Usage: python load_usgs_nrm_ages_20261208.py [--dry | --undo]
"""
import csv, os, re, sys, time
import psycopg2
from psycopg2.extras import execute_values

sys.stdout.reconfigure(encoding="utf-8")
DRY, UNDO = "--dry" in sys.argv, "--undo" in sys.argv
CB = "usgs_nrm_ages_20261208"
SRC = "USA_USGS_NRM_GEOCHRON"
DIR = "D:/CriticalMineralsDB/USA/Exports December 2026/"
URL = "https://doi.org/10.5066/P14R7XK3"
CREDIT = ("Gaynor, S.P., Schwartz, T.M., Lund, K., San Juan, C.A., Rosera, J.M., and Anderson, E.D., 2026, Compilation and recalculation of "
          "Cretaceous-Miocene intrusive igneous crystallization geochronology from the northern Rocky Mountains, Montana and Idaho, USA: "
          "U.S. Geological Survey data release, https://doi.org/10.5066/P14R7XK3")
METHOD = {"K/Ar": "K-Ar", "Ar-Ar": "Ar-Ar", "U-Pb LA-ICPMS": "U-Pb LA-ICP-MS", "U-Pb SHRIMP": "U-Pb SHRIMP", "U-Pb ID-TIMS": "U-Pb", "U-Pb CA-ID-TIMS": "U-Pb"}

ENV = {}
for l in open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".env"), encoding="utf-8"):
    l = l.strip()
    if l and not l.startswith("#") and "=" in l:
        k, v = l.split("=", 1); ENV[k.strip()] = v.strip().strip('"').strip("'")


def log(*a):
    print(time.strftime("%H:%M:%S"), *a, flush=True)


g = psycopg2.connect(host=ENV["LITHODAT_DB_HOST"], port=ENV["LITHODAT_DB_PORT"], dbname="interzona_cm",
                     user=ENV["LITHODAT_DB_USER"], password=ENV["LITHODAT_DB_PASSWORD"])
c = g.cursor()
c.execute("SET statement_timeout = 0")

if UNDO:
    c.execute("DELETE FROM geochem.lithology_observations WHERE created_by = %s", (CB,)); log("lithology obs", c.rowcount)
    c.execute("DELETE FROM geochem.age_measured WHERE created_by = %s", (CB,)); log("ages", c.rowcount)
    c.execute("DELETE FROM geochem.age_reference WHERE created_by = %s", (CB,)); log("references", c.rowcount)
    c.execute("DELETE FROM core.external_ids WHERE created_by = %s", (CB,)); log("external ids", c.rowcount)
    c.execute("DELETE FROM geochem.sample_occurrence_links l USING geochem.samples s WHERE s.sample_id = l.sample_id AND s.source_system = %s", (SRC,))
    c.execute("DELETE FROM geochem.samples WHERE source_system = %s", (SRC,)); log("samples", c.rowcount)
    c.execute("DELETE FROM core.data_sources WHERE source_system = %s", (SRC,))
    g.commit(); log("UNDONE"); sys.exit()

c.execute("SELECT count(*) FROM geochem.samples WHERE source_system = %s", (SRC,))
assert c.fetchone()[0] == 0, "already loaded - run --undo first"

rows = [{k.strip(): (v or "").strip() for k, v in x.items()} for x in csv.DictReader(open(DIR + "NRMChronComp.csv", encoding="cp1252"))]
assert len(rows) == 1042, len(rows)
longrefs = [l.strip().strip('"').strip() for l in open(DIR + "NRMChronRefs.csv", encoding="cp1252").read().splitlines()[1:] if l.strip()]
log("rows", len(rows), "long references", len(longrefs))


def fnum(v):
    return None if v.lower() in ("", "null", "na") else float(v)


def match_long(short):
    m = re.match(r"(.+?)\s*\((\d{4}[a-z]?)\)", short)
    if not m: return None
    first = re.split(r"\s+and\s+|,", m.group(1))[0].strip()
    yr = m.group(2)
    hits = [l for l in longrefs if l.startswith(first) and re.search(r"\b" + re.escape(yr) + r"\b", l)]
    return hits[0] if len(hits) == 1 else None


c.execute("SELECT method_name, dating_method_id FROM geochem.dating_method_reference"); DM = dict(c.fetchall())
for m in METHOD.values(): assert m in DM, m
c.execute("SELECT sample_type_id FROM geochem.sample_types WHERE sample_type_code = 'ROCK_SAMPLE'"); ST = c.fetchone()[0]

rid, matched = {}, 0
for short in sorted({x["Reference"] for x in rows}):
    lng = match_long(short); matched += lng is not None
    yr = re.search(r"\((\d{4})", short)
    c.execute("""INSERT INTO geochem.age_reference (source_name, source_record_id, citation, authors, publication_year, doi, url, comments, is_active, created_by)
                 VALUES ('USGS northern Rocky Mountains geochronology compilation (2026)', %s, %s, NULL, %s, NULL, %s, %s, true, %s) RETURNING age_reference_id""",
              (short[:100], lng or short, int(yr.group(1)) if yr else None, URL,
               "Short reference: " + short + ". Compiled and recalculated in " + CREDIT, CB))
    rid[short] = c.fetchone()[0]
log("age_reference rows", len(rid), "with long citation", matched)

srows = []
for i, x in enumerate(rows, 1):
    com = "; ".join(p for p in (x["Unit_Name"], x["Rock_Unit"], "USGS northern Rocky Mountains geochronology compilation 2026") if p)
    srows.append((float(x["Longitude_WGS84"]), float(x["Latitude_WGS84"]), x["Sample_ID"] or None, f"NRMGEOCHRON-{i}", ST, com[:1000], True, CB, SRC))
execute_values(c, """INSERT INTO geochem.samples (geom, field_id, sample_number, sample_type_id, comments, is_active, created_by, source_system) VALUES %s""",
               srows, template="(ST_SetSRID(ST_MakePoint(%s,%s),4326),%s,%s,%s,%s,%s,%s,%s)", page_size=1000)
c.execute("SELECT sample_number, sample_id FROM geochem.samples WHERE source_system = %s", (SRC,)); SID = dict(c.fetchall())
assert len(SID) == len(rows), len(SID)
execute_values(c, "INSERT INTO core.external_ids (entity_type, entity_id, source_system, source_id, created_by) VALUES %s",
               [("SAMPLE", SID[f"NRMGEOCHRON-{i}"], "USGS_NRM_GEOCHRON", f"row {i} {x['Sample_ID']}"[:250], CB) for i, x in enumerate(rows, 1)], page_size=1000)

arows = []
for i, x in enumerate(rows, 1):
    meth = x["Method"]
    notes = [f"USGS recalculated age (common decay constants and monitor ages); uncertainty 2 sigma incl. decay-constant uncertainty",
             f"original published age {x['Original_age']} +/- {x['Original_uncertainty']} Ma", f"method: {meth}"]
    age, err = fnum(x["Recalculated_age"]), fnum(x["Recalculated_uncertainty"])
    if age is None:
        age, err = fnum(x["Original_age"]), fnum(x["Original_uncertainty"])
        notes[0] = "NOT recalculated by the USGS (no recalculated age given) - original published age used"
        assert age is not None, ("no age at all", i)
    if meth in ("K/Ar", "Ar-Ar"): notes.append("K-Ar/Ar-Ar mineral date - a cooling age taken by the USGS as crystallization for these shallow intrusions")
    if x["Notes"]: notes.append("USGS note: " + x["Notes"])
    arows.append((DM[METHOD[meth]], "SAMPLE", SID[f"NRMGEOCHRON-{i}"], age, err, "Ma",
                  x["Sample_ID"] or None, x["Material"] or None, 1, "Igneous crystallization age (USGS recalculated)", rid[x["Reference"]],
                  " | ".join(notes)[:2000], True, CB))
execute_values(c, """INSERT INTO geochem.age_measured (dating_method_id, observation_context, sample_id, age_ma, age_error_ma, age_unit, lab_sample_id,
 material_dated, age_type_id, age_interpretation, age_reference_id, comments, is_active, created_by) VALUES %s""", arows, page_size=1000)

c.execute("SELECT lithology_id FROM geochem.lithology WHERE lithology_code = 'UNKNOWN'"); UNK = c.fetchone()[0]
c.execute("SELECT lower(lithology_name), lithology_id FROM geochem.lithology"); LN = dict(c.fetchall())
execute_values(c, """INSERT INTO geochem.lithology_observations (lithology_id, lithology_local, observation_context, sample_id, strat_formation, is_active, created_by) VALUES %s""",
               [(LN.get(x["Unit_Name"].lower(), UNK), x["Unit_Name"][:200], "SAMPLE", SID[f"NRMGEOCHRON-{i}"], x["Rock_Unit"][:200] or None, True, CB)
                for i, x in enumerate(rows, 1) if x["Unit_Name"]], page_size=1000)

c.execute("SELECT count(*), min(age_ma), max(age_ma), count(age_reference_id) FROM geochem.age_measured WHERE created_by = %s", (CB,)); log("ages (n, min, max, with ref)", c.fetchone())
c.execute("SELECT dm.method_name, count(*) FROM geochem.age_measured a JOIN geochem.dating_method_reference dm USING (dating_method_id) WHERE a.created_by = %s GROUP BY 1 ORDER BY 2 DESC", (CB,)); log("by method", c.fetchall())
c.execute("SELECT min(lat), max(lat), min(lon), max(lon) FROM geochem.samples WHERE source_system = %s", (SRC,)); log("bbox", c.fetchone())
c.execute("SELECT count(*), count(*) FILTER (WHERE lithology_id <> %s) FROM geochem.lithology_observations WHERE created_by = %s", (UNK, CB)); log("lithology obs (all, matched)", c.fetchone())
c.execute("""INSERT INTO core.data_sources (source_system, publisher, dataset_name, licence, licence_url, attribution_required, attribution_text, is_loaded,
             licence_status, caveats, evidence_location, evidence_date)
             VALUES (%s, 'U.S. Geological Survey', 'Northern Rocky Mountains Cretaceous-Miocene intrusive geochronology compilation (1,042 recalculated ages, Montana/Idaho)', 'CC0 1.0',
                     'https://creativecommons.org/publicdomain/zero/1.0/', false, %s, true, 'OK', %s,
                     'D:/CriticalMineralsDB/Documents/Licence_Evidence/USGS_NRM_GEOCHRON', '2026-12-08')""",
          (SRC, CREDIT, "Ages are USGS recalculations of published dates (original in comments); K-Ar/Ar-Ar are mineral cooling ages."))
if DRY:
    g.rollback(); log("DRY RUN - rolled back")
else:
    g.commit(); log("COMMITTED")
