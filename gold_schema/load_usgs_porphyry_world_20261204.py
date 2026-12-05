"""Load the REST OF THE WORLD (all rows not loaded by load_usgs_porphyry_europe_20261204.py) of the USGS global porphyry copper database (Magnin, Graham, Huston, Eglington and others, 2025,
"A global database of porphyry copper deposits and prospects", USGS data release doi:10.5066/P14CCESQ) into interzona_cm (2026-12-04).

Licence: USGS data release, US public domain; metadata useconst "None" (credit the USGS release). Downloaded 4 Dec 2026 (user chose
"USGS Europe porphyry") from ScienceBase item 67210ae5d34ed0f827eaa791 to D:/CriticalMineralsDB/Europe/USGS_porphyry_20261204/.

Scope: every row of the release whose row_no is not yet in core.usgs_porphyry_deposits (the Europe load came first, user asked 4 Dec 2026
"load the rest of the world porphyries"). Rows go into the same table; rollback deletes only rows / occurrences with this TAG.

Tables
- core.usgs_porphyry_deposits (new): one row per deposit with the USGS attributes (CMMI type, subtype, age, tectonic setting, ore Mt and
  Cu/Mo/Au/Ag grades with their references) and occurrence_id = the core.occurrences record it is shown as. link_method: same_name =
  same name within 25 km of an existing Cu/Mo/Au record; similar_name_nearby = similar name within 5 km; same_name_other_commodity = same name within 2 km
  filed under another commodity (Cu added as secondary); new_occurrence = created here.
  Grade-tonnage figures are USGS grade-tonnage-model values (usually pre-mining totals of production + reserves + resources; some
  flagged by USGS as "code noncompliant resources") - they are NOT written to core.resource_estimates.
- core.occurrences: new record (Cu primary; Mo/Au/Ag secondary where the USGS gives a grade or the type names them) for each deposit
  not linked; is_deposit = true when the USGS gives a tonnage.
- core.external_ids: USGS_PORPHYRY_2025 -> 'row <n> <deposit>' for every linked or created occurrence.
- core.data_sources: USGS_PORPHYRY_2025.

Usage: python load_usgs_porphyry_europe_20261204.py [--dry | --undo]
"""
import csv, difflib, io, os, re, sys, unicodedata
import psycopg2

DRY = "--dry" in sys.argv
UNDO = "--undo" in sys.argv
HERE = os.path.dirname(os.path.abspath(__file__))
TAG = "usgs_porphyry_world_20261204"
SRC = "USGS_PORPHYRY_2025"
CSV = "D:/CriticalMineralsDB/Europe/USGS_porphyry_20261204/Porphyry_datasheet.csv"
URL = "https://doi.org/10.5066/P14CCESQ"
CREDIT = ("Magnin, B.P., Graham, G.E., Huston, D.L., Eglington, B.M., and others, 2025, A global database of porphyry copper deposits "
          "and prospects: U.S. Geological Survey data release")
EUROPE = {"Turkey", "Romania", "Greece", "Bulgaria", "Finland", "Serbia", "North Macedonia", "United Kingdom", "Slovakia", "Sweden", "Italy",
          "Hungary", "Poland", "Georgia", "Armenia", "Russia", "Belgium", "Bosnia and Herzegovina", "France", "Norway", "Spain", "Portugal",
          "Austria", "Germany", "Czech Republic", "Czechia", "Slovenia", "Croatia", "Albania", "Montenegro", "Kosovo", "Ukraine", "Ireland",
          "Azerbaijan", "Cyprus"}
CU, MO, AU, AG = 1106, 1091, 1116, 1115

