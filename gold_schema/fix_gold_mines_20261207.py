"""Fix Europe + Turkiye gold-mine records found wrong or missing when checking the "Europe's Top 15 Gold Mines" infographic (library doc 657).

1. Add 3 missing producing mines (coordinates: Wikidata / OpenStreetMap, see comments on each record).
2. Status fixes: Ada Tepe -> PAST_PRODUCER (mining ended April 2026, plant stopped July 2026, DPM); Oksut, Efemcukuru, Kittila (ICMM rows) -> PRODUCER.
3. Skouries: add Au (copper-gold project).
4. Merge duplicates into the record with the right location (sample links, references, external ids, missing commodities moved; old row deactivated).
5. The 21 old USGS MRDS Swedish mine records that all sit on one placeholder point (62.7886, 16.7428): merged into the SGU record of the same
   name where one exists; their 9 sample links each are artefacts of the placeholder point and are removed, not moved. Rows with no SGU match are
   only listed for review.

Usage: python fix_gold_mines_20261207.py --dry | (no flag = apply) | --undo
Writes gold_fix_20261207_backup.json (everything changed, for --undo) and gold_fix_20261207_log.csv.
"""
import os, sys, csv, json, re, unicodedata, collections, datetime, psycopg2

TAG = "gold_fix_20261207"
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


# 1. missing producing mines
NEW = [("Ovacik Gold Mine", TURKEY, 39.0782, 27.0727, [AU, AG],
        "Producing gold-silver mine (Turk Altin / Koza group), Ovacik, Bergama, Izmir; processing hub for Cukuralan and other regional ores. "
        "2026 forecast about 116,000 oz Au together with Cukuralan (" + INFO + "). Location: OpenStreetMap 'Ovacik Altin Madeni' industrial area "
        "(39.0782, 27.0727), approximate."),
       ("Cukuralan Gold Mine", TURKEY, 39.2097, 26.9719, [AU, AG],
        "Producing gold mine (Turk Altin / Koza group) between Ayvalik and Dikili, Izmir; open pit and underground since 2011; ore trucked to Ovacik for "
        "processing. Output reported together with Ovacik (" + INFO + "). Location: Wikidata Q23755156."),
       ("El Valle-Boinas-Carles Gold Mine", SPAIN, 43.2817, -6.2989, [AU, CU, AG],
        "Producing gold-copper mine (Orvana Minerals / OroValle), Rio Narcea Gold Belt, Belmonte de Miranda, Asturias. 2026 forecast about 39,000 oz Au "
        "(2025 about 31,000 oz; reserves about 0.2 Moz) (" + INFO + "). Location: OpenStreetMap 'Mina de Bueinas' quarry (43.2817, -6.2989), approximate.")]
log("1. new mines")
for name, jur, la, lo, coms, com in NEW:
    c.execute("SELECT occurrence_id FROM core.occurrences WHERE created_by = %s AND name = %s", (TAG, name))
    if c.fetchone(): log("  exists", name); continue
    c.execute("""INSERT INTO core.occurrences (name, is_deposit, jurisdiction_id, geom, status, comments, is_active, created_by, created_date)
                 VALUES (%s, true, %s, ST_SetSRID(ST_MakePoint(%s,%s),4326), 'PRODUCER', %s, true, %s, now()) RETURNING occurrence_id""",
              (name, jur, lo, la, com, TAG))
    oid = c.fetchone()[0]
    for k, cid in enumerate(coms): add_commodity(oid, cid, "PRIMARY" if k == 0 else "SECONDARY")
    if name.startswith("Cukuralan"):
        c.execute("INSERT INTO core.external_ids (entity_type, entity_id, source_system, source_id, match_confidence, created_by) VALUES ('OCCURRENCE',%s,'WIKIDATA','Q23755156','EXACT',%s)",
                  (oid, TAG))
    logrows.append(("new", oid, name, "", "", 0, 0, 0, len(coms), "missing producing mine"))
    log("  new", oid, name)

# 2. status fixes
log("2. status")
for oid, st, why in [(1244828, "PAST_PRODUCER", "Ada Tepe: final blast mid-April 2026, processing ended 15 July 2026; closure and rehabilitation (DPM Metals)"),
                     (1244817, "PAST_PRODUCER", "Ada Tepe: mining ended 2026 (DPM Metals)"),
                     (1276156, "PRODUCER", "Oksut: producing (Centerra Gold), 2026 forecast about 134,000 oz (" + INFO + ")"),
                     (1276092, "PRODUCER", "Efemcukuru: producing (Eldorado Gold), 2026 forecast about 72,000 oz (" + INFO + ")"),
                     (1275730, "PRODUCER", "Kittila (Suurikuusikko): producing (Agnico Eagle), 2026 forecast about 230,000 oz (" + INFO + ")"),
                     (1276076, "PRODUCER", "Chelopech producing (DPM Metals), 2026 forecast about 157,000 oz (" + INFO + ")")]:
    # (Chelopech was applied by a one-off update right after the first run and added to the backup's "before" list)
    note(oid, f"Status set to {st} on 2026-12-07: {why}")
    c.execute("UPDATE core.occurrences SET status = %s WHERE occurrence_id = %s", (st, oid))
    logrows.append(("status", oid, st, "", "", 0, 0, 0, 0, why)); log("  ", oid, st)

