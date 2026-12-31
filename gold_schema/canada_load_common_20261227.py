"""Shared steps for the Nova Scotia and Alberta loads of 27 Dec 2026: checks, counts, staging and inserts for drill holes, samples and results.
A Source holds plain lists; report() prints and checks them, load() inserts them, undo() removes everything created with the tag."""
import collections, csv, io, re

HOLE = "did name prospect company dtype dlocal purpose ddate depth az dip z lat lon x y crs acc pmeth core store comments".split()
SAMPLE = "k stype local lat lon field num comments ctx dfrom dto sdate did".split()
RESULT = "k pkg analyte unit val dl udl q batch note status".split()


class Source:
    def __init__(self, src, part, tag, xid):
        self.src, self.part, self.tag, self.xid = src, part, tag, xid
        self.holes, self.samples, self.results, self.packages, self.st = {}, {}, [], {}, collections.Counter()


def status(q, suspect):
    return "SUSPECT" if suspect else "BELOW_DL_QUALIFIED" if q == "<" else "ABOVE_UDL" if q == ">" else "DETECTED"


def limits(c):
    """physical maximum of each analyte in percent, from the analyte dictionary"""
    c.execute("SELECT analyte_code, impossible_above_pct FROM geochem.analytes WHERE impossible_above_pct IS NOT NULL")
    return {a: float(v) for a, v in c.fetchall()}


def report(c, S):
    print(f"\n=== {S.src}")
    c.execute("SELECT analyte_code FROM geochem.analytes"); an = {r[0] for r in c.fetchall()}
    c.execute("SELECT unit_code FROM geochem.units"); un = {r[0] for r in c.fetchall()}
    c.execute("SELECT sample_type_code FROM geochem.sample_types"); ty = {r[0] for r in c.fetchall()}
    c.execute("SELECT drill_type_code FROM geochem.drill_types"); dt = {r[0] for r in c.fetchall()}
    A = RESULT.index
    assert not {r[A("analyte")] for r in S.results} - an, {r[A("analyte")] for r in S.results} - an
    assert not {r[A("unit")] for r in S.results} - un; assert not {r[A("pkg")] for r in S.results} - set(S.packages)
    assert not {s[1] for s in S.samples.values()} - ty, {s[1] for s in S.samples.values()} - ty
    assert not {h[HOLE.index("dtype")] for h in S.holes.values()} - dt
    used = {r[0] for r in S.results}; assert used <= set(S.samples), list(used - set(S.samples))[:3]
    none = [k for k in S.samples if k not in used]
    for k in none: del S.samples[k]
    if none: S.st["samples left out: no usable result"] += len(none)
    for s in S.samples.values(): assert s[12] is None or s[12] in S.holes, s
    for t, col in (("geochem.samples", "source_system"), ("drilling.drillholes", "source_system")):
        c.execute(f"SELECT count(*) FROM {t} WHERE {col} = %s", (S.src,)); assert c.fetchone()[0] == 0, "already loaded"
    S.st["TOTAL holes"], S.st["TOTAL samples"], S.st["TOTAL results"] = len(S.holes), len(S.samples), len(S.results)
    S.st["samples linked to a hole"] = sum(s[12] is not None for s in S.samples.values())
    for r in S.results: S.st["status " + r[A("status")]] += 1; S.st["package " + r[1]] += 1
    for s in S.samples.values(): S.st["type " + s[1]] += 1
    for k in sorted(S.st): print(f"  {k:78s}{S.st[k]:>10,}")


def copy(c, table, cols, rows):
    c.execute(f"CREATE TEMP TABLE {table} ({cols}) ON COMMIT DROP"); buf = io.StringIO(); w = csv.writer(buf)
    for r in rows: w.writerow(["\\N" if x is None or x == "" else x for x in r])
    buf.seek(0); c.copy_expert(f"COPY {table} FROM STDIN WITH (FORMAT csv, NULL '\\N')", buf); c.execute(f"ANALYZE {table}")


