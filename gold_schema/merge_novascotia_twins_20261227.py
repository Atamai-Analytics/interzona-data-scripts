"""Merges five duplicate records of four Nova Scotia sites (27 Dec 2026, trial asked for by the user).
East Kemptville tin mine: MRDS 403106 (222 km off, a province-centre style point, still 'Producer') and 487538 (18 km off) into 611467; status becomes PAST_PRODUCER (the provincial
register says Past Producer, MRDS gives first production in 1986); the suspended Avalon project stays on it as project 3279, unchanged.
Little Narrows gypsum: 611660 (NRCan project, area-centre point) into the surveyed 1425411; status DEVELOPMENT, as on the project.
Millet Brook uranium: 1275096 (IAEA, position read from a world map) into 1424493. Kaiser celestite mine: MRDS 324199 (4.6 km off) into the surveyed 1425416.
Lake Ainslie (401273 and 1425742) is NOT merged: both describe a district of several veins, spread over 14 km.
Same method, log and undo as merge_snapped_twins_20261218.py.
Usage: python -X utf8 merge_novascotia_twins_20261227.py --dry | --test-undo | (no flag = apply) | --undo [--dry]
"""
import sys, re, csv, json, time, collections, psycopg2
from pathlib import Path

DRY, UNDO, TESTUNDO = "--dry" in sys.argv, "--undo" in sys.argv, "--test-undo" in sys.argv
TAG = "merge_novascotia_twins_20261227"
LOG = "core.novascotia_merge_log_20261227"
HERE = Path(__file__).resolve().parent
ENV = {k.strip(): v.strip().strip('"').strip("'") for k, v in (l.split("=", 1) for l in (HERE.parent / ".env").read_text(encoding="utf-8").splitlines()
                                                                 if "=" in l and not l.startswith("#"))}
g = psycopg2.connect(host=ENV["LITHODAT_DB_HOST"], port=ENV["LITHODAT_DB_PORT"], dbname="interzona_cm", user=ENV["LITHODAT_DB_USER"],
                     password=ENV["LITHODAT_DB_PASSWORD"], keepalives=1, keepalives_idle=60, keepalives_interval=15, keepalives_count=4)
c = g.cursor(); c.execute("SET statement_timeout = 0")

DROP_COMMODITIES = set()
STATUS = {611467: "PAST_PRODUCER", 1425411: "DEVELOPMENT"}
# tables whose occurrence_id follows the copy to the twin: (table, primary key)
REPOINT = [("core.facility_capacity", "facility_capacity_id"), ("core.occurrence_ownership", "ownership_id"), ("core.icmm_facilities", "icmm_id"),
           ("core.iaea_uranium_deposits", "udepo_id"), ("core.mine_production_sites", "site_id"), ("core.usgs_porphyry_deposits", "row_no"),
           ("core.usgs_graphite_sites", "row_no"), ("core.site_output_estimates", "estimate_id"), ("core.projects", "project_id"),
           ("core.resource_estimates", "resource_estimate_id"), ("docs.documents", "document_id"), ("docs.extracted_facts", "extracted_fact_id"),
           ("drilling.drillholes", "drillhole_id"), ("geochem.samples", "sample_id"), ("geochem.sample_chemistry_wide", "sample_id"),
           ("geochem.occurrence_mineralogy", "occurrence_mineralogy_id"), ("geochem.occurrence_endowment", "occurrence_endowment_id"),
           ("geochem.age_measured", "age_measured_id"), ("geochem.age_stratigraphic", "age_stratigraphic_id"),
           ("geochem.lithology_observations", "lithology_observation_id"), ("geochem.sampling_lines", "sampling_line_id")]
# per-point rows of the copy, deleted (rebuilt for the twin by the usual builders)
DERIVED = ["core.conflict_proximity", "core.occurrence_geology_map", "core.occurrence_water_risk", "core.occurrence_footprints",
           "core.facility_site_clusters", "markets.mineral_conflict_exposure_sites", "core.geology_summary", "geochem.sample_occurrence_links"]
# must hold no row of a copy (no simple key to re-point by); checked, never changed
MUST_BE_EMPTY = ["docs.document_chunks", "geochem.sample_deposit_context:matched_occurrence_id"]


def logrow(dup, tbl, action, payload):
    c.execute(f"INSERT INTO {LOG} (dup_id, tbl, action, payload) VALUES (%s, %s, %s, %s)", (dup, tbl, action, json.dumps(payload, default=str)))


