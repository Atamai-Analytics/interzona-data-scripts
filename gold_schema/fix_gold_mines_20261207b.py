"""Follow-up to fix_gold_mines_20261207.py: the 12 Swedish USGS MRDS mine records still sitting on the placeholder point (62.7886, 16.7428)
after step 5 there (no single same-name SGU record). Matched by hand to the SGU (or better-located MRDS) record of the same mine; the
placeholder rows are merged into it, and their 9 sample links each (artefacts of the placeholder point) are removed, not moved.
Hebbersfors (Au) has no matching record (SGU Häbbersfors is a limestone/quartz quarry), so it is deactivated with a note.

Usage: python fix_gold_mines_20261207b.py --dry | (no flag = apply) | --undo
Writes gold_fix_20261207b_backup.json (for --undo) and gold_fix_20261207b_log.csv.
"""
import os, sys, csv, json, re, unicodedata, collections, datetime, psycopg2

TAG = "gold_fix_20261207b"
HERE = os.path.dirname(os.path.abspath(__file__))
BACKUP = os.path.join(HERE, TAG + "_backup.json")
LOG = os.path.join(HERE, TAG + "_log.csv")
DRY, UNDO = "--dry" in sys.argv, "--undo" in sys.argv
ENV = {}
for l in open(os.path.join(HERE, "..", ".env"), encoding="utf-8"):
    l = l.strip()
    if l and not l.startswith("#") and "=" in l:
        k, v = l.split("=", 1); ENV[k.strip()] = v.strip().strip('"').strip("'")
g = psycopg2.connect(host=ENV["LITHODAT_DB_HOST"], port=ENV["LITHODAT_DB_PORT"], dbname="interzona_cm", user=ENV["LITHODAT_DB_USER"],
                     password=ENV["LITHODAT_DB_PASSWORD"])
c = g.cursor()


def log(*a):
    print(datetime.datetime.now().strftime("%H:%M:%S"), *a, flush=True)


REPOINT = [("core.projects", "project_id"), ("core.resource_estimates", "resource_estimate_id"), ("docs.documents", "document_id"),
           ("geochem.samples", "sample_id"), ("core.occurrence_ownership", "ownership_id"), ("geochem.occurrence_mineralogy", "occurrence_mineralogy_id"),
           ("geochem.occurrence_endowment", "occurrence_endowment_id"), ("docs.document_chunks", "chunk_id")]
AU, AG, CU = 1116, 1115, 1106
TURKEY, SPAIN = 982, 826
INFO = "Europe + Turkiye top-15 gold mines infographic (Dec 2026, library doc 657)"

if UNDO:
    mb = json.load(open(BACKUP, encoding="utf-8"))
    for new, sids in mb["links_added"].items():
        c.execute("DELETE FROM geochem.sample_occurrence_links WHERE occurrence_id = %s AND sample_id = ANY(%s)", (int(new), sids))
    for s, o, d, n in mb["links_removed"]:
        c.execute("INSERT INTO geochem.sample_occurrence_links (sample_id, occurrence_id, distance_m, is_nearest) VALUES (%s,%s,%s,%s) ON CONFLICT DO NOTHING",
                  (s, o, d, n))
    for tbl, pk, pkv, old in mb["repointed"]:
        if tbl == "core.external_ids":
            c.execute("UPDATE core.external_ids SET entity_id = %s WHERE external_id_id = %s", (old, pkv))
        else:
            c.execute(f"UPDATE {tbl} SET occurrence_id = %s WHERE {pk} = %s", (old, pkv))
    for tbl, row in mb["dropped"]:
        c.execute(f"INSERT INTO {tbl} SELECT * FROM json_populate_record(null::{tbl}, %s::json)", (json.dumps(row),))
    for oid, st, com in mb["before"]:
        c.execute("UPDATE core.occurrences SET status = %s, comments = %s, modified_by = %s, modified_date = now() WHERE occurrence_id = %s",
                  (st, com, TAG + "_undo", oid))
    c.execute("UPDATE core.occurrences SET is_active = true, modified_by = %s, modified_date = now() WHERE occurrence_id = ANY(%s)",
              (TAG + "_undo", mb["deactivated"]))
    c.execute("DELETE FROM core.occurrence_commodities WHERE created_by = %s", (TAG,)); log("commodities deleted", c.rowcount)
    c.execute("DELETE FROM core.external_ids WHERE created_by = %s", (TAG,)); log("external ids deleted", c.rowcount)
    c.execute("DELETE FROM core.occurrences WHERE created_by = %s", (TAG,)); log("occurrences deleted", c.rowcount)
    g.commit(); log("UNDONE"); sys.exit()