def load(c, S, note):
    p = f"st_{S.part}"
    if S.holes:
        copy(c, p + "_h", "did text, name text, prospect text, company text, dtype text, dlocal text, purpose text, ddate date, depth numeric, az numeric, dip numeric, z numeric, "
             "lat float8, lon float8, x numeric, y numeric, crs text, acc numeric, pmeth text, core text, store text, comments text", S.holes.values())
        c.execute(f"""INSERT INTO drilling.drillholes (source_system, source_hole_id, hole_name, prospect, company, drill_type_id, drill_type_local, purpose, date_drilled, total_depth_m, azimuth_deg,
              dip_deg, collar_elevation_m, lat, lon, geom, geog, original_x, original_y, original_crs, position_accuracy_m, position_method, core_status, core_store_location, comments, is_active, created_by, created_date)
            SELECT '{S.src}', s.did, s.name, s.prospect, s.company, t.drill_type_id, s.dlocal, s.purpose, s.ddate, s.depth, s.az, s.dip, s.z, s.lat, s.lon, g.pt, g.pt::geography, s.x, s.y, s.crs,
              s.acc, s.pmeth, s.core, s.store, s.comments, true, '{S.tag}', now()
            FROM {p}_h s JOIN geochem.drill_types t ON t.drill_type_code = s.dtype
            LEFT JOIN LATERAL (SELECT CASE WHEN s.lat IS NOT NULL THEN ST_SetSRID(ST_MakePoint(s.lon, s.lat), 4326) END AS pt) g ON true"""); assert c.rowcount == len(S.holes)
        c.execute(f"""INSERT INTO core.external_ids (entity_type, entity_id, source_system, source_id, created_by, created_date)
            SELECT 'DRILLHOLE', drillhole_id, '{S.xid}', source_hole_id, '{S.tag}', now() FROM drilling.drillholes WHERE source_system = '{S.src}'""")
    if not S.samples: return
    for t in ("analytical_results", "result_classifications"): c.execute(f"CREATE TABLE geochem.{t}_{S.part} PARTITION OF geochem.{t} FOR VALUES IN ('{S.src}')")
    for code, (name, basis, desc) in S.packages.items():
        c.execute("""INSERT INTO geochem.analytical_packages (package_code, package_name, lab_id, method_id, description, is_active, created_by, created_date)
            VALUES (%s,%s,(SELECT lab_id FROM geochem.laboratories WHERE lab_code = 'UNK'),(SELECT method_id FROM geochem.analytical_methods WHERE method_code = 'UNKNOWN-UNKNOWN'),%s,true,%s,now())
            RETURNING package_id""", (code, name, desc, S.tag)); pid = c.fetchone()[0]
        c.execute("INSERT INTO geochem.package_wide_rules (package_id, basis, priority, note) VALUES (%s,%s,1,%s)", (pid, basis, S.tag))
        c.execute("INSERT INTO geochem.source_package_rules (source_system, package_id, basis, priority, note) VALUES (%s,%s,%s,1,%s)", (S.src, pid, basis, S.tag))
    copy(c, p + "_s", "k text, stype text, local text, lat float8, lon float8, field text, num text, comments text, ctx text, dfrom numeric, dto numeric, sdate date, did text", S.samples.values())
    copy(c, p + "_r", "k text, pkg text, analyte text, unit text, val numeric, dl numeric, udl numeric, q text, batch text, note text, status text", S.results)
    c.execute(f"CREATE TEMP TABLE {p}_m ON COMMIT DROP AS SELECT k, nextval('geochem.samples_sample_id_seq') AS sample_id FROM {p}_s"); c.execute(f"CREATE UNIQUE INDEX ON {p}_m (k)")
    c.execute(f"""INSERT INTO geochem.samples (sample_id, geom, field_id, sample_number, sample_type_id, sample_type_local, sample_context, depth_from_m, depth_to_m, sample_date, comments,
          is_active, created_by, created_date, source_system, drillhole_id)
        OVERRIDING SYSTEM VALUE SELECT m.sample_id, ST_SetSRID(ST_MakePoint(s.lon, s.lat), 4326), s.field, s.num, t.sample_type_id, s.local, s.ctx, s.dfrom, s.dto, s.sdate, s.comments,
          true, '{S.tag}', now(), '{S.src}', h.drillhole_id
        FROM {p}_s s JOIN {p}_m m USING (k) JOIN geochem.sample_types t ON t.sample_type_code = s.stype
        LEFT JOIN drilling.drillholes h ON h.source_hole_id = s.did AND h.source_system = '{S.src}'"""); assert c.rowcount == len(S.samples)
    c.execute(f"INSERT INTO core.external_ids (entity_type, entity_id, source_system, source_id, created_by, created_date) SELECT 'SAMPLE', sample_id, '{S.xid}', k, '{S.tag}', now() FROM {p}_m")
    # the status travels in source_result_id until the classification is written, then it is cleared
    c.execute(f"""INSERT INTO geochem.analytical_results (sample_id, source_system, package_id, analyte_id, analyte_name, analyte_symbol, unit_id, unit_code, qualifier_id, qualifier_code,
          method_code, method_name, value, lower_detection_limit, upper_detection_limit, report_number, reviewed, is_active, created_by, created_date, result_comment, source_result_id)
        SELECT m.sample_id, '{S.src}', p.package_id, a.analyte_id, a.analyte_name, a.element_symbol, u.unit_id, u.unit_code, q.qualifier_id, r.q, 'UNKNOWN-UNKNOWN', p.package_name,
          r.val, r.dl, r.udl, r.batch, false, true, '{S.tag}', now(), r.note, r.status
        FROM {p}_r r JOIN {p}_m m USING (k) JOIN geochem.analytes a ON a.analyte_code = r.analyte JOIN geochem.units u ON u.unit_code = r.unit
        JOIN geochem.analytical_packages p ON p.package_code = r.pkg AND p.created_by = '{S.tag}' LEFT JOIN geochem.qualifiers q ON q.qualifier_code = r.q"""); assert c.rowcount == len(S.results), (c.rowcount, len(S.results))
    c.execute(f"""INSERT INTO geochem.result_classifications (result_id, source_system, result_status, dl_value, dl_source, use_in_statistics)
        SELECT result_id, source_system, source_result_id, lower_detection_limit, CASE WHEN qualifier_code = '<' THEN 'QUALIFIER_LDL' END, source_result_id = 'DETECTED'
        FROM geochem.analytical_results_{S.part}"""); assert c.rowcount == len(S.results)
    c.execute(f"UPDATE geochem.analytical_results_{S.part} SET source_result_id = NULL")
    c.execute("INSERT INTO geochem.classification_batches (source_system, classified_by, first_classified_at, last_classified_at, n_rows, note) VALUES (%s,%s,now(),now(),%s,%s)",
              (S.src, "rule_" + S.tag, len(S.results), note))
    from result_limits import screen
    screen(c, S.src, getattr(S, "over", None))     # impossible -> SUSPECT; unusual -> printed for review