def undo():
    t0 = time.time(); n = collections.Counter()
    c.execute(f"SELECT id, tbl, action, payload FROM {LOG} ORDER BY id DESC")
    for _id, tbl, action, p in c.fetchall():
        if action == "repoint":
            col = "entity_id" if tbl == "core.external_ids" else "occurrence_id"
            c.execute(f"UPDATE {tbl} SET {col} = %s WHERE {p['pk']} = %s", (p["old"], p["pkv"]))
        elif action == "commodity_deactivated":
            c.execute("UPDATE core.occurrence_commodities SET is_active = true WHERE occurrence_commodity_id = %s", (p["pkv"],))
        elif action in ("dropped", "deleted"):
            # rowtext = the row's exact text image (geometry, timestamps etc. round-trip unchanged); identity keys kept as they were
            c.execute(f"INSERT INTO {tbl} OVERRIDING SYSTEM VALUE SELECT (%s::{tbl}).* ON CONFLICT DO NOTHING", (p["rowtext"],))
        elif action == "occurrence":
            c.execute("""UPDATE core.occurrences SET is_active = %s, status = %s, comments = %s, modified_by = %s, modified_date = %s
                         WHERE occurrence_id = %s""", (p["is_active"], p["status"], p["comments"], p["modified_by"], p["modified_date"], p["occurrence_id"]))
        n[action] += 1
    # core.refresh_occurrence_commodities only refreshes the record a commodity row moves TO, so the twins a moved row left still list it:
    # recompute the cached list (same expression as the trigger) for every copy and twin in the log
    c.execute(f"""UPDATE core.occurrences o SET commodities = COALESCE((
                      SELECT array_agg(DISTINCT cm.commodity_name ORDER BY cm.commodity_name) FROM core.occurrence_commodities oc
                      JOIN core.commodities cm ON cm.commodity_id = oc.commodity_id WHERE oc.occurrence_id = o.occurrence_id AND oc.is_active), '{{}}')
                  WHERE o.occurrence_id IN (SELECT (payload->>'occurrence_id')::int FROM {LOG} WHERE action = 'occurrence')""")
    for tbl in ("core.occurrence_geology_map", "core.occurrence_water_risk"): c.execute(f"DELETE FROM {tbl} WHERE occurrence_id = ANY(%s)", ([1425411, 1424493, 1425416],))
    c.execute(f"DROP TABLE {LOG}")
    print("undone", dict(n), round(time.time() - t0), "s")


if UNDO:
    c.execute("SELECT to_regclass(%s)", (LOG,))
    if not c.fetchone()[0]: sys.exit("nothing to undo: " + LOG + " does not exist")
    undo()
    if DRY: g.rollback(); print("DRY RUN - rolled back")
    else: g.commit(); print("COMMITTED - now rerun the conflict and facility rebuilds")
    sys.exit()

merge = [(403106, 611467), (487538, 611467), (611660, 1425411), (1275096, 1424493), (324199, 1425416)]
c.execute("""SELECT occurrence_id, name, status, created_by, country_name, is_active, commodities FROM core.occurrences WHERE occurrence_id = ANY(%s)""", (sorted({x for p in merge for x in p}),))
occ = {r[0]: r for r in c.fetchall()}
assert len(occ) == 9 and all(r[5] and r[4] == "Canada" for r in occ.values()), occ
promote, is_myb = set(), lambda r: False

c.execute("SELECT to_regclass(%s)", (LOG,))
if c.fetchone()[0]: sys.exit(LOG + " exists: already applied (run --undo first)")
for spec in MUST_BE_EMPTY:
    tbl, col = (spec.split(":") + ["occurrence_id"])[:2]
    c.execute(f"SELECT count(*) FROM {tbl} WHERE {col} = ANY(%s)", ([d for d, _ in merge],))
    assert c.fetchone()[0] == 0, f"{tbl} holds rows of a copy - extend the script first"

# one query per table: which copies have rows there (the per-pair loop then touches only those tables)
t0 = time.time(); mdups = [d for d, _ in merge]; hits = collections.defaultdict(set)
for tbl in [t for t, _ in REPOINT] + DERIVED:
    c.execute(f"SELECT DISTINCT occurrence_id FROM {tbl} WHERE occurrence_id = ANY(%s)", (mdups,))
    for (d,) in c.fetchall(): hits[tbl].add(d)
print("tables holding copies:", {k: len(v) for k, v in hits.items()}, round(time.time() - t0), "s")