mb = {"links_added": collections.defaultdict(list), "links_removed": [], "repointed": [], "dropped": [], "deactivated": [], "before": []}
logrows = []


def remember(oid):
    if any(b[0] == oid for b in mb["before"]): return
    c.execute("SELECT status, comments FROM core.occurrences WHERE occurrence_id = %s", (oid,))
    st, com = c.fetchone(); mb["before"].append([oid, st, com])


def note(oid, text):
    remember(oid)
    c.execute("UPDATE core.occurrences SET comments = coalesce(comments || ' | ', '') || %s, modified_by = %s, modified_date = now() WHERE occurrence_id = %s",
              (text, TAG, oid))


def add_commodity(oid, cid, role="SECONDARY"):
    c.execute("SELECT 1 FROM core.occurrence_commodities WHERE occurrence_id = %s AND commodity_id = %s AND is_active", (oid, cid))
    if c.fetchone(): return 0
    c.execute("INSERT INTO core.occurrence_commodities (occurrence_id, commodity_id, commodity_role, is_active, created_by, created_date) VALUES (%s,%s,%s,true,%s,now())",
              (oid, cid, role, TAG))
    return 1


def merge(old, new, why, move_links=True):
    c.execute("SELECT name, is_active FROM core.occurrences WHERE occurrence_id = %s", (old,)); oname, act = c.fetchone()
    c.execute("SELECT name FROM core.occurrences WHERE occurrence_id = %s", (new,)); nname = c.fetchone()[0]
    if not act: log("  skip, already inactive", old, oname); return
    c.execute("SELECT sample_id, occurrence_id, distance_m, is_nearest FROM geochem.sample_occurrence_links WHERE occurrence_id = %s", (old,))
    lk = c.fetchall(); moved = 0
    if lk:
        if move_links:
            c.execute("""INSERT INTO geochem.sample_occurrence_links (sample_id, occurrence_id, distance_m, is_nearest)
                         SELECT sample_id, %s, distance_m, is_nearest FROM geochem.sample_occurrence_links WHERE occurrence_id = %s
                         ON CONFLICT DO NOTHING RETURNING sample_id""", (new, old))
            added = [x[0] for x in c.fetchall()]; mb["links_added"][new] += added; moved = len(added)
        mb["links_removed"] += [[x[0], x[1], None if x[2] is None else float(x[2]), x[3]] for x in lk]
        c.execute("DELETE FROM geochem.sample_occurrence_links WHERE occurrence_id = %s", (old,))
    nref = 0
    for tbl, pk in REPOINT:
        c.execute(f"SELECT {pk} FROM {tbl} WHERE occurrence_id = %s", (old,))
        for (pkv,) in c.fetchall():
            c.execute("SAVEPOINT rp")
            try:
                c.execute(f"UPDATE {tbl} SET occurrence_id = %s WHERE {pk} = %s", (new, pkv))
                c.execute("RELEASE SAVEPOINT rp"); mb["repointed"].append([tbl, pk, pkv, old]); nref += 1
            except psycopg2.errors.UniqueViolation:
                c.execute("ROLLBACK TO SAVEPOINT rp")
                c.execute(f"SELECT row_to_json(t) FROM {tbl} t WHERE {pk} = %s", (pkv,)); mb["dropped"].append([tbl, c.fetchone()[0]])
                c.execute(f"DELETE FROM {tbl} WHERE {pk} = %s", (pkv,))
    c.execute("SELECT external_id_id FROM core.external_ids WHERE entity_type = 'OCCURRENCE' AND entity_id = %s", (old,))
    for (pkv,) in c.fetchall():
        c.execute("UPDATE core.external_ids SET entity_id = %s WHERE external_id_id = %s", (new, pkv)); mb["repointed"].append(["core.external_ids", "external_id_id", pkv, old]); nref += 1
    c.execute("SELECT commodity_id FROM core.occurrence_commodities WHERE occurrence_id = %s AND is_active", (old,))
    ncom = sum(add_commodity(new, cid) for (cid,) in c.fetchall())
    remember(old)
    c.execute("UPDATE core.occurrences SET is_active = false, comments = coalesce(comments || ' | ', '') || %s, modified_by = %s, modified_date = now() WHERE occurrence_id = %s",
              (f"Merged into occurrence {new} ({nname}) on 2026-12-07: {why}", TAG, old))
    mb["deactivated"].append(old)
    logrows.append(("merge", old, oname, new, nname, len(lk), moved, nref, ncom, why))
    log(f"  merge {old} {oname!r} -> {new} {nname!r}: links {len(lk)} (moved {moved}), refs {nref}, commodities +{ncom}")