def credit(c, tag, src, publisher, dataset, licence, url, text, stat, caveats, evidence):
    c.execute("""INSERT INTO core.data_sources (source_system, publisher, dataset_name, licence, licence_url, attribution_required, attribution_text, is_loaded, licence_status, caveats,
        evidence_location, evidence_date, is_active, created_by, created_date) VALUES (%s,%s,%s,%s,%s,true,%s,true,%s,%s,%s,now(),true,%s,now())""",
              (src, publisher, dataset, licence, url, text, stat, caveats, evidence, tag))


def undo(c, tag, sources):
    for src, part in sources:
        for t in ("result_classifications", "analytical_results"): c.execute(f"DROP TABLE IF EXISTS geochem.{t}_{part}")
        for t in ("classification_batches", "source_package_rules"): c.execute(f"DELETE FROM geochem.{t} WHERE source_system = %s", (src,))
    c.execute("DELETE FROM geochem.sample_occurrence_links l USING geochem.samples s WHERE s.sample_id = l.sample_id AND s.created_by = %s", (tag,))
    for t in ("geochem.samples", "drilling.drillholes"): c.execute(f"DELETE FROM {t} WHERE created_by = %s", (tag,)); print(t, c.rowcount)
    c.execute("DELETE FROM geochem.package_wide_rules WHERE package_id IN (SELECT package_id FROM geochem.analytical_packages WHERE created_by = %s)", (tag,))
    c.execute("DELETE FROM geochem.analytical_packages WHERE created_by = %s", (tag,))
    c.execute("DELETE FROM core.external_ids WHERE created_by = %s", (tag,)); print("external ids", c.rowcount)
    c.execute("DELETE FROM core.data_sources WHERE created_by = %s", (tag,))
