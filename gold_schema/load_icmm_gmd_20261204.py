"""Load the ICMM Global Mining Dataset Version 2 (November 2026; (c) ICMM 2026, CC BY 4.0) into interzona_cm (2026-12-04).

Input: D:/CriticalMineralsDB/Documents/RAG/Ingest/global-mining-dataset-2.xlsx, sheet 'Dataset Version 2' (7,270 public facilities: large-scale,
formal mines, smelters, refineries, plants and steel plants; S&P-only sites withheld by ICMM). COAL sites (primary commodity coal, 3,632) are
NOT loaded (outside the platform's scope).

Tables
- core.icmm_facilities (new): one row per non-coal ICMM facility with ICMM's attributes (confidence factor, asset type, group names,
  commodities) and occurrence_id = the core.occurrences record it is shown as. link_method:
    same_name             - an existing occurrence within 10 km whose name matches the ICMM name or one of its group names
    nearby_same_commodity - no name match, but an existing occurrence within 1 km sharing the ICMM primary commodity
    new_occurrence        - created here
- core.occurrences: new record for each unlinked facility (is_deposit = the site includes a mine; status UNKNOWN - ICMM lists operating
  and some closed sites with a visible footprint; coordinates are ICMM's, cluster centres for grouped sites).
- core.occurrence_commodities: primary / secondary / other commodities of new occurrences (mapped to element symbols where possible).
- core.external_ids: source_system ICMM_GMD_V2 -> ICMM id for every linked or created occurrence.
- core.data_sources: ICMM_GMD_V2.

Rollback: python load_icmm_gmd_20261204.py --undo
Usage: python load_icmm_gmd_20261204.py [--dry | --undo]
"""
import collections, difflib, os, re, sys, unicodedata
import openpyxl, psycopg2

DRY = "--dry" in sys.argv
UNDO = "--undo" in sys.argv
HERE = os.path.dirname(os.path.abspath(__file__))
TAG = "icmm_gmd_20261204"
SRC = "ICMM_GMD_V2"
XLSX = "D:/CriticalMineralsDB/Documents/RAG/Ingest/global-mining-dataset-2.xlsx"
URL = "https://map.icmm.com"
CREDIT = "Source: ICMM Global Mining Dataset Version 2 (November 2026), (c) ICMM 2026, licensed under CC BY 4.0"

# ICMM commodity word -> core.commodities name (element symbols or named commodities). Unmapped words stay in the comments only.
CMAP = {"gold": "Au", "copper": "Cu", "bopper": "Cu", "silver": "Ag", "iron": "Fe", "iron ore": "Fe", "steel": "Fe", "nickel": "Ni", "ferronickel": "Ni",
        "zinc": "Zn", "lead": "Pb", "tin": "Sn", "cobalt": "Co", "pge/pgm": "PGE", "platinum group metals": "PGE", "platinum": "Pt", "palladium": "Pd",
        "rhodium": "Rh", "iridium": "Ir", "ruthenium": "Ru", "osmium": "Os", "aluminium": "Al", "alumina": "Alumina", "bauxite": "Bauxite",
        "chromite": "Chromite", "chromium": "Cr", "ferrochrome": "Cr", "barium": "Ba", "tungsten": "W", "ferrotungsten": "W", "molybdenum": "Mo",
        "ferromolybdenum": "Mo", "lithium": "Li", "manganese": "Mn", "ferromanganese": "Mn", "silicomanganese": "Mn", "uranium": "U",
        "antimony": "Sb", "cadmium": "Cd", "cadmiuum": "Cd", "tantalum": "Ta", "niobium": "Nb", "arsenic": "As", "titanium": "Ti", "zircon": "Zircon",
        "zicron": "Zircon", "ree": "REE", "lanthanides": "REE", "diamond": "Diamond", "leucoxene": "Leucoxene", "rutile": "Rutile", "ilmenite": "Ilmenite",
        "magnesium": "Mg", "vanadium": "V", "ferrovanadium": "V", "potash": "Potash", "graphite": "Graphite", "mercury": "Hg", "indium": "In",
        "gallium": "Ga", "germanium": "Ge", "bismuth": "Bi", "tellurium": "Te", "selenium": "Se", "scandium": "Sc", "beryllium": "Be",
        "strontium": "Sr", "kaolin": "Kaolin", "monazite": "Monazite", "yttrium": "Y", "lanthanum": "La", "neodymium": "Nd", "praseodymium": "Pr",
        "dysprosium": "Dy", "hafnium": "Hf", "caesium": "Cs", "rubidium": "Rb", "boron": "B", "borates": "B", "fluorspar": "F",
        "phosphate": "Phosphate Rock", "heavy mineral sands": "Heavy Mineral Sand", "erbium": "Er", "europium": "Eu", "gadolinium": "Gd",
        "terbium": "Tb", "samarium": "Sm", "holmium": "REE", "lutetium": "REE", "thulium": "REE", "ytterbium": "REE", "ferrosilicon": "Si",
        "ferrosilicon manganese": "Mn", "potassium oxide": "Potash", "potassium sulfate": "Potash"}

