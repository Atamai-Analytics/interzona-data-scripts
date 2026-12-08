"""Load the USGS U.S. graphite sites compilation (Zach, Lederer and Case, 2026, "U.S. graphite sites compilation",
USGS data release doi:10.5066/P15IUBV6) into interzona_cm (2026-12-07).

Licence: CC0 1.0 (ScienceBase rights field), USGS-authored; evidence D:/CriticalMineralsDB/Documents/Licence_Evidence/USGS_US_GRAPHITE.
Source file: D:/CriticalMineralsDB/USA/Exports December 2026/USGraphite_Locations.csv (516 sites; MD5 matches ScienceBase).

Tables
- core.usgs_graphite_sites (new): one row per site with the USGS attributes (graphite type, rank 1-5, past producer, geologic unit,
  references) and occurrence_id = the core.occurrences record it is shown as. link_method:
    mrds_id         = the site's MRDS dep_id (MRDS_ref1, else MRDS_refother) is an active USGS_MRDS record
    name_nearby     = same/similar name (site name or an alternate name) within 5 km of an active record
    new_occurrence  = created here
  move_km = distance between the USGS point and the linked record.
- core.occurrences: new records (graphite primary when the USGS lists graphite as primary commodity, otherwise the listed primary
  commodity first and graphite secondary). Linked records: graphite added if missing; status raised to PAST_PRODUCER where USGS says
  past producer and the record was UNKNOWN/OCCURRENCE/PROSPECT (old status kept in core.usgs_graphite_sites.old_status for --undo).
  With --move: records linked by MRDS id are moved to the USGS point when it is >0.25 km away (old point kept in old_geom), because
  the USGS checked these locations (LiDAR, USMIN) and our MRDS copies have known coordinate errors (e.g. whole-degree offsets).
  Sample links of records moved >2 km are removed (they were measured from the wrong point; backed up in
  core.usgs_graphite_links_removed and restored by --undo). Rows 272-278 of the USGS file have coordinates shifted by two rows
  (e.g. Barrett Mfg Co. Quarry, NY carries Iron Mountain NM's point): coord_suspect = true, never moved, never used for new records.
  Without --move, locations are left alone.
- core.external_ids: USGS_US_GRAPHITE -> '<state>|<site_name>|row <n>'.
- core.data_sources: USGS_US_GRAPHITE.

Usage: python load_usgs_graphite_20261207.py [--dry] [--move] | --undo
"""
import csv, difflib, os, re, sys, unicodedata, collections
import psycopg2

sys.stdout.reconfigure(encoding="utf-8")
DRY, UNDO, MOVE = "--dry" in sys.argv, "--undo" in sys.argv, "--move" in sys.argv
HERE = os.path.dirname(os.path.abspath(__file__))
TAG = "usgs_graphite_20261207"
SRC = "USGS_US_GRAPHITE"
CSV = "D:/CriticalMineralsDB/USA/Exports December 2026/USGraphite_Locations.csv"
URL = "https://doi.org/10.5066/P15IUBV6"
CREDIT = "Zach, T.A., Lederer, G.W., and Case, G.N.D., 2026, U.S. graphite sites compilation: U.S. Geological Survey data release, https://doi.org/10.5066/P15IUBV6"
GRAPHITE = 994
COM = {"graphite": 994, "mica": 1001, "feldspar": 990, "quartz": 1006, "talc": 1015, "talc-soapstone": 1015, "kyanite": 1023, "tourmaline": 903,
       "asbestos": 978, "diamond": 987, "clay": 984, "limestone": 939, "limestone-general": 939, "magnetite": 999, "marble-dimension": 940,
       "sulfur-pyrite": 1005, "barium-barite": 1079, "beryllium": 1080, "mercury": 1086, "lithium": 1089, "molybdenum": 1091, "niobium": 1092,
       "tantalum": 1099, "tungsten": 1103, "copper": 1106, "chromium": 1110, "iron": 1111, "manganese": 1112, "titanium": 1113,
       "titanium-metal": 1113, "vanadium": 1114, "gold": 1116, "antimony": 1146, "phosphorus-phosphates": 1152, "sulfur": 1153, "tin": 1097,
       "uranium": 1102, "lead": 1108, "zinc": 1109, "silver": 1115, "arsenic": 1143}