WHY = "MRDS placeholder point (62.7886, 16.7428); {}; sample links were artefacts of that point"
MAP = [(382382, 637059, "SGU Dannemorafältet is the Dannemora iron field"),
       (382383, 646276, "SGU Grängesberg mining district"),
       (382384, 528928, "MRDS Svappavaara record at the mine"),
       (382385, 637061, "SGU Yxsjöbergsfältet (W-Cu)"),
       (382386, 635637, "SGU Hornträskviken mellersta, the mined Hornträsk deposit"),
       (382390, 635886, "SGU Udden, Skellefte district (Cu-Zn)"),
       (382391, 640069, "SGU Garpenberg norra"),
       (382392, 640056, "SGU Garpenbergsgruvan"),
       (382393, 637438, "SGU Saxberget (Cu-Pb-Zn-Ag)"),
       (403133, 638187, "SGU Falu gruva"),
       (403136, 640901, "SGU Knallagruvan, Zinkgruvan area (Pb-Zn-Ag)")]
log("Swedish placeholder rows, hand-matched")
for old, new, w in MAP:
    merge(old, new, WHY.format(w), move_links=False)

log("Hebbersfors")
OLD = 382377
c.execute("SELECT name, is_active FROM core.occurrences WHERE occurrence_id = %s", (OLD,)); oname, act = c.fetchone()
refs = 0
for tbl, pk in REPOINT:
    c.execute(f"SELECT count(*) FROM {tbl} WHERE occurrence_id = %s", (OLD,)); refs += c.fetchone()[0]
# (its MRDS external id stays on the deactivated row)
if act and refs == 0:
    c.execute("SELECT sample_id, occurrence_id, distance_m, is_nearest FROM geochem.sample_occurrence_links WHERE occurrence_id = %s", (OLD,))
    lk = c.fetchall(); mb["links_removed"] += [[x[0], x[1], None if x[2] is None else float(x[2]), x[3]] for x in lk]
    c.execute("DELETE FROM geochem.sample_occurrence_links WHERE occurrence_id = %s", (OLD,))
    remember(OLD)
    w = ("Deactivated on 2026-12-07: MRDS placeholder point (62.7886, 16.7428), real location unknown; no matching gold record "
         "(SGU Häbbersfors, Västerbotten, is a limestone/quartz quarry); sample links were artefacts of that point")
    c.execute("UPDATE core.occurrences SET is_active = false, comments = coalesce(comments || ' | ', '') || %s, modified_by = %s, modified_date = now() WHERE occurrence_id = %s",
              (w, TAG, OLD))
    mb["deactivated"].append(OLD); logrows.append(("deactivate", OLD, oname, "", "", len(lk), 0, 0, 0, w)); log("  deactivated", OLD, "links", len(lk))
else:
    log("  left as is: active", act, "refs", refs)

c.execute("""SELECT count(*) FROM core.occurrences WHERE is_active AND round(ST_Y(geom)::numeric,4) = 62.7886 AND round(ST_X(geom)::numeric,4) = 16.7428""")
left = c.fetchone()[0]
log("SUMMARY: merged/deactivated", len(mb["deactivated"]), "| links removed", len(mb["links_removed"]), "| refs repointed", len(mb["repointed"]),
    "| dropped", len(mb["dropped"]), "| active rows left at placeholder point", left)
with open(LOG, "w", newline="", encoding="utf-8") as f:
    w = csv.writer(f); w.writerow(["action", "occurrence_id", "name", "into_id", "into_name", "links", "links_moved", "refs", "commodities_added", "why"])
    w.writerows(logrows)
if DRY:
    g.rollback(); log("DRY RUN - rolled back")
else:
    json.dump({**mb, "links_added": {str(k): v for k, v in mb["links_added"].items()}}, open(BACKUP, "w", encoding="utf-8"), default=str)
    g.commit(); log("COMMITTED; backup", BACKUP)