# 3. Skouries gold
log("3. Skouries Au +", add_commodity(578921, AU))
logrows.append(("commodity", 578921, "Skouries + Au", "", "", 0, 0, 0, 1, "copper-gold porphyry"))

# 4. duplicates into the correctly located record
log("4. merges")
for old, new, why in [(508714, 1275730, "Kittila duplicate placed at Kittila town; ICMM point is the Suurikuusikko mine"),
                      (1245604, 1275730, "Kittila duplicate placed at Kittila town; ICMM point is the Suurikuusikko mine"),
                      (426204, 1276076, "Chelopech duplicate about 20 km south of the mine"),
                      (381872, 635494, "Aitik duplicate (MRDS)"), (426020, 635494, "Aitik duplicate (MRDS)"),
                      (1247243, 635494, "Aitik duplicate (USGS yearbook)"),
                      (570071, 549565, "Olympias duplicate placed near Athens (company office)"),
                      (447085, 549565, "Olympias duplicate (MRDS)"),
                      (508785, 635885, "Bjorkdal duplicate (MRDS)"),
                      (1244817, 1244828, "Ada Tepe duplicate (same point, gold-only copy)")]:
    merge(old, new, why)

# 5. Swedish placeholder rows
log("5. Swedish MRDS placeholder rows")


def key(s):
    s = unicodedata.normalize("NFKD", s.lower()).encode("ascii", "ignore").decode()
    s = re.sub(r"\b(mine|mines|gruva|gruvan|gruvor)\b", " ", s)
    return re.sub(r"[^a-z]", "", s)


c.execute("""SELECT occurrence_id, name FROM core.occurrences WHERE is_active AND created_by = 'migration_mrds_20261014'
             AND round(ST_Y(geom)::numeric,4) = 62.7886 AND round(ST_X(geom)::numeric,4) = 16.7428 ORDER BY occurrence_id""")
ph = c.fetchall()
c.execute("""SELECT occurrence_id, name, status FROM core.occurrences WHERE is_active AND created_by = 'migration_sgu_occ_20261107'""")
sgu = collections.defaultdict(list)
for oid, nm, st in c.fetchall(): sgu[key(nm)].append((oid, nm, st))
SPECIAL = {"aitik": 635494}
review = []
for oid, nm in ph:
    k = key(nm)
    if k in SPECIAL:
        merge(oid, SPECIAL[k], "MRDS placeholder point (62.7886, 16.7428); sample links were artefacts of that point", move_links=False); continue
    cands = sgu.get(k, [])
    prod = [x for x in cands if x[2] in ("PRODUCER", "PAST_PRODUCER")] or cands
    if len(prod) == 1:
        merge(oid, prod[0][0], "MRDS placeholder point (62.7886, 16.7428); SGU record of the same name has the real location; "
              "sample links were artefacts of that point", move_links=False)
    else:
        review.append((oid, nm, [x[:2] for x in cands])); log("  REVIEW", oid, nm, "candidates:", [x[:2] for x in cands])

log("SUMMARY: merged", len(mb["deactivated"]), "| links removed", len(mb["links_removed"]), "moved", sum(len(v) for v in mb["links_added"].values()),
    "| refs repointed", len(mb["repointed"]), "| duplicate rows dropped", len(mb["dropped"]), "| placeholder rows left for review", len(review))
with open(LOG, "w", newline="", encoding="utf-8") as f:
    w = csv.writer(f); w.writerow(["action", "occurrence_id", "name", "into_id", "into_name", "links", "links_moved", "refs", "commodities_added", "why"])
    w.writerows(logrows); [w.writerow(["review", o, n, "", str(cd), 0, 0, 0, 0, "placeholder row, no single SGU match"]) for o, n, cd in review]
if DRY:
    g.rollback(); log("DRY RUN - rolled back")
else:
    json.dump({**mb, "links_added": {str(k): v for k, v in mb["links_added"].items()}}, open(BACKUP, "w", encoding="utf-8"), default=str)
    g.commit(); log("COMMITTED; backup", BACKUP)