FP_TABLES = ["core.occurrences", "core.occurrence_commodities"] + sorted(hits)


def fingerprint():
    """md5 per table over every row of a copy or twin (plus the copies' external ids)."""
    ids = sorted({x for p in merge for x in p}); out = {}
    for tbl in FP_TABLES:
        c.execute(f"SELECT md5(string_agg(x::text, '|' ORDER BY x::text)), count(*) FROM {tbl} x WHERE occurrence_id = ANY(%s)", (ids,))
        out[tbl] = c.fetchone()
    c.execute("""SELECT md5(string_agg(x::text, '|' ORDER BY x::text)), count(*) FROM core.external_ids x
                 WHERE entity_type = 'OCCURRENCE' AND entity_id = ANY(%s)""", (ids,))
    out["core.external_ids"] = c.fetchone()
    return out


def occ_rows():
    c.execute("SELECT occurrence_id, to_jsonb(x) FROM core.occurrences x WHERE occurrence_id = ANY(%s)", (sorted({x for p in merge for x in p}),))
    return dict(c.fetchall())


if TESTUNDO: fp0 = fingerprint(); occ0 = occ_rows()
t0 = time.time()
c.execute(f"""CREATE TABLE {LOG} (id serial PRIMARY KEY, dup_id integer NOT NULL, tbl text NOT NULL, action text NOT NULL, payload jsonb NOT NULL,
              created_date timestamptz DEFAULT now())""")
n = collections.Counter()
for d, t in merge:
    for oid in (d, t):
        c.execute("""SELECT occurrence_id, is_active, status, comments, modified_by, modified_date FROM core.occurrences WHERE occurrence_id = %s""", (oid,))
        r = c.fetchone()
        logrow(d, "core.occurrences", "occurrence", dict(zip(["occurrence_id", "is_active", "status", "comments", "modified_by", "modified_date"], r)))
    # external ids
    c.execute("SELECT external_id_id FROM core.external_ids WHERE entity_type = 'OCCURRENCE' AND entity_id = %s", (d,))
    for (pkv,) in c.fetchall():
        c.execute("UPDATE core.external_ids SET entity_id = %s WHERE external_id_id = %s", (t, pkv))
        logrow(d, "core.external_ids", "repoint", {"pk": "external_id_id", "pkv": pkv, "old": d}); n["external_ids"] += 1
    # commodities: move what the twin lacks, deactivate the rest
    c.execute("""SELECT occurrence_commodity_id, commodity_id, is_active FROM core.occurrence_commodities WHERE occurrence_id = %s""", (d,))
    for pkv, cid, act in c.fetchall():
        c.execute("SELECT 1 FROM core.occurrence_commodities WHERE occurrence_id = %s AND commodity_id = %s", (t, cid))
        if c.fetchone() or (d, cid) in DROP_COMMODITIES:
            if act:
                c.execute("UPDATE core.occurrence_commodities SET is_active = false WHERE occurrence_commodity_id = %s", (pkv,))
                logrow(d, "core.occurrence_commodities", "commodity_deactivated", {"pkv": pkv}); n["commodities deactivated"] += 1
        else:
            c.execute("UPDATE core.occurrence_commodities SET occurrence_id = %s WHERE occurrence_commodity_id = %s", (t, pkv))
            logrow(d, "core.occurrence_commodities", "repoint", {"pk": "occurrence_commodity_id", "pkv": pkv, "old": d}); n["commodities moved"] += 1
    # references
    for tbl, pk in REPOINT:
        if d not in hits[tbl]: continue
        c.execute(f"SELECT {pk} FROM {tbl} WHERE occurrence_id = %s", (d,))
        for (pkv,) in c.fetchall():
            c.execute("SAVEPOINT rp")
            try:
                c.execute(f"UPDATE {tbl} SET occurrence_id = %s WHERE {pk} = %s", (t, pkv))
                c.execute("RELEASE SAVEPOINT rp")
                logrow(d, tbl, "repoint", {"pk": pk, "pkv": pkv, "old": d}); n[tbl] += 1
            except psycopg2.errors.UniqueViolation:     # the twin already has this row (e.g. the same owner): keep one
                c.execute("ROLLBACK TO SAVEPOINT rp")
                c.execute(f"SELECT row_to_json(x), x::text FROM {tbl} x WHERE {pk} = %s", (pkv,)); r = c.fetchone()
                logrow(d, tbl, "dropped", {"row": r[0], "rowtext": r[1]})
                c.execute(f"DELETE FROM {tbl} WHERE {pk} = %s", (pkv,)); n[tbl + " dropped (twin has it)"] += 1
    # derived per-point rows
    for tbl in DERIVED:
        if d not in hits[tbl]: continue
        c.execute(f"DELETE FROM {tbl} x WHERE occurrence_id = %s RETURNING row_to_json(x), x::text", (d,))
        for row, rowtext in c.fetchall():
            logrow(d, tbl, "deleted", {"row": row, "rowtext": rowtext}); n[tbl + " deleted"] += 1
    # the two records
    od, ot = occ[d], occ[t]
    src = od[3].replace("migration_", "")
    c.execute("""UPDATE core.occurrences SET is_active = false, modified_by = %s, modified_date = now(),
                 comments = coalesce(comments || ' | ', '') || %s WHERE occurrence_id = %s""",
              (TAG, f"MERGED (27 Dec 2026) into occurrence {t} '{ot[1]}': the same site.", d))
    note = f"Also record {d} '{od[1]}' from {src} (status {od[2] or 'n/a'}), merged here 27 Dec 2026."
    if t in promote and d == min(x for x, y in merge if y == t and is_myb(occ[x]) and occ[x][2] == "PRODUCER"):
        note += " Status set to PRODUCER from the 2024 Minerals Yearbook."
        c.execute("UPDATE core.occurrences SET status = 'PRODUCER' WHERE occurrence_id = %s", (t,)); n["twins promoted"] += 1
    c.execute("""UPDATE core.occurrences SET modified_by = %s, modified_date = now(), comments = coalesce(comments || ' | ', '') || %s
                 WHERE occurrence_id = %s""", (TAG, note, t))
    if t in STATUS and ot[2] != STATUS[t]:
        c.execute("UPDATE core.occurrences SET status = %s, comments = comments || %s WHERE occurrence_id = %s AND status <> %s",
                  (STATUS[t], f" Status changed from {ot[2]} to {STATUS[t]}.", t, STATUS[t])); n["status changed"] += c.rowcount
    n["merged"] += 1