DDL = """
CREATE TABLE core.usgs_porphyry_deposits (
  row_no               integer PRIMARY KEY,      -- row number in Porphyry_datasheet.csv (header = 0)
  deposit              text NOT NULL,
  country              text,
  lat                  double precision,
  lon                  double precision,
  geom                 geometry(Point, 4326),
  original_source      text,                     -- database the USGS took the deposit from (e.g. Dicken and others 2016)
  location_ref         text,
  cmmi_environment     text,
  cmmi_group           text,
  cmmi_type            text,                     -- e.g. Porphyry copper, Porphyry copper-molybdenum, Porphyry copper +- gold
  reported_subtype     text,
  published_age        text,
  age_type             text,
  age_basis            text,
  age_method           text,
  date_mineral         text,
  numeric_age_ma       numeric,
  numeric_age_unc_ma   numeric,
  stratigraphic_age    text,
  assigned_age_ma      numeric,
  age_refs             text,
  tectonic_setting     text,
  tectonic_ref         text,
  ore_mt               numeric,                  -- USGS grade-tonnage figure, usually pre-mining total (production + reserves + resources)
  cu_pct               numeric,
  mo_pct               numeric,
  au_gt                numeric,
  ag_gt                numeric,
  gt_ref               text,
  comments             text,                     -- e.g. 'Grade-tonnage are code noncompliant resources.'
  occurrence_id        integer REFERENCES core.occurrences(occurrence_id),
  link_method          text NOT NULL,
  link_km              numeric,
  created_by           varchar NOT NULL DEFAULT CURRENT_USER,
  created_date         timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX usgs_porphyry_deposits_occ_idx ON core.usgs_porphyry_deposits (occurrence_id);
COMMENT ON TABLE core.usgs_porphyry_deposits IS 'USGS global porphyry copper database (2025, doi:10.5066/P14CCESQ), European/Turkish/Caucasus rows. ore_mt and grades are USGS grade-tonnage-model figures (usually pre-mining totals; some code noncompliant) - not current code-reported resources. US public domain; credit the USGS release.';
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
    c.execute("DELETE FROM core.usgs_porphyry_deposits WHERE created_by = %s", (TAG,)); print("porphyry rows", c.rowcount)
    c.execute("DELETE FROM core.external_ids WHERE created_by = %s", (TAG,)); print("external ids", c.rowcount)
    c.execute("DELETE FROM core.occurrence_commodities WHERE created_by = %s", (TAG,)); print("commodities", c.rowcount)
    for t in ("geochem.sample_occurrence_links", "core.occurrence_footprints", "core.occurrence_water_risk"):
        c.execute(f"DELETE FROM {t} x USING core.occurrences o WHERE o.occurrence_id = x.occurrence_id AND o.created_by = %s", (TAG,))
    c.execute("DELETE FROM core.occurrences WHERE created_by = %s", (TAG,)); print("occurrences", c.rowcount)
    g.commit(); print("UNDONE"); sys.exit()

STOP = r"\b(mine|mines|deposit|deposits|project|prospect|district|area|zone|the|copper|porphyry|cu|occurrence|showing|maden|madeni)\b"
ARTICLES = {"le", "la", "les", "l", "de", "du", "des", "el", "los", "las"}


def toks(s):
    s = unicodedata.normalize("NFKD", s or "").encode("ascii", "ignore").decode().lower()
    s = re.sub(r"[^a-z0-9 ]", " ", s)
    s = re.sub(STOP, " ", s)
    return [t for t in s.split() if t not in ARTICLES]


def same_deposit(a, b):
    ta, tb = toks(a), toks(b)
    if not ta or not tb: return False
    ja, jb = "".join(ta), "".join(tb)
    designator = lambda t: bool(re.fullmatch(r"\d+[a-z]?|[ivx]+|[a-z]", t))
    da, db = {t for t in ta if designator(t)}, {t for t in tb if designator(t)}
    if da and db and da != db: return False
    if difflib.SequenceMatcher(None, ja, jb).ratio() >= 0.9: return True
    tm = lambda x, y: x == y or (len(x) > 3 and len(y) > 3 and difflib.SequenceMatcher(None, x, y).ratio() >= 0.8)
    left_a = [x for x in ta if not any(tm(x, y) for y in tb)]
    left_b = [y for y in tb if not any(tm(x, y) for x in ta)]
    if len(left_a) == len(ta) or len(left_b) == len(tb): return False
    return not (left_a and left_b)


def num(s):
    s = (s or "").strip()
    if s in ("", "NA", "Not dated", "Not reported"): return None
    try: return float(s)
    except ValueError: return None


def txt(s):
    s = (s or "").strip()
    return s or None


raw = open(CSV, "rb").read().decode("cp1252")          # the release CSV is Windows-1252 (e.g. 0xB1 = '±')
c.execute("SELECT row_no FROM core.usgs_porphyry_deposits")
done = {x[0] for x in c.fetchall()}
assert len(done) >= 316, "load the Europe part first"
rows = [(i, r) for i, r in enumerate(csv.DictReader(io.StringIO(raw)), 1) if i not in done]
print("rows in scope", len(rows))
c.execute("SELECT count(*) FROM core.usgs_porphyry_deposits WHERE created_by = %s", (TAG,))
assert c.fetchone()[0] == 0, "already loaded - run --undo first"

# Wrong links seen in the dry run of 4 Dec 2026 (different site, smelter, quarry, placer, or a generic name 10-25 km away): always a new occurrence.
NO_LINK = {"Beavertown", "Bisbee", "Bodangora", "Crescent Peak", "El Hito", "Fortuna De Cobre (Lomas Bayas II)", "Highland Valley", "Kabba",
           "Mcgill", "Gold Lake", "Gunnison", "unnamed (lower Nikonda Creek)", "unnamed (on San Juan Bautista Island)", "Yuma King",
           "Paradise Basin", "SFS (New York Canyon)", "San Juan", "Gold Mountain", "Lone Star", "OK", "Santo Tomás", "Taurus", "TAM",
           "Chicken Mountain"}
counts = {"same_name": 0, "similar_name_nearby": 0, "same_name_other_commodity": 0, "new_occurrence": 0}
examples = []
for i, r in rows:
    name, lat, lon = r["DEPOSIT"].strip(), float(r["LATITUDE"]), float(r["LONGITUDE"])
    c.execute("""SELECT o.occurrence_id, o.name, ST_Distance(o.geog, ST_MakePoint(%s,%s)::geography)/1000 AS km
                 FROM core.occurrences o
                 WHERE o.is_active AND o.geog IS NOT NULL AND o.created_by IS DISTINCT FROM %s
                   AND EXISTS (SELECT 1 FROM core.occurrence_commodities oc WHERE oc.occurrence_id = o.occurrence_id AND oc.commodity_id IN (%s,%s,%s))
                   AND ST_DWithin(o.geog, ST_MakePoint(%s,%s)::geography, 25000)
                 ORDER BY o.geog <-> ST_MakePoint(%s,%s)::geography LIMIT 60""", (lon, lat, TAG, CU, MO, AU, lon, lat, lon, lat))
    cands = c.fetchall()
    link, method, km = None, "new_occurrence", None
    if name in NO_LINK: cands = []
    same = [x for x in cands if toks(x[1]) and toks(x[1]) == toks(name)]
    if same:
        link, method, km = same[0][0], "same_name", same[0][2]
    else:
        near = [x for x in cands if x[2] <= 5.0 and same_deposit(name, x[1])]
        if near:
            link, method, km = near[0][0], "similar_name_nearby", near[0][2]
    if method == "new_occurrence" and name not in NO_LINK:
        # same name within 2 km stored under another commodity (e.g. Ylöjärvi, Taipale filed as tungsten): link and add Cu as secondary
        c.execute("""SELECT o.occurrence_id, o.name, ST_Distance(o.geog, ST_MakePoint(%s,%s)::geography)/1000 FROM core.occurrences o
                     WHERE o.is_active AND o.geog IS NOT NULL AND o.created_by IS DISTINCT FROM %s AND ST_DWithin(o.geog, ST_MakePoint(%s,%s)::geography, 2000)
                     ORDER BY o.geog <-> ST_MakePoint(%s,%s)::geography LIMIT 20""", (lon, lat, TAG, lon, lat, lon, lat))
        other = [x for x in c.fetchall() if toks(x[1]) and toks(x[1]) == toks(name)]
        if other:
            link, method, km = other[0][0], "same_name_other_commodity", other[0][2]
            cands = cands + other
            if not DRY:
                c.execute("""INSERT INTO core.occurrence_commodities (occurrence_id, commodity_id, commodity_role, is_active, created_by)
                             VALUES (%s,%s,'SECONDARY',true,%s) ON CONFLICT DO NOTHING""", (link, CU, TAG))
    if method in ("similar_name_nearby", "same_name_other_commodity") or (method == "same_name" and km > 10):
        examples.append((name, r["COUNTRY"], method, [x for x in cands if x[0] == link][0][1], round(km, 1)))
    ore, cu, mo, au, ag = (num(r[k]) for k in ("ORE_TONNAGE_MT", "CU_PERCENT", "MO_PERCENT", "AU_GT", "AG_GT"))
    if method == "new_occurrence" and not DRY:
        c.execute("""SELECT j.jurisdiction_id FROM core.country_boundaries b JOIN core.jurisdictions j ON j.level = 'COUNTRY' AND j.iso_code3 = b.iso_a3
                     ORDER BY b.geom <-> ST_SetSRID(ST_MakePoint(%s,%s),4326) LIMIT 1""", (lon, lat))
        jr = c.fetchone()
        gt = ", ".join(x for x in [f"{ore:g} Mt" if ore else "", f"{cu:g} % Cu" if cu else "", f"{mo:g} % Mo" if mo else "",
                                    f"{au:g} g/t Au" if au else "", f"{ag:g} g/t Ag" if ag else ""] if x)
        com = " | ".join(x for x in [
            f"{name}: {r['CMMI_DEPOSIT_TYPE'].strip() or 'porphyry copper'} deposit/prospect from the USGS global porphyry copper database (2025), {URL}",
            f"USGS grade-tonnage (model figure, usually pre-mining total; not a current code-reported resource): {gt}" if gt else "",
            r["COMMENTS"].strip(),
            f"Age: {r['PUBLISHED_AGE'].strip()}" if r["PUBLISHED_AGE"].strip() not in ("", "Not dated") else "",
            f"Tectonic setting: {r['TECTONIC_SETTING'].strip()}" if r["TECTONIC_SETTING"].strip() not in ("", "Not reported") else "",
            f"Original source: {r['ORIGINAL_DATABASE_SOURCE'].strip()}", f"Load tag {TAG}"] if x)
        c.execute("""INSERT INTO core.occurrences (name, is_deposit, jurisdiction_id, geom, status, mineralization_style, comments, is_active,
                     created_by, created_date) VALUES (%s,%s,%s,ST_SetSRID(ST_MakePoint(%s,%s),4326),'UNKNOWN',%s,%s,true,%s,now())
                     RETURNING occurrence_id""",
                  (name, ore is not None, jr[0] if jr else None, lon, lat, (r["CMMI_DEPOSIT_TYPE"].strip() or "Porphyry copper")[:250], com, TAG))
        link = c.fetchone()[0]
        typ = r["CMMI_DEPOSIT_TYPE"].lower()
        coms = [(CU, "PRIMARY")] + [(cid, "SECONDARY") for cid, has in
                                    [(MO, bool(mo) or "molybdenum" in typ), (AU, bool(au) or "gold" in typ), (AG, bool(ag))] if has]
        for cid, role in coms:
            c.execute("""INSERT INTO core.occurrence_commodities (occurrence_id, commodity_id, commodity_role, is_active, created_by)
                         VALUES (%s,%s,%s,true,%s) ON CONFLICT DO NOTHING""", (link, cid, role, TAG))
    counts[method] += 1
    if DRY: continue
    c.execute("""INSERT INTO core.usgs_porphyry_deposits (row_no, deposit, country, lat, lon, geom, original_source, location_ref, cmmi_environment,
                 cmmi_group, cmmi_type, reported_subtype, published_age, age_type, age_basis, age_method, date_mineral, numeric_age_ma,
                 numeric_age_unc_ma, stratigraphic_age, assigned_age_ma, age_refs, tectonic_setting, tectonic_ref, ore_mt, cu_pct, mo_pct, au_gt,
                 ag_gt, gt_ref, comments, occurrence_id, link_method, link_km, created_by)
                 VALUES (%s,%s,%s,%s,%s,ST_SetSRID(ST_MakePoint(%s,%s),4326),%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)""",
              (i, name, txt(r["COUNTRY"]), lat, lon, lon, lat, txt(r["ORIGINAL_DATABASE_SOURCE"]), txt(r["LOCATION_REF"]),
               txt(r["CMMI_DEPOSIT_ENVIRONMENT"]), txt(r["CMMI_DEPOSIT_GROUP"]), txt(r["CMMI_DEPOSIT_TYPE"]), txt(r["REPORTED_DEPOSIT_SUBTYPE"]),
               txt(r["PUBLISHED_AGE"]), txt(r["AGE_TYPE"]), txt(r["AGE_BASIS"]), txt(r["METHOD"]), txt(r["DATE_MINERAL"]),
               num(r["NUMERIC_AGE_MINER_MA"]), num(r["NUMERIC_AGE_UNCERTAINTY_MA"]), txt(r["STRATIGRAPHIC_AGE"]), num(r["ASSIGNED_AGE_MA"]),
               txt(r["AGE_REFERENCES"]), txt(r["TECTONIC_SETTING"]), txt(r["TECTONIC_SETTING_REFERENCE"]), ore, cu, mo, au, ag,
               txt(r["G-T_REF"]), txt(r["COMMENTS"]), link, method, round(km, 2) if km is not None else None, TAG))
    c.execute("""INSERT INTO core.external_ids (entity_type, entity_id, source_system, source_id, match_confidence, created_by)
                 VALUES ('OCCURRENCE',%s,%s,%s,%s,%s) ON CONFLICT DO NOTHING""",
              (link, SRC, f"row {i} {name}"[:250], {"same_name": "HIGH", "similar_name_nearby": "MEDIUM", "same_name_other_commodity": "MEDIUM", "new_occurrence": "SOURCE"}[method], TAG))

print(counts)
for x in examples: print("  ", x)
if DRY:
    g.rollback(); print("DRY RUN - nothing written"); sys.exit()
c.execute("""UPDATE core.data_sources SET dataset_name = 'A global database of porphyry copper deposits and prospects (2025) - all 2,394 deposits worldwide (core.usgs_porphyry_deposits)',
             caveats = 'Grade-tonnage figures are USGS grade-tonnage-model values (usually pre-mining totals), some flagged code noncompliant; not current resources.',
             evidence_date = '2026-12-04' WHERE source_system = %s""", (SRC,))
assert c.rowcount == 1
c.execute("GRANT SELECT ON core.usgs_porphyry_deposits TO cm_app_readonly")
g.commit()
print("loaded")