DDL = """
CREATE TABLE core.usgs_graphite_sites (
  row_no            integer PRIMARY KEY,           -- data row number in USGraphite_Locations.csv (first data row = 1)
  site_name         text NOT NULL,
  alt_names         text,
  state             text,
  county            text,
  lat               double precision,
  lon               double precision,
  geom              geometry(Point, 4326),
  location_comment  text,                          -- MRDS / new / updated / USMIN (what the USGS point is based on)
  past_producer     boolean,
  primary_commodity text,
  other_commodity   text,
  geologic_unit     text,
  graphite_type     text,                          -- flake / amorphous / vein (lump, chip) / unknown
  usgs_rank         smallint,                      -- 1 large (>1 Mt ore or >100 kt graphite) ... 5 graphite only noted
  rank_description  text,
  mrds_dep_id       text,
  mrds_ref          text,
  mrds_ref_other    text,
  ref_1             text,
  ref_other         text,
  occurrence_id     integer REFERENCES core.occurrences(occurrence_id),
  link_method       text NOT NULL,
  move_km           numeric,
  old_status        text,                          -- status before this load raised it (for --undo)
  old_geom          geometry(Point, 4326),         -- location before --move (for --undo)
  coord_suspect     boolean NOT NULL DEFAULT false, -- USGS point not trusted (rows 272-278: coordinates shifted by two rows in the release file)
  created_by        varchar NOT NULL DEFAULT CURRENT_USER,
  created_date      timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX usgs_graphite_sites_occ_idx ON core.usgs_graphite_sites (occurrence_id);
COMMENT ON TABLE core.usgs_graphite_sites IS 'USGS U.S. graphite sites compilation (Zach, Lederer and Case, 2026, doi:10.5066/P15IUBV6), 516 sites, CC0. usgs_rank 1-5 per the release (1 = >1 Mt ore or >100 kt contained graphite).';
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
    c.execute("""UPDATE core.occurrences o SET status = s.old_status, modified_by = %s, modified_date = now()
                 FROM core.usgs_graphite_sites s WHERE s.occurrence_id = o.occurrence_id AND s.old_status IS NOT NULL""", (TAG + "_undo",))
    print("status restored", c.rowcount)
    c.execute("""UPDATE core.occurrences o SET geom = s.old_geom, modified_by = %s, modified_date = now()
                 FROM core.usgs_graphite_sites s WHERE s.occurrence_id = o.occurrence_id AND s.old_geom IS NOT NULL""", (TAG + "_undo",))
    print("locations restored", c.rowcount)
    c.execute("""UPDATE core.occurrences SET comments = regexp_replace(comments, ' \\| USGS graphite compilation 2026:[^|]*$', ''),
                 modified_by = %s, modified_date = now() WHERE comments LIKE %s AND created_by IS DISTINCT FROM %s""",
              (TAG + "_undo", "%| USGS graphite compilation 2026:%", TAG)); print("notes removed", c.rowcount)
    c.execute("SELECT to_regclass('core.usgs_graphite_links_removed')")
    if c.fetchone()[0]:
        c.execute("""INSERT INTO geochem.sample_occurrence_links (sample_id, occurrence_id, distance_m, is_nearest)
                     SELECT sample_id, occurrence_id, distance_m, is_nearest FROM core.usgs_graphite_links_removed ON CONFLICT DO NOTHING"""); print("links restored", c.rowcount)
        c.execute("DROP TABLE core.usgs_graphite_links_removed")
    c.execute("DROP TABLE IF EXISTS core.usgs_graphite_sites")
    c.execute("DELETE FROM core.external_ids WHERE created_by = %s", (TAG,)); print("external ids", c.rowcount)
    c.execute("DELETE FROM core.occurrence_commodities WHERE created_by = %s", (TAG,)); print("commodities", c.rowcount)
    for t in ("geochem.sample_occurrence_links", "core.occurrence_footprints", "core.occurrence_water_risk"):
        c.execute(f"DELETE FROM {t} x USING core.occurrences o WHERE o.occurrence_id = x.occurrence_id AND o.created_by = %s", (TAG,))
    c.execute("DELETE FROM core.occurrences WHERE created_by = %s", (TAG,)); print("occurrences", c.rowcount)
    c.execute("DELETE FROM core.data_sources WHERE source_system = %s", (SRC,))
    g.commit(); print("UNDONE"); sys.exit()

STOP = r"\b(mine|mines|deposit|deposits|project|prospect|property|claims?|district|area|zone|the|graphite|graphitic|occurrence|co|company|no|pit|quarry|and)\b"


def toks(s):
    s = unicodedata.normalize("NFKD", s or "").encode("ascii", "ignore").decode().lower()
    s = re.sub(r"[^a-z0-9 ]", " ", s)
    s = re.sub(STOP, " ", s)
    return s.split()


def same_site(a, b):
    ta, tb = toks(a), toks(b)
    if not ta or not tb: return False
    if ta == tb: return True
    da, db = {t for t in ta if re.search(r"\d", t)}, {t for t in tb if re.search(r"\d", t)}
    if (da or db) and da != db: return False          # numbered sites (Repository R-07968 vs R-07965, Lot 283) must match exactly
    ja, jb = "".join(ta), "".join(tb)
    if difflib.SequenceMatcher(None, ja, jb).ratio() >= 0.9: return True
    tm = lambda x, y: x == y or (len(x) > 3 and len(y) > 3 and difflib.SequenceMatcher(None, x, y).ratio() >= 0.85)
    left_a = [x for x in ta if not any(tm(x, y) for y in tb)]
    left_b = [y for y in tb if not any(tm(x, y) for x in ta)]
    if len(left_a) == len(ta) or len(left_b) == len(tb): return False
    return not (left_a and left_b)


def txt(s):
    s = (s or "").strip()
    return None if s.lower() in ("", "none") else s


def coms_of(s):
    out = []
    for t in re.split(r"[,;]", s or ""):
        t = t.strip().lower()
        if t in COM and COM[t] not in out: out.append(COM[t])
    return out


# weak name matches seen in the dry run of 7 Dec 2026 (different pit / quarry / deposit): always a new occurrence
SUSPECT = set(range(272, 279))   # USGS file rows whose coordinates are shifted by two rows (checked 8 Dec 2026)
NO_LINK = {"City Quarry", "Rock Graphite Mining and Manufacturing Mine", "Keene Mine", "Mt. Monadnock Mine"}
rows = list(csv.DictReader(open(CSV, encoding="utf-8-sig")))
assert len(rows) == 516, len(rows)
c.execute("SELECT to_regclass('core.usgs_graphite_sites')")
if c.fetchone()[0]:
    sys.exit("already loaded - run --undo first")
c.execute(DDL)
c.execute("CREATE TABLE core.usgs_graphite_links_removed (LIKE geochem.sample_occurrence_links)")
counts = collections.Counter(); stat = collections.Counter(); moves = []; examples = []; seen_occ = collections.Counter()
for i, r in enumerate(rows, 1):
    name = r["site_name"].strip()
    lat, lon = float(r["latitude"]), float(r["longitude"])
    deps = re.findall(r"dep_id=(\d+)", r["MRDS_ref1"]) + re.findall(r"dep_id=(\d+)", r["MRDS_refother"])
    link, method, km = None, "new_occurrence", None
    if deps:
        c.execute("""SELECT o.occurrence_id, o.name, ST_Distance(o.geog, ST_MakePoint(%s,%s)::geography)/1000, array_position(%s::text[], e.source_id)
                     FROM core.external_ids e JOIN core.occurrences o ON o.occurrence_id = e.entity_id
                     WHERE e.source_system = 'USGS_MRDS' AND e.entity_type = 'OCCURRENCE' AND e.source_id = ANY(%s) AND o.is_active
                     ORDER BY 4, 3 LIMIT 1""", (lon, lat, deps, deps))
        x = c.fetchone()
        if x: link, method, km = x[0], "mrds_id", x[2]
    if not link and name.lower() != "unknown" and name not in NO_LINK:
        names = [name] + [a.strip() for a in re.split(r"[,;]", r["alt_names"]) if a.strip() and a.strip().lower() != "none"]
        c.execute("""SELECT o.occurrence_id, o.name, ST_Distance(o.geog, ST_MakePoint(%s,%s)::geography)/1000 FROM core.occurrences o
                     WHERE o.is_active AND o.geog IS NOT NULL AND ST_DWithin(o.geog, ST_MakePoint(%s,%s)::geography, 5000)
                     ORDER BY o.geog <-> ST_MakePoint(%s,%s)::geography LIMIT 60""", (lon, lat, lon, lat, lon, lat))
        hit = [(x, n) for x in c.fetchall() for n in names if same_site(n, x[1])]
        if hit:
            (link, oname, km), via = hit[0]
            method = "name_nearby"
            examples.append((name, r["state"], "via " + via, "->", oname, round(km, 2)))
    past = r["past_producer"].strip().lower() == "yes"
    rank = int(r["rank"]) if r["rank"].strip().isdigit() else None
    prim = r["primary_commodity"].strip().lower()
    gtype = txt(r["graphite_type"])
    note = (f"USGS graphite compilation 2026: graphite type {gtype or 'unknown'}, USGS rank {rank} ({r['rank_descp'].strip()})"
            f"{', past graphite producer' if past else ''}; {URL}")
    old_status = old_geom = None
    if method == "new_occurrence":
        assert i not in SUSPECT, ("suspect row would become a new record", i, name)
        c.execute("""SELECT j.jurisdiction_id FROM core.country_boundaries b JOIN core.jurisdictions j ON j.level = 'COUNTRY' AND j.iso_code3 = b.iso_a3
                     ORDER BY b.geom <-> ST_SetSRID(ST_MakePoint(%s,%s),4326) LIMIT 1""", (lon, lat))
        jr = c.fetchone()
        com = " | ".join(x for x in [f"{name} ({r['county'].strip()} County, {r['state'].strip()}): graphite site from the USGS U.S. graphite sites compilation (2026), {URL}",
                                      note.replace("USGS graphite compilation 2026: ", ""),
                                      f"Geologic unit: {txt(r['geologic_unit'])}" if txt(r["geologic_unit"]) else "",
                                      f"Location basis (USGS): {r['location_comment'].strip()}", f"Load tag {TAG}"] if x)
        st = "PAST_PRODUCER" if past else "OCCURRENCE"
        c.execute("""INSERT INTO core.occurrences (name, is_deposit, jurisdiction_id, geom, status, mineralization_style, comments, is_active, created_by, created_date)
                     VALUES (%s,%s,%s,ST_SetSRID(ST_MakePoint(%s,%s),4326),%s,%s,%s,true,%s,now()) RETURNING occurrence_id""",
                  (name, rank in (1, 2), jr[0] if jr else None, lon, lat, st, (f"Graphite ({gtype})" if gtype else "Graphite")[:250], com, TAG))
        link = c.fetchone()[0]
        cl = coms_of(prim) if "graphite" not in prim else [GRAPHITE]
        if GRAPHITE not in cl: cl.append(GRAPHITE)
        cl += [x for x in coms_of(r["other_commodity"]) if x not in cl]
        for k, cid in enumerate(cl):
            c.execute("""INSERT INTO core.occurrence_commodities (occurrence_id, commodity_id, commodity_role, is_active, created_by, created_date)
                         VALUES (%s,%s,%s,true,%s,now())""", (link, cid, "PRIMARY" if k == 0 else "SECONDARY", TAG))
        stat["new_" + st] += 1
    else:
        seen_occ[link] += 1
        c.execute("SELECT status, geom FROM core.occurrences WHERE occurrence_id = %s", (link,))
        cur_status, cur_geom = c.fetchone()
        c.execute("SELECT 1 FROM core.occurrence_commodities WHERE occurrence_id = %s AND commodity_id = %s AND is_active", (link, GRAPHITE))
        if not c.fetchone():
            c.execute("SELECT 1 FROM core.occurrence_commodities WHERE occurrence_id = %s AND is_active AND commodity_role = 'PRIMARY'", (link,))
            role = "SECONDARY" if c.fetchone() else "PRIMARY"
            c.execute("""INSERT INTO core.occurrence_commodities (occurrence_id, commodity_id, commodity_role, is_active, created_by, created_date)
                         VALUES (%s,%s,%s,true,%s,now())""", (link, GRAPHITE, role, TAG))
            stat["graphite_added"] += 1
        if past and cur_status in ("UNKNOWN", "OCCURRENCE", "PROSPECT", None) and seen_occ[link] == 1:
            old_status = cur_status or "UNKNOWN"
            c.execute("UPDATE core.occurrences SET status = 'PAST_PRODUCER', modified_by = %s, modified_date = now() WHERE occurrence_id = %s", (TAG, link))
            stat["status_to_PAST_PRODUCER"] += 1
        if seen_occ[link] == 1:
            c.execute("""UPDATE core.occurrences SET comments = coalesce(comments, '') || ' | ' || %s, modified_by = %s, modified_date = now()
                         WHERE occurrence_id = %s""", (note, TAG, link))
        if method == "mrds_id" and km is not None and km > 0.25 and i not in SUSPECT:
            moves.append(km)
            if MOVE and seen_occ[link] == 1:
                old_geom = cur_geom
                c.execute("UPDATE core.occurrences SET geom = ST_SetSRID(ST_MakePoint(%s,%s),4326), modified_by = %s, modified_date = now() WHERE occurrence_id = %s",
                          (lon, lat, TAG, link))
                if km > 2:
                    c.execute("""WITH d AS (DELETE FROM geochem.sample_occurrence_links WHERE occurrence_id = %s RETURNING *)
                                 INSERT INTO core.usgs_graphite_links_removed SELECT * FROM d""", (link,))
                    stat["sample_links_removed"] += c.rowcount
    counts[method] += 1
    c.execute("""INSERT INTO core.usgs_graphite_sites (row_no, site_name, alt_names, state, county, lat, lon, geom, location_comment, past_producer,
                 primary_commodity, other_commodity, geologic_unit, graphite_type, usgs_rank, rank_description, mrds_dep_id, mrds_ref, mrds_ref_other,
                 ref_1, ref_other, occurrence_id, link_method, move_km, old_status, old_geom, coord_suspect, created_by)
                 VALUES (%s,%s,%s,%s,%s,%s,%s,ST_SetSRID(ST_MakePoint(%s,%s),4326),%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)""",
              (i, name, txt(r["alt_names"]), txt(r["state"]), txt(r["county"]), lat, lon, lon, lat, txt(r["location_comment"]), past,
               txt(r["primary_commodity"]), txt(r["other_commodity"]), txt(r["geologic_unit"]), gtype, rank, txt(r["rank_descp"]),
               deps[0] if deps else None, txt(r["MRDS_ref1"]), txt(r["MRDS_refother"]), txt(r["ref_1"]), txt(r["ref_other"]),
               link, method, round(km, 3) if km is not None else None, old_status, old_geom, i in SUSPECT, TAG))
    c.execute("""INSERT INTO core.external_ids (entity_type, entity_id, source_system, source_id, match_confidence, created_by)
                 VALUES ('OCCURRENCE',%s,%s,%s,%s,%s) ON CONFLICT DO NOTHING""",
              (link, SRC, f"{r['state'].strip()}|{name}|row {i}"[:250], {"mrds_id": "EXACT", "name_nearby": "MEDIUM", "new_occurrence": "SOURCE"}[method], TAG))

print("links", dict(counts)); print("changes", dict(stat))
print("records shared by >1 USGS site", sum(1 for v in seen_occ.values() if v > 1))
mv = sorted(moves)
print(f"MRDS-linked sites (not suspect) >0.25 km from our point: {len(mv)}" + (f" (median {mv[len(mv)//2]:.2f} km, max {mv[-1]:.1f} km, >2 km {sum(1 for m in mv if m > 2)})" if mv else "")
      + (" - MOVED" if MOVE else " - not moved (use --move)"))
c.execute("SELECT link_method, round(max(move_km),1), count(*) FILTER (WHERE move_km > 5) FROM core.usgs_graphite_sites GROUP BY 1"); print("max km / >5 km by method", c.fetchall())
for x in examples: print("   name_nearby:", x)
c.execute("""SELECT s.site_name, s.state, o.name, s.move_km, s.location_comment, round(o.lat::numeric,3), round(o.lon::numeric,3), s.lat, s.lon FROM core.usgs_graphite_sites s JOIN core.occurrences o USING (occurrence_id)
             WHERE s.link_method = 'mrds_id' AND s.move_km > 2 ORDER BY s.move_km DESC LIMIT 40""")
for x in c.fetchall(): print("   mrds far:", x)
c.execute("""INSERT INTO core.data_sources (source_system, publisher, dataset_name, licence, licence_url, attribution_required, attribution_text, is_loaded,
             licence_status, caveats, evidence_location, evidence_date)
             VALUES (%s, 'U.S. Geological Survey', 'U.S. graphite sites compilation (2026) - 516 graphite sites (core.usgs_graphite_sites)', 'CC0 1.0',
                     'https://creativecommons.org/publicdomain/zero/1.0/', false, %s, true, 'OK', %s,
                     'D:/CriticalMineralsDB/Documents/Licence_Evidence/USGS_US_GRAPHITE', '2026-12-07')""",
          (SRC, CREDIT, "Ranks are USGS assessment ranks, not resources; rank 5 = graphite only noted at a site mined for something else."))
if DRY:
    g.rollback(); print("DRY RUN - nothing written"); sys.exit()
c.execute("GRANT SELECT ON core.usgs_graphite_sites TO cm_app_readonly")
c.execute("COMMENT ON TABLE core.usgs_graphite_links_removed IS 'Sample links removed by load_usgs_graphite_20261207.py --move (occurrence moved >2 km); restored by --undo'")
g.commit(); print("loaded")
