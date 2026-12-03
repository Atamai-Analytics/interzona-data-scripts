"""Load the IAEA World Distribution of Uranium Deposits (2nd ed., 2018, STI/PUB/1800) into interzona_cm (2026-12-03).

PERMISSION: granted by the IAEA Publishing Section (Miriam Edvardsen) on 3 Dec 2026 FOR THE PROTOTYPE ONLY. Before any commercial
product, contact the IAEA again. Our commitments (reply of 25 Nov 2026): an AI disclaimer on every answer using IAEA data; credit
"IAEA, World Distribution of Uranium Deposits, 2nd ed. (STI/PUB/1800), (c) IAEA 2018" with the landing-page link and the UDEPO ids;
the same credit under tables, in map pop-ups and in downloads; a note that resources are IAEA ranges and locations approximate.
Evidence: Documents/Licence_Evidence/IAEA_UDEPO/EVIDENCE.md.

Input: D:/CriticalMineralsDB/World/IAEA_Uranium_Deposits_2018_STAGING/iaea_udepo_2018_map_extract_STAGING.csv (1,950 deposits read from
the map PDF on 24 Nov 2026: UDEPO id, name, type, subtype, resource range tU, grade range % U, position read from the world map, median
error ~3 km).

Tables
- core.iaea_uranium_deposits (new): one row per UDEPO deposit with the IAEA attributes, its own position, and occurrence_id = the
  core.occurrences record it is shown as (link_method: same_name = same name within 25 km of an existing uranium record;
  similar_name_nearby = another uranium record within 5 km whose name is similar (ratio >= 0.70); new_occurrence = created here).
- core.occurrences: a new record (is_deposit, U primary, status UNKNOWN, position_accuracy MAP_READ) for each deposit not linked.
- core.external_ids: source_system IAEA_UDEPO_2018 -> udepo_id for every linked or created occurrence.
- core.data_sources: IAEA_UDEPO_2018 (licence = IAEA permission for the prototype only).

Rollback: python load_iaea_udepo_20261203.py --undo
Usage: python load_iaea_udepo_20261203.py [--dry | --undo]
"""
import csv, difflib, os, re, sys
import psycopg2

DRY = "--dry" in sys.argv
UNDO = "--undo" in sys.argv
HERE = os.path.dirname(os.path.abspath(__file__))
TAG = "iaea_udepo_20261203"
SRC = "IAEA_UDEPO_2018"
CSV = "D:/CriticalMineralsDB/World/IAEA_Uranium_Deposits_2018_STAGING/iaea_udepo_2018_map_extract_STAGING.csv"
URL = "https://www.iaea.org/publications/12314/world-distribution-of-uranium-deposits"
CREDIT = "IAEA, World Distribution of Uranium Deposits, 2nd ed. (STI/PUB/1800), (c) IAEA 2018"
U_ID = 1102

