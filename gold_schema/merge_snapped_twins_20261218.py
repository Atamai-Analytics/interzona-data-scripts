"""Merges the SNAPPED placeholder records into their twins (2026-12-18).

fix_placeholder_positions_20261218.py moved 301 records that sat on a country / state-province / Quebec City placeholder point to the
position of a record with the same name in the same country (its comment says "Moved to the position of occurrence N"). Those pairs are
two copies of one site. This script merges each copy into its twin the way load_ontario_omi.py merges MRDS copies:
  - references re-pointed to the twin: external ids (so a reload maps to the twin), facility capacity, ownership, ICMM / IAEA / USGS site
    tables, projects, resources, documents, facts, drill holes, samples, mineralogy, ages ... (a row the twin already has is dropped);
  - commodity rows the twin lacks are moved to it, the rest deactivated (the occurrences.commodities list follows by trigger);
  - derived per-point rows of the copy deleted (conflict proximity, geology map, water risk, footprints, facility clusters, conflict
    exposure sites, geology summary); rebuild conflict proximity / exposure and facility clusters / supersede afterwards;
  - the copy is deactivated with a MERGED note; the twin gets an "Also ..." note. If the copy came from the 2024 Minerals Yearbook
    (current) and says PRODUCER while the twin does not, the twin's status becomes PRODUCER.
EXCLUDE keeps 26 pairs apart (mine vs smelter/plant/refinery, separate sectors or neighbouring mines, a belt-scale twin, weak matches):
they stay SNAPPED as separate records.

Every change is logged in core.snapped_merge_log_20261218 (row images as jsonb); --undo restores from it and drops it.
Usage: python merge_snapped_twins_20261218.py --review | --dry | --test-undo | (no flag = apply) | --undo [--dry]
  --test-undo: applies, undoes and compares fingerprints of every touched row, all in one transaction that is rolled back.
"""
import sys, re, csv, json, time, collections, psycopg2
from pathlib import Path

REVIEW, DRY, UNDO, TESTUNDO = "--review" in sys.argv, "--dry" in sys.argv, "--undo" in sys.argv, "--test-undo" in sys.argv
TAG, FIXTAG = "merge_snapped_twins_20261218", "fix_placeholder_positions_20261218"
LOG = "core.snapped_merge_log_20261218"
HERE = Path(__file__).resolve().parent
ENV = {k.strip(): v.strip().strip('"').strip("'") for k, v in (l.split("=", 1) for l in (HERE.parent / ".env").read_text(encoding="utf-8").splitlines()
                                                                 if "=" in l and not l.startswith("#"))}
g = psycopg2.connect(host=ENV["LITHODAT_DB_HOST"], port=ENV["LITHODAT_DB_PORT"], dbname="interzona_cm", user=ENV["LITHODAT_DB_USER"],
                     password=ENV["LITHODAT_DB_PASSWORD"], keepalives=1, keepalives_idle=60, keepalives_interval=15, keepalives_count=4)
c = g.cursor(); c.execute("SET statement_timeout = 0")

# copies NOT merged (reviewed 18 Dec 2026)
EXCLUDE = {
    325217: "Codemin mine vs Codemin ferronickel smelter", 1244890: "Bachelor Lake mill vs mine", 446944: "Schumacher refinery vs Schumacher",
    1244863: "Valleyfield refinery vs Valleyfield Zn record", 1244882: "Horne smelter vs Horne mine", 1244859: "Deschambault smelter vs project",
    1227886: "quarry vs plant near Curico", 382303: "Theodore mine vs refinery", 382324: "Distomon bauxite mine vs refinery",
    1224063: "Redi plant vs Redi", 1224074: "plant in Sundargarh vs Rajgangpur", 322325: "Oued El Heimer mine vs plant",
    306197: "Leon mine vs El Leon quarry, no common commodity", 382118: "Porto Velho mine vs plant, no common commodity",
    375449: "Mutun central sector vs whole deposit", 375450: "Mutun south sector vs whole deposit", 375454: "Mutun north sector vs whole deposit",
    338722: "Tulare, no common commodity", 1244906: "Contrecoeur West plant vs single steel plant record",
    1244905: "Contrecoeur East plant vs single steel plant record", 1227831: "plant near Curico, no common commodity",
    322343: "Bafokeng North vs Bafokeng South mine", 339201: "East Geduld vs Geduld mine", 399571: "N. Klerksdorp vs Klerksdorp",
    322374: "Surda mine vs Singhbhum copper belt record", 391393: "Gloria I prospect vs Gloria mine",
}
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
    c.execute(f"DROP TABLE {LOG}")
    print("undone", dict(n), round(time.time() - t0), "s")