DDL = """
CREATE TABLE core.icmm_facilities (
  icmm_id             text PRIMARY KEY,
  name                text NOT NULL,
  group_names         text,            -- all site names ICMM clustered into this record (2.5 km radius, or similar names within 15 km)
  confidence_factor   text,            -- High / Moderate / Very Low (ICMM definitions; Very Low = single-source WAPHA entry)
  asset_type          text,            -- Mine, Smelter, Refinery, Plant, Steel Plant or combinations
  country             text,
  region              text,
  primary_commodity   text,
  secondary_commodity text,
  other_commodities   text,
  lat                 double precision,
  lon                 double precision,
  geom                geometry(Point, 4326),
  occurrence_id       integer REFERENCES core.occurrences(occurrence_id),
  link_method         text NOT NULL,   -- same_name / nearby_same_commodity / new_occurrence
  link_km             numeric,
  created_by          varchar NOT NULL DEFAULT CURRENT_USER,
  created_date        timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX icmm_facilities_occ_idx ON core.icmm_facilities (occurrence_id);
CREATE INDEX icmm_facilities_geom_idx ON core.icmm_facilities USING gist (geom);
COMMENT ON TABLE core.icmm_facilities IS 'ICMM Global Mining Dataset Version 2 (November 2026), (c) ICMM 2026, CC BY 4.0 - large-scale formal mines, smelters, refineries and plants (public release; coal sites not loaded). Credit ICMM; ICMM does not endorse any analysis.';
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
    c.execute("DROP TABLE IF EXISTS core.icmm_facilities")
    c.execute("DELETE FROM core.external_ids WHERE created_by = %s", (TAG,)); print("external ids", c.rowcount)
    c.execute("DELETE FROM core.occurrence_commodities WHERE created_by = %s", (TAG,)); print("commodities", c.rowcount)
    for t in ("geochem.sample_occurrence_links", "core.occurrence_footprints", "core.occurrence_water_risk"):
        c.execute(f"DELETE FROM {t} x USING core.occurrences o WHERE o.occurrence_id = x.occurrence_id AND o.created_by = %s", (TAG,))
    c.execute("DELETE FROM core.occurrences WHERE created_by = %s", (TAG,)); print("occurrences", c.rowcount)
    c.execute("DELETE FROM core.data_sources WHERE source_system = %s AND created_by = %s", (SRC, TAG))
    g.commit(); print("UNDONE"); sys.exit()

STOP = r"\b(mine|mines|mining|deposit|deposits|project|operation|operations|complex|smelter|refinery|plant|works|pit|the|of|and|co|ltd|sa|inc|corp)\b"
ARTICLES = {"le", "la", "les", "l", "de", "du", "des", "el", "los", "las", "do", "da", "dos", "das"}


def toks(s):
    s = unicodedata.normalize("NFKD", s or "").encode("ascii", "ignore").decode().lower()
    s = re.sub(STOP, " ", re.sub(r"[^a-z0-9 ]", " ", s))
    return [t for t in s.split() if t not in ARTICLES]


def same_site(a, b):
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


c.execute("SELECT lower(commodity_name), commodity_id FROM core.commodities WHERE is_active")
CID = dict(c.fetchall())
cid = lambda w: CID.get((CMAP.get((w or "").strip().lower()) or "").lower())

wb = openpyxl.load_workbook(XLSX, read_only=True, data_only=True)
rows = list(wb["Dataset Version 2"].iter_rows(values_only=True))
H = rows[0]
assert list(H[:12]) == ["ICMMID", "Confidence Factor", "Mine Name", "Group Names", "Latitude", "Longitude", "Asset Type", "Country/region", "Region",
                        "Primary Commodity", "Secondary Commodity", "Other Commodities"], H
data = [r for r in rows[1:] if r[0]]
coal = [r for r in data if (r[9] or "").strip().lower() == "coal"]
data = [r for r in data if (r[9] or "").strip().lower() != "coal"]
print(f"{len(data)} non-coal facilities ({len(coal)} coal sites not loaded)")

c.execute("SELECT to_regclass('core.icmm_facilities')")
assert c.fetchone()[0] is None, "already loaded - run --undo first"
if not DRY:
    c.execute(DDL)

counts, unmapped = collections.Counter(), collections.Counter()
for r in data:
    iid, conf, name, groups, lat, lon, atype, country, region, p1, p2, p3 = [x.strip() if isinstance(x, str) else x for x in r[:12]]
    lat, lon = float(lat), float(lon)
    names = [name] + [x.strip() for x in (groups or "").split(";") if x.strip() and x.strip() != name]
    c.execute("""SELECT o.occurrence_id, o.name, ST_Distance(o.geog, ST_MakePoint(%s,%s)::geography)/1000 AS km,
                        EXISTS (SELECT 1 FROM core.occurrence_commodities oc WHERE oc.occurrence_id = o.occurrence_id AND oc.commodity_id = %s) AS same_com
                 FROM core.occurrences o
                 WHERE o.is_active AND o.geog IS NOT NULL AND o.created_by IS DISTINCT FROM %s
                   AND ST_DWithin(o.geog, ST_MakePoint(%s,%s)::geography, 10000)
                 ORDER BY o.geog <-> ST_MakePoint(%s,%s)::geography LIMIT 60""", (lon, lat, cid(p1), TAG, lon, lat, lon, lat))
    cands = c.fetchall()
    link, method, km = None, "new_occurrence", None
    hit = next((x for x in cands if any(same_site(n, x[1]) for n in names)), None)
    if hit:
        link, method, km = hit[0], "same_name", hit[2]
    else:
        near = next((x for x in cands if x[2] <= 1.0 and x[3]), None)
        if near:
            link, method, km = near[0], "nearby_same_commodity", near[2]
    coms = [p1, p2] + [x.strip() for x in re.split(r"[;,]", p3 or "") if x.strip()]
    for w in coms:
        if w and not cid(w): unmapped[w.lower()] += 1
    if method == "new_occurrence" and not DRY:
        c.execute("""SELECT j.jurisdiction_id FROM core.country_boundaries b JOIN core.jurisdictions j ON j.level = 'COUNTRY' AND j.iso_code3 = b.iso_a3
                     ORDER BY b.geom <-> ST_SetSRID(ST_MakePoint(%s,%s),4326) LIMIT 1""", (lon, lat))
        jr = c.fetchone()
        com = " | ".join(x for x in [
            f"{name}: {atype or 'facility'} from the ICMM Global Mining Dataset Version 2 (ICMM id {iid}), {URL}",
            f"ICMM confidence factor: {conf}" + (" (single-source WAPHA entry; treat with caution)" if conf == "Very Low" else ""),
            f"ICMM commodities: {', '.join(x for x in coms if x)}",
            f"ICMM group names: {groups}" if groups and groups != name else "",
            "ICMM lists large-scale formal operations with a visible footprint (mostly operating); status not given. Position = ICMM coordinates (cluster centre for grouped sites)",
            CREDIT, f"Load tag {TAG}"] if x)
        c.execute("""INSERT INTO core.occurrences (name, is_deposit, jurisdiction_id, geom, status, comments, is_active, created_by, created_date)
                     VALUES (%s,%s,%s,ST_SetSRID(ST_MakePoint(%s,%s),4326),'UNKNOWN',%s,true,%s,now()) RETURNING occurrence_id""",
                  (name, "mine" in (atype or "").lower(), jr[0] if jr else None, lon, lat, com, TAG))
        link = c.fetchone()[0]
        seen = set()
        for role, w in [("PRIMARY", p1), ("SECONDARY", p2)] + [("SECONDARY", x) for x in coms[2:]]:
            k = cid(w)
            if k and k not in seen:
                seen.add(k)
                c.execute("""INSERT INTO core.occurrence_commodities (occurrence_id, commodity_id, commodity_role, is_active, created_by)
                             VALUES (%s,%s,%s,true,%s) ON CONFLICT DO NOTHING""", (link, k, role, TAG))
    counts[method] += 1
    if DRY: continue
    c.execute("""INSERT INTO core.icmm_facilities (icmm_id, name, group_names, confidence_factor, asset_type, country, region, primary_commodity,
                 secondary_commodity, other_commodities, lat, lon, geom, occurrence_id, link_method, link_km, created_by)
                 VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,ST_SetSRID(ST_MakePoint(%s,%s),4326),%s,%s,%s,%s)""",
              (iid, name, groups, conf, atype, country, region, p1, p2, p3, lat, lon, lon, lat, link, method,
               round(km, 2) if km is not None else None, TAG))
    c.execute("""INSERT INTO core.external_ids (entity_type, entity_id, source_system, source_id, match_confidence, created_by)
                 VALUES ('OCCURRENCE',%s,%s,%s,%s,%s) ON CONFLICT DO NOTHING""",
              (link, SRC, iid, {"same_name": "HIGH", "nearby_same_commodity": "MEDIUM", "new_occurrence": "SOURCE"}[method], TAG))

print(dict(counts)); print("unmapped commodity words:", unmapped.most_common(20))
if DRY:
    g.rollback(); print("DRY RUN - nothing written"); sys.exit()
c.execute("""INSERT INTO core.data_sources (source_system, publisher, dataset_name, licence, licence_url, attribution_required, attribution_text, is_loaded,
             licence_status, caveats, evidence_location, evidence_date, is_active, created_by, created_date)
             VALUES (%s, 'International Council on Mining and Metals (ICMM)', 'Global Mining Dataset Version 2 (November 2026): non-coal facilities (core.icmm_facilities)',
             'CC BY 4.0', 'https://creativecommons.org/licenses/by/4.0/', true, %s, true, 'OK - open licence (commercial use allowed with credit)',
             'Public release only (S&P-sourced sites withheld by ICMM); coal not loaded. Confidence factor per site (Very Low = single-source WAPHA). Grouped sites use cluster-centre coordinates. ICMM does not endorse any analysis; if modified, say so.',
             'D:/CriticalMineralsDB/Documents/RAG/Ingest/global-mining-dataset-2.xlsx (About sheet)', '2026-12-04', true, %s, now())""",
          (SRC, CREDIT, TAG))
c.execute("GRANT SELECT ON core.icmm_facilities TO cm_app_readonly")
g.commit()
print("loaded")