DDL = """
CREATE TABLE core.iaea_uranium_deposits (
  udepo_id            integer PRIMARY KEY,
  name                text NOT NULL,
  deposit_type        text,           -- IAEA classification, e.g. Sandstone, Proterozoic unconformity
  deposit_subtype     text,
  resources_tu_range  text,           -- IAEA range as printed, tonnes U (max of original resource, production or remaining resource)
  resources_tu_min    numeric,
  resources_tu_max    numeric,        -- NULL for the open top class '> 1000000'
  grade_u_pct_range   text,           -- IAEA grade range as printed, % U
  lat                 double precision,
  lon                 double precision,
  geom                geometry(Point, 4326),
  position_note       text,
  occurrence_id       integer REFERENCES core.occurrences(occurrence_id),
  link_method         text NOT NULL,  -- same_name / similar_name_nearby / new_occurrence
  link_km             numeric,
  created_by          varchar NOT NULL DEFAULT CURRENT_USER,
  created_date        timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX iaea_uranium_deposits_occ_idx ON core.iaea_uranium_deposits (occurrence_id);
COMMENT ON TABLE core.iaea_uranium_deposits IS 'IAEA World Distribution of Uranium Deposits, 2nd ed. 2018 (STI/PUB/1800), (c) IAEA 2018 - used with IAEA permission for the prototype only (3 Dec 2026). Resources and grades are IAEA RANGES; positions read from the world map (~3 km). Every answer using it needs the IAEA credit, link and disclaimer.';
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
    c.execute("DROP TABLE IF EXISTS core.iaea_uranium_deposits")
    c.execute("DELETE FROM core.external_ids WHERE created_by = %s", (TAG,)); print("external ids", c.rowcount)
    c.execute("DELETE FROM core.occurrence_commodities WHERE created_by = %s", (TAG,)); print("commodities", c.rowcount)
    c.execute("DELETE FROM geochem.sample_occurrence_links l USING core.occurrences o WHERE o.occurrence_id = l.occurrence_id AND o.created_by = %s", (TAG,))
    c.execute("DELETE FROM core.occurrence_footprints f USING core.occurrences o WHERE o.occurrence_id = f.occurrence_id AND o.created_by = %s", (TAG,))
    c.execute("DELETE FROM core.occurrence_water_risk w USING core.occurrences o WHERE o.occurrence_id = w.occurrence_id AND o.created_by = %s", (TAG,))
    c.execute("DELETE FROM core.occurrences WHERE created_by = %s", (TAG,)); print("occurrences", c.rowcount)
    c.execute("DELETE FROM core.data_sources WHERE source_system = %s AND created_by = %s", (SRC, TAG))
    g.commit(); print("UNDONE"); sys.exit()

STOP = r"\b(mine|mines|deposit|deposits|project|prospect|district|area|zone|the|uranium|occurrence|showing)\b"
norm = lambda s: " ".join(re.sub(STOP, " ", re.sub(r"[^a-z0-9 ]", " ", (s or "").lower())).split())


import unicodedata
ARTICLES = {"le", "la", "les", "l", "de", "du", "des", "el", "los", "las"}


def toks(s):
    s = unicodedata.normalize("NFKD", s or "").encode("ascii", "ignore").decode().lower()
    s = re.sub(r"\(\d+\)", " ", s)                      # French department numbers, e.g. "Courmont (58)"
    return [t for t in norm(s).split() if t not in ARTICLES]


def same_deposit(a, b):
    """True when two names plausibly name the same deposit: the names without spaces are near-identical, or every word of one name
    matches a word of the other (spelling variants allowed) and only one side has extra words. Different numbers/letters never match."""
    ta, tb = toks(a), toks(b)
    if not ta or not tb: return False
    ja, jb = "".join(ta), "".join(tb)
    designator = lambda t: bool(re.fullmatch(r"\d+[a-z]?|[ivx]+|[a-z]", t))
    da, db = {t for t in ta if designator(t)}, {t for t in tb if designator(t)}
    if da and db and da != db: return False             # Tigre III vs Tigre I, Sue A vs Sue C, Section 33 vs Section 23
    if difflib.SequenceMatcher(None, ja, jb).ratio() >= 0.9: return True
    tm = lambda x, y: x == y or (len(x) > 3 and len(y) > 3 and difflib.SequenceMatcher(None, x, y).ratio() >= 0.8)
    left_a = [x for x in ta if not any(tm(x, y) for y in tb)]
    left_b = [y for y in tb if not any(tm(x, y) for x in ta)]
    if len(left_a) == len(ta) or len(left_b) == len(tb): return False   # no shared word at all
    return not (left_a and left_b)                       # extra words on one side only (Jabiluka 2 vs Jabiluka)


def rng(s):
    s = (s or "").replace(",", "").strip()
    m = re.match(r"^(\d+)\s*-\s*(\d+)$", s)
    if m: return float(m.group(1)), float(m.group(2))
    m = re.match(r"^>\s*(\d+)$", s)
    if m: return float(m.group(1)), None
    m = re.match(r"^<\s*(\d+)$", s)
    if m: return 0.0, float(m.group(1))
    return None, None


rows = list(csv.DictReader(open(CSV, encoding="utf-8")))
c.execute("SELECT to_regclass('core.iaea_uranium_deposits')")
assert c.fetchone()[0] is None, "already loaded - run --undo first"
if not DRY:
    c.execute(DDL)

counts = {"same_name": 0, "similar_name_nearby": 0, "new_occurrence": 0}
for r in rows:
    uid, name = int(r["udepo_id"]), r["name"].strip()
    lat, lon = float(r["lat"]), float(r["lon"])
    # Best existing uranium record: same name within 25 km, else a similar name within 5 km.
    c.execute("""SELECT o.occurrence_id, o.name, ST_Distance(o.geog, ST_MakePoint(%s,%s)::geography)/1000 AS km
                 FROM core.occurrences o JOIN core.occurrence_commodities oc ON oc.occurrence_id = o.occurrence_id AND oc.commodity_id = %s
                 WHERE o.is_active AND o.geog IS NOT NULL AND o.created_by IS DISTINCT FROM %s
                   AND ST_DWithin(o.geog, ST_MakePoint(%s,%s)::geography, 25000)
                 ORDER BY o.geog <-> ST_MakePoint(%s,%s)::geography LIMIT 40""", (lon, lat, U_ID, TAG, lon, lat, lon, lat))
    cands = c.fetchall()   # existing records only: never match a deposit created earlier in this run
    link, method, km = None, "new_occurrence", None
    same = [x for x in cands if toks(x[1]) and toks(x[1]) == toks(name)]
    if same:
        link, method, km = same[0][0], "same_name", same[0][2]
    else:
        near = [x for x in cands if x[2] <= 5.0 and same_deposit(name, x[1])]
        if near:
            link, method, km = near[0][0], "similar_name_nearby", near[0][2]
    lo, hi = rng(r["resources_tU_range"])
    if method == "new_occurrence":
        c.execute("""SELECT j.jurisdiction_id FROM core.country_boundaries b JOIN core.jurisdictions j ON j.level = 'COUNTRY' AND j.iso_code3 = b.iso_a3
                     ORDER BY b.geom <-> ST_SetSRID(ST_MakePoint(%s,%s),4326) LIMIT 1""", (lon, lat))
        jr = c.fetchone()
        com = " | ".join(x for x in [
            f"{name}: uranium deposit from the {CREDIT} (UDEPO id {uid}), {URL}",
            f"IAEA type: {r['type'] or 'not given'}{(' / ' + r['subtype']) if r['subtype'] else ''}",
            f"IAEA resource range {r['resources_tU_range']} tU (maximum of original resource, production or remaining resource; may be historic); grade range {r['grade_U_pct_range']} % U",
            "POSITION IS APPROXIMATE: read from the IAEA 2018 world map (median error about 3 km; more where symbols overlap)",
            "Used with IAEA permission for the prototype only (3 Dec 2026)",
            f"Load tag {TAG}"] if x)
        if not DRY:
            c.execute("""INSERT INTO core.occurrences (name, is_deposit, jurisdiction_id, geom, status, size_category, comments, is_active, created_by,
                         created_date, position_accuracy) VALUES (%s,true,%s,ST_SetSRID(ST_MakePoint(%s,%s),4326),'UNKNOWN',NULL,%s,true,%s,now(),'MAP_READ')
                         RETURNING occurrence_id""", (name, jr[0] if jr else None, lon, lat, com, TAG))
            link = c.fetchone()[0]
            c.execute("""INSERT INTO core.occurrence_commodities (occurrence_id, commodity_id, commodity_role, is_active, created_by)
                         VALUES (%s,%s,'PRIMARY',true,%s) ON CONFLICT DO NOTHING""", (link, U_ID, TAG))
    counts[method] += 1
    if DRY: continue
    c.execute("""INSERT INTO core.iaea_uranium_deposits (udepo_id, name, deposit_type, deposit_subtype, resources_tu_range, resources_tu_min, resources_tu_max,
                 grade_u_pct_range, lat, lon, geom, position_note, occurrence_id, link_method, link_km, created_by)
                 VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,ST_SetSRID(ST_MakePoint(%s,%s),4326),%s,%s,%s,%s,%s)""",
              (uid, name, r["type"] or None, r["subtype"] or None, r["resources_tU_range"] or None, lo, hi, r["grade_U_pct_range"] or None,
               lat, lon, lon, lat, r["position_note"], link, method, round(km, 2) if km is not None else None, TAG))
    c.execute("""INSERT INTO core.external_ids (entity_type, entity_id, source_system, source_id, match_confidence, created_by)
                 VALUES ('OCCURRENCE',%s,%s,%s,%s,%s) ON CONFLICT DO NOTHING""",
              (link, SRC, str(uid), {"same_name": "HIGH", "similar_name_nearby": "MEDIUM", "new_occurrence": "SOURCE"}[method], TAG))

print(counts)
if DRY:
    g.rollback(); print("DRY RUN - nothing written"); sys.exit()
# Derived columns kept by triggers elsewhere: refresh the new occurrences' convenience columns the same way other loaders rely on.
c.execute("""INSERT INTO core.data_sources (source_system, publisher, dataset_name, licence, licence_url, attribution_required, attribution_text, is_loaded,
             licence_status, caveats, evidence_location, evidence_date, is_active, created_by, created_date)
             VALUES (%s, 'International Atomic Energy Agency (IAEA)', 'World Distribution of Uranium Deposits, 2nd ed. 2018 (STI/PUB/1800): 1,950 deposits (core.iaea_uranium_deposits)',
             'IAEA permission for the prototype only (granted 3 Dec 2026); (c) IAEA 2018', %s, true, %s, true,
             'Permission granted for the PROTOTYPE by the IAEA Publishing Section on 3 Dec 2026; contact the IAEA again before any commercial product.',
             'Resources and grades are IAEA ranges (maximum of original resource, production or remaining resource; possibly historic). Positions read from the world map (~3 km). Every answer using these data must carry the IAEA credit, link and AI disclaimer.',
             'D:/CriticalMineralsDB/Documents/Licence_Evidence/IAEA_UDEPO', '2026-12-03', true, %s, now())""",
          (SRC, URL, CREDIT + ". " + URL, TAG))
c.execute("GRANT SELECT ON core.iaea_uranium_deposits TO cm_app_readonly")
g.commit()
print("loaded")