if UNDO:
    c.execute("SELECT to_regclass(%s)", (LOG,))
    if not c.fetchone()[0]: sys.exit("nothing to undo: " + LOG + " does not exist")
    undo()
    if DRY: g.rollback(); print("DRY RUN - rolled back")
    else: g.commit(); print("COMMITTED - now rerun the conflict and facility rebuilds")
    sys.exit()

# ---- pairs: every record the placeholder fix snapped, with the twin named in its note
c.execute("""SELECT o.occurrence_id, (regexp_match(o.comments, 'Moved to the position of occurrence (\\d+)'))[1]::int
             FROM core.occurrences o WHERE o.modified_by = %s AND o.is_active AND o.comments ~ 'Moved to the position of occurrence \\d+'
             ORDER BY 1""", (FIXTAG,))
pairs = c.fetchall()
c.execute("""SELECT occurrence_id, name, status, created_by, country_name, is_active, commodities FROM core.occurrences
             WHERE occurrence_id = ANY(%s)""", ([x for p in pairs for x in p],))
occ = {r[0]: r for r in c.fetchall()}
dups = {d for d, _ in pairs}
assert not [t for _, t in pairs if t in dups], "a twin is itself a copy"
assert all(occ[t][5] for _, t in pairs), "a twin is inactive"
merge = [(d, t) for d, t in pairs if d not in EXCLUDE]
assert len(set(EXCLUDE) - dups) == 0, ("EXCLUDE ids not found", set(EXCLUDE) - dups)


def is_myb(o): return o[3].startswith("migration_usgs_myb2024")


promote = sorted({t for d, t in merge if is_myb(occ[d]) and occ[d][2] == "PRODUCER" and occ[t][2] != "PRODUCER"})
print("snapped pairs", len(pairs), "| merge", len(merge), "| kept apart", len(pairs) - len(merge), "| twins", len({t for _, t in merge}),
      "| twins promoted to PRODUCER", len(promote))

if REVIEW:
    p = HERE / "snapped_merge_review_20261218.csv"
    with open(p, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f); w.writerow(["dup_id", "dup_name", "dup_source", "dup_status", "twin_id", "twin_name", "twin_source", "twin_status", "country", "action"])
        for d, t in pairs:
            a = "KEEP APART: " + EXCLUDE[d] if d in EXCLUDE else ("MERGE, twin -> PRODUCER" if t in promote else "MERGE")
            w.writerow([d, occ[d][1], occ[d][3], occ[d][2], t, occ[t][1], occ[t][3], occ[t][2], occ[d][4], a])
    print("review ->", p); sys.exit()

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
        if c.fetchone():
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
              (TAG, f"MERGED (18 Dec 2026) into occurrence {t} '{ot[1]}': the same site (this copy's point was a country or province placeholder).", d))
    note = f"Also record {d} '{od[1]}' from {src} (status {od[2] or 'n/a'}), merged here 18 Dec 2026."
    if t in promote and d == min(x for x, y in merge if y == t and is_myb(occ[x]) and occ[x][2] == "PRODUCER"):
        note += " Status set to PRODUCER from the 2024 Minerals Yearbook."
        c.execute("UPDATE core.occurrences SET status = 'PRODUCER' WHERE occurrence_id = %s", (t,)); n["twins promoted"] += 1
    c.execute("""UPDATE core.occurrences SET modified_by = %s, modified_date = now(), comments = coalesce(comments || ' | ', '') || %s
                 WHERE occurrence_id = %s""", (TAG, note, t))
    n["merged"] += 1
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