# the surveyed sites kept had no water-risk or geology row of their own; the copies' rows were deleted above
KEEP = [1425411, 1424493, 1425416]
FILL = """INSERT INTO core.occurrence_geology_map (occurrence_id, unit_id, polygon_id) SELECT DISTINCT ON (o.occurrence_id) o.occurrence_id, p.unit_id, p.polygon_id
 FROM core.occurrences o JOIN core.geology_map_polygons p ON ST_Intersects(p.geom, o.geom) WHERE o.occurrence_id = ANY(%(k)s) ORDER BY o.occurrence_id, ST_Area(p.geom) ON CONFLICT DO NOTHING;
INSERT INTO core.occurrence_water_risk (occurrence_id, string_id, pfaf_id) SELECT DISTINCT ON (o.occurrence_id) o.occurrence_id, u.string_id, u.pfaf_id
 FROM core.occurrences o JOIN core.water_risk_units u ON ST_Intersects(u.geom, o.geom) WHERE o.occurrence_id = ANY(%(k)s) ORDER BY o.occurrence_id, u.area_km2 ON CONFLICT DO NOTHING"""
c.execute(FILL, {"k": KEEP})
c.execute(f"GRANT SELECT ON {LOG} TO cm_app_readonly")
for k, v in n.items(): print(f"  {k}: {v}")
print(round(time.time() - t0), "s")
if TESTUNDO:
    undo(); fp1 = fingerprint()
    bad = {k: (fp0[k], fp1[k]) for k in fp0 if fp0[k] != fp1[k]}
    if "core.occurrences" in bad:
        occ1 = occ_rows(); diff = collections.Counter(); ex = {}
        for i, r in occ0.items():
            for k in r:
                if r[k] != occ1[i].get(k): diff[k] += 1; ex.setdefault(k, (i, r[k], occ1[i].get(k)))
        print("core.occurrences columns that differ after undo:", dict(diff)); [print("  e.g.", k, v) for k, v in ex.items()]
    g.rollback(); print("UNDO TEST:", "OK - every touched table back to its fingerprint" if not bad else f"FAILED {bad}", "| rolled back")
elif DRY: g.rollback(); print("DRY RUN - rolled back")
else:
    g.commit()
    print("COMMITTED - now run: load_ucdp_ged_20261214.py --derive, build_conflict_exposure.py, build_facility_clusters.py, build_facility_supersede.py")
