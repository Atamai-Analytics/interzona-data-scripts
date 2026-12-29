"""WA drill holes with critical-mineral assays: collars, EVERY sample interval and its values (needed for drill intercepts), source AUSTRALIA_WA_IGC_DRILL.
Order: clean_wa_igc_drill_20261228.R, then the two extract scripts, then this.
Input: wa_holes.csv (extract_wa_igc_drill_20261228.R), wa_intervals.csv + wa_values.csv (extract_wa_igc_drill_full_20261228.R).
Source: Geological Survey of WA / Geoscience Australia industry geochemistry compilation, CC BY 4.0.
  --dry   read-only session: checks and counts, nothing written
  --load  user's OK needed. RESUMABLE: each stage commits and is skipped when done; results go in batches of sample ids
  --undo  removes this load
After --load: python build_chem_wide.py AUSTRALIA_WA_IGC_DRILL (also fills drilling.hole_grade_max / hole_sample_count)."""
import io, itertools, os, sys, time
import pandas as pd
from load_gbase_grids_20261222 import connect
SRC, PART, TAG, XID = "AUSTRALIA_WA_IGC_DRILL", "australia_wa_igc_drill", "migration_wa_igc_drill_20261228", "WA_IGC_SAMPLEID"
D = r"D:/CriticalMineralsDB/Western Australia/_extract_igc"
BATCH = 100_000
TYPES = {"Reverse Circulation": "RC", "Diamond": "DIAMOND", "Air Core": "AIRCORE", "Rotary Air Blast": "RAB", "Percussion": "PERCUSSION", "Auger": "AUGER",
         "Sonic": "SONIC", "Rotary Mud": "ROTARY"}   # Vacuum, Large Diameter, Water, Unknown -> UNKNOWN, source wording kept in drill_type_local
STYPE = {"DIAMOND": "CORE_SAMPLE", "RC": "CHIPS_SAMPLE", "RAB": "CHIPS_SAMPLE", "AIRCORE": "CHIPS_SAMPLE", "PERCUSSION": "CHIPS_SAMPLE", "AUGER": "CHIPS_AUGER"}
# (method, digestion) as written in the source -> platform method, basis (T total / P partial), priority. The source gives them per sample, not per element.
# Unrecorded digestions count as total: their Al, Ti and Cr medians match the four-acid samples, not a partial leach (checked 28 Dec 2026).
METH = {("XRF", "FLUX_FUSION"): ("LIBOR-XRF", "T", 3), ("XRF", "PRESSED_POWDER"): ("NONE-XRF", "T", 3), ("XRF", "UNK"): ("NONE-XRF", "T", 3), ("XRF", "NOT_RECORDED"): ("NONE-XRF", "T", 3),
        ("ICP", "4_ACID"): ("4A-ICPOES", "T", 2), ("ICP", "FLUX_FUSION"): ("LIBOR-ICPOES", "T", 2), ("ICP", "FIRE_ASSAY"): ("FA-ICPOES", "T", 1), ("AAS", "4_ACID"): ("4A-AAS", "T", 4),
        ("ICP", "ACID_DIGEST"): ("ACIDP-ICPOES", "P", 2), ("UNK", "ACID_DIGEST"): ("UNKNOWN-UNKNOWN", "P", 5)}


def meth(m, d): return METH.get((m, d), ("UNKNOWN-UNKNOWN", "T", 5))
def pcode(m, d): return "WA-IGC-" + "-".join({"-": "NR", "NOT_RECORDED": "NR", "UNK": "NR"}.get(x, x.replace("_", "")) for x in (m, d))
def t(x): return {"-": "not recorded", "UNK": "not recorded", "NOT_RECORDED": "not recorded"}.get(x, x.replace("_", " ").lower() if len(x) > 6 or "_" in x else x)


t0 = time.time()
def log(*a): print(f"{time.time() - t0:6.0f}s", *a, flush=True)


def holes():
    h = pd.read_csv(f"{D}/wa_holes.csv", dtype={"hole_name": str, "HOLEID": "int64"}, keep_default_na=False, na_values=[""], low_memory=False)
    h["type_code"] = h.ht.map(TYPES).fillna("UNKNOWN"); h["stype"] = h.type_code.map(STYPE).fillna("DRILL_SAMPLE")
    h["depth"] = h[["maxdepth", "deepest"]].max(axis=1)   # the collar's depth, but never less than its deepest sample
    return h


def comment(r):
    p = [f"WAMEX report A{int(r.anumber)}", f"target: {r.t}" if isinstance(r.t, str) else None, f"reported {int(r.n_records)} times, merged" if r.n_records > 1 else None,
         f"reporting period {str(r.p_from)[:4]}-{str(r.p_to)[:4]}" if isinstance(r.p_from, str) and isinstance(r.p_to, str) else None]
    return "; ".join(x for x in p if x)


def main():
    mode = sys.argv[1] if len(sys.argv) > 1 else ""
    if mode not in ("--dry", "--load", "--undo"): sys.exit(__doc__)
    g, c = connect(); g.rollback()
    if mode == "--dry": g.set_session(readonly=True)
    c.execute("SET statement_timeout = 0")
    def q1(s, a=None): c.execute(s, a); return c.fetchone()[0]
    def exists(n): return q1("SELECT to_regclass(%s) IS NOT NULL", (n,))
    STAGE = ("_stage_wa_h", "_stage_wa_i", "_stage_wa_v", "_stage_wa_m")
    if mode == "--undo":
        c.execute("DELETE FROM geochem.sample_chemistry_wide WHERE source_system = %s", (SRC,)); print("wide rows", c.rowcount)
        for n in ("hole_grade_max", "hole_sample_count"): c.execute(f"DELETE FROM drilling.{n} WHERE source_system = %s", (SRC,))
        c.execute("DELETE FROM core.external_ids WHERE source_system = %s AND created_by = %s", (XID, TAG))
        for n in ("result_classifications", "analytical_results"): c.execute(f"DROP TABLE IF EXISTS geochem.{n}_{PART}")
        for n in ("classification_batches", "source_package_rules"): c.execute(f"DELETE FROM geochem.{n} WHERE source_system = %s", (SRC,))
        c.execute("DELETE FROM geochem.samples WHERE source_system = %s AND created_by = %s", (SRC, TAG)); print("samples", c.rowcount)
        c.execute("DELETE FROM drilling.drillholes WHERE created_by = %s", (TAG,)); print("holes", c.rowcount)
        c.execute("DELETE FROM geochem.package_wide_rules WHERE package_id IN (SELECT package_id FROM geochem.analytical_packages WHERE created_by = %s)", (TAG,))
        c.execute("DELETE FROM geochem.analytical_packages WHERE created_by = %s", (TAG,)); c.execute("DELETE FROM core.data_sources WHERE source_system = %s AND created_by = %s", (SRC, TAG))
        for n in STAGE: c.execute(f"DROP TABLE IF EXISTS geochem.{n}")
        g.commit(); print("UNDONE"); return
    h = holes(); head = open(f"{D}/wa_values.csv").readline().strip().replace('"', "").split(","); EL = head[3:]
    iv = pd.read_csv(f"{D}/wa_intervals.csv"); combos, vals, below, rows, ks = {}, dict.fromkeys(EL, 0), dict.fromkeys(EL, 0), 0, set()
    big = dict.fromkeys(EL, 0.0); per_k = 0
    for ch in pd.read_csv(f"{D}/wa_values.csv", chunksize=500_000, keep_default_na=False, na_values=[""]):
        rows += len(ch); ks.update(ch.k.tolist()); per_k += int(ch[EL].notna().sum().sum())
        for e, n in ch[EL].notna().sum().items(): vals[e] += int(n)
        for e, n in (ch[EL] < 0).sum().items(): below[e] += int(n)
        for e, m in ch[EL].max().items(): big[e] = max(big[e], m if m == m else 0)
        for (m, d), n in ch.groupby(["meth", "dig"]).size().items(): combos[(m, d)] = combos.get((m, d), 0) + int(n)
    NV = sum(vals.values()); NB = sum(below.values())
    log(f"holes {len(h):,} | intervals {len(iv):,} | values {NV:,}, of which below detection {NB:,}")
    c.execute("SELECT analyte_code, analyte_id FROM geochem.analytes WHERE analyte_code = ANY(%s) AND is_active", (EL,)); A = dict(c.fetchall())
    c.execute("SELECT drill_type_code, drill_type_id FROM geochem.drill_types"); T = dict(c.fetchall())
    c.execute("SELECT sample_type_code, sample_type_id FROM geochem.sample_types"); ST = dict(c.fetchall())
    c.execute("SELECT method_code, method_id FROM geochem.analytical_methods"); M = dict(c.fetchall())
    c.execute("SELECT package_code FROM geochem.analytical_packages WHERE package_code LIKE 'WA-IGC-%%' AND created_by <> %s", (TAG,)); clash = [r[0] for r in c.fetchall()]
    lim = {"%": 100.0, "ppm": 1e6}; unit = {e: "%" if e == "TiO2" else "ppm" for e in EL}
    bad = {"element not in platform": sorted(set(EL) - set(A)), "drill type not in platform": sorted(set(h.type_code) - set(T)), "sample type not in platform": sorted(set(h.stype) - set(ST)),
           "method not in platform": sorted({meth(*k)[0] for k in combos} - set(M)), "package code already used": clash, "hole numbers repeated": int(h.HOLEID.duplicated().sum()),
           "outside WA": int((~(h.lat.between(-35.6, -13.4) & h.lon.between(112, 129.01))).sum()), "no hole name": int(h.hole_name.isna().sum()),
           "sample numbers repeated": int(iv.sid.duplicated().sum()), "same interval twice in a hole": int(iv.duplicated(["hole", "f", "t"]).sum()), "interval without its hole": int((~iv.hole.isin(h.HOLEID)).sum()),
           "holes without intervals": int((~h.HOLEID.isin(iv.hole)).sum()), "depth upside down": int((iv.t <= iv.f).sum()), "intervals without values": len(set(iv.k) - ks), "values without interval": len(ks - set(iv.k)),
           "over 100 %": [e for e in EL if big[e] > lim[unit[e]]]}
    for k, v in bad.items(): print(f"  {k}: {v}")
    stop = [k for k, v in bad.items() if v and k != "no hole name"]
    if mode == "--dry":
        print("  already in platform:", q1("SELECT count(*) FROM drilling.drillholes WHERE source_system = %s", (SRC,)))
        n = iv.groupby("hole").size(); ln = iv.t - iv.f
        print(f"\nintervals per hole: median {n.median():.0f}, highest {n.max():,}; holes with 5 or more: {(n >= 5).sum():,} | interval length: median {ln.median()} m, 99 % under {ln.quantile(.99):.0f} m, longest {ln.max():.0f} m")
        print("\nlab methods (samples)"); [print(f"  {k:9,}  {pcode(*m):32s} {meth(*m)[0]:16s} {meth(*m)[1]}") for m, k in sorted(combos.items(), key=lambda z: -z[1])]
        print("\nelement: values, below detection, highest"); [print(f"  {e:5s} {vals[e]:10,} {below[e]:10,}  {big[e]:,.6g} {unit[e]}") for e in sorted(EL, key=lambda e: -vals[e])]
        g.rollback(); print("\nstop reasons:", stop or "none", "\nDRY RUN: nothing written"); return
    if stop: sys.exit(f"stopped: {stop}")

    # 1 packages, partitions, source row
    for k in ("analytical_results", "result_classifications"):
        if not exists(f"geochem.{k}_{PART}"): c.execute(f"CREATE TABLE geochem.{k}_{PART} PARTITION OF geochem.{k} FOR VALUES IN ('{SRC}')")
    P = {}
    for m, d in combos: P.setdefault(pcode(m, d), (m, d))
    for pk, (m, d) in P.items():
        mc, basis, prio = meth(m, d); name = f"WA industry drilling - analysis {t(m)}, digestion {t(d)}"
        c.execute("""INSERT INTO geochem.analytical_packages (package_code, package_name, lab_id, method_id, description, is_active, created_by, created_date)
          VALUES (%s,%s,(SELECT lab_id FROM geochem.laboratories WHERE lab_code = 'UNK'),%s,%s,true,%s,now()) ON CONFLICT (package_code) DO NOTHING""",
          (pk, name, M[mc], name + ". The source gives one method per sample, not per element, so gold and platinum-group values may come from another method.", TAG))
        c.execute("INSERT INTO geochem.package_wide_rules (package_id, basis, priority, note) SELECT package_id,%s,%s,'WA IGC' FROM geochem.analytical_packages WHERE package_code=%s ON CONFLICT DO NOTHING", (basis, prio, pk))
        c.execute("INSERT INTO geochem.source_package_rules (source_system, package_id, basis, priority, note) SELECT %s,package_id,%s,%s,%s FROM geochem.analytical_packages WHERE package_code=%s ON CONFLICT DO NOTHING", (SRC, basis, prio, TAG, pk))
    if not q1("SELECT EXISTS (SELECT 1 FROM core.data_sources WHERE source_system = %s)", (SRC,)):
        c.execute("""INSERT INTO core.data_sources (source_system, publisher, dataset_name, licence, licence_url, attribution_required, attribution_text, is_loaded, licence_status, caveats, evidence_location, evidence_date, is_active, created_by, created_date)
          VALUES (%s,%s,%s,'CC BY 4.0','https://creativecommons.org/licenses/by/4.0/',true,%s,true,%s,%s,%s,now(),true,%s,now())""", (SRC, "Geological Survey of Western Australia and Geoscience Australia",
          "Western Australia industry drill-hole geochemistry (WAMEX compilation), holes with critical-mineral assays",
          "Contains data from the Geological Survey of Western Australia and Geoscience Australia, © State of Western Australia and Commonwealth of Australia, CC BY 4.0; selected, merged and reformatted",
          "Cleared: CC BY 4.0 licence in the download package",
          "Only holes tested for critical minerals, or with a notable grade; gold-only holes left out. SAMPLES ARE MISSING, rich and ordinary: values stop at round limits (for example Li 1.2 %, Ni 3 %, Ta, Sn and Cs 0.1 %, Pt and Pd 1 ppm) and many other intervals are absent "
          "(Pilgangoora PLS459: 27 of 58 published metres held), so a gap means unknown, not barren, and intercepts can be understated or split. One lab method per sample, often not recorded. No downhole surveys: depths are along the hole. Repeat reports of a hole merged. Values that looked wrong (wrong unit or column, placeholders, tungsten carbide or portable XRF noise) were left out per report, list in wa_left_out.csv; single wrong values can remain. Iron and other major oxides not loaded.",
          "D:/CriticalMineralsDB/Western Australia/DRILLHOLES_Geochem_IGC_GDA2020_CSV.zip", TAG))
    g.commit(); log("1 packages, partitions, source ok", len(P))

    # 2 staging (wide rows, so the transfer stays small)
    def copyfile(path, table, ncol):
        want = sum(b.count(b"\n") for b in iter(lambda f=open(path, "rb"): f.read(1 << 26), b"")) - 1; have = q1(f"SELECT count(*) FROM geochem.{table}")
        with open(path, encoding="utf-8") as f:
            for _ in itertools.islice(f, have + 1): pass
            while have < want:
                part = list(itertools.islice(f, 500_000)); c.copy_expert(f"COPY geochem.{table} FROM STDIN WITH (FORMAT csv, NULL '')", io.StringIO("".join(part))); g.commit(); have += len(part); log(f"  {table} {have:,}")
        assert have == want
    if not exists("geochem._stage_wa_m"):
        c.execute("CREATE TABLE IF NOT EXISTS geochem._stage_wa_i (k int, hole bigint, f numeric, t numeric, sid text, anum text, nr int)")
        c.execute(f"CREATE TABLE IF NOT EXISTS geochem._stage_wa_v (k int, meth text, dig text, {', '.join(f'{chr(34)}{e}{chr(34)} numeric' for e in EL)})"); g.commit()
        copyfile(f"{D}/wa_intervals.csv", "_stage_wa_i", 7); copyfile(f"{D}/wa_values.csv", "_stage_wa_v", len(head))
        c.execute("CREATE INDEX IF NOT EXISTS _stage_wa_v_k ON geochem._stage_wa_v (k)"); c.execute("ANALYZE geochem._stage_wa_i"); c.execute("ANALYZE geochem._stage_wa_v"); g.commit()
    log("2 staging ok")

    # 3 holes
    if q1("SELECT count(*) FROM drilling.drillholes WHERE created_by = %s", (TAG,)) == 0:
        h["tid"] = h.type_code.map(T); h["cm"] = [comment(r) for r in h.itertuples()]
        c.execute("CREATE TEMP TABLE sh (hid text, name text, prospect text, company text, tid int, tlocal text, depth numeric, lat float8, lon float8, comments text) ON COMMIT DROP")
        f = io.StringIO(); h[["HOLEID", "hole_name", "project", "op", "tid", "ht", "depth", "lat", "lon", "cm"]].to_csv(f, index=False, header=False, na_rep="\\N"); f.seek(0)
        c.copy_expert("COPY sh FROM STDIN WITH (FORMAT csv, NULL '\\N')", f)
        c.execute("""INSERT INTO drilling.drillholes (source_system, source_hole_id, hole_name, prospect, company, drill_type_id, drill_type_local, total_depth_m, lat, lon, geom, geog, original_crs, position_method, comments, is_active, created_by, created_date)
          SELECT %s, hid, coalesce(name, 'WAMEX hole ' || hid), prospect, company, tid, tlocal, depth, lat, lon, ST_SetSRID(ST_MakePoint(lon, lat), 4326), ST_SetSRID(ST_MakePoint(lon, lat), 4326)::geography,
            'GDA2020', 'as reported by the company', comments, true, %s, now() FROM sh""", (SRC, TAG)); assert c.rowcount == len(h); g.commit()
    log("3 holes ok")

    # 4 samples
    if q1("SELECT count(*) FROM geochem.samples WHERE source_system = %s", (SRC,)) == 0:
        c.execute("DROP TABLE IF EXISTS geochem._stage_wa_m")
        c.execute("CREATE TABLE geochem._stage_wa_m AS SELECT i.k, nextval('geochem.samples_sample_id_seq') AS sample_id, d.drillhole_id FROM (SELECT * FROM geochem._stage_wa_i ORDER BY k) i JOIN drilling.drillholes d ON d.source_system = %s AND d.source_hole_id = i.hole::text", (SRC,)); assert c.rowcount == len(iv)
        c.execute("CREATE UNIQUE INDEX ON geochem._stage_wa_m (k)"); c.execute("CREATE INDEX ON geochem._stage_wa_m (sample_id)"); c.execute("ANALYZE geochem._stage_wa_m")
        case = " ".join(f"WHEN {T[k]} THEN {ST[v]}" for k, v in STYPE.items())
        c.execute(f"""INSERT INTO geochem.samples (sample_id, geom, sample_number, sample_type_id, sample_type_local, sample_context, depth_from_m, depth_to_m, comments, is_active, created_by, created_date, source_system, drillhole_id)
          OVERRIDING SYSTEM VALUE SELECT m.sample_id, d.geom, i.sid, CASE d.drill_type_id {case} ELSE {ST['DRILL_SAMPLE']} END, d.drill_type_local, 'DRILLHOLE_INTERVAL', i.f, i.t,
            'WAMEX report A' || i.anum || CASE WHEN i.nr > 1 THEN '; reported ' || i.nr || ' times, merged' ELSE '' END, true, '{TAG}', now(), '{SRC}', d.drillhole_id
          FROM geochem._stage_wa_m m JOIN geochem._stage_wa_i i USING (k) JOIN drilling.drillholes d USING (drillhole_id)"""); assert c.rowcount == len(iv)
        c.execute(f"INSERT INTO core.external_ids (entity_type, entity_id, source_system, source_id, created_by, created_date) SELECT 'SAMPLE', m.sample_id, '{XID}', i.sid, '{TAG}', now() FROM geochem._stage_wa_m m JOIN geochem._stage_wa_i i USING (k)")
        g.commit()
    log("4 samples ok")

    # 5 results
    vlist = ", ".join(f"({A[e]}, '{unit[e].replace('%', '%%')}', v.{chr(34)}{e}{chr(34)})" for e in EL)   # %% because the query takes parameters
    pmap = ", ".join(f"('{m}', '{d}', '{pcode(m, d)}')" for m, d in combos)
    lo, hi = q1("SELECT min(sample_id) FROM geochem._stage_wa_m"), q1("SELECT max(sample_id) FROM geochem._stage_wa_m")
    for a in range(lo, hi + 1, BATCH):
        z = a + BATCH - 1
        if q1(f"SELECT EXISTS (SELECT 1 FROM geochem.analytical_results_{PART} WHERE sample_id BETWEEN %s AND %s)", (a, z)): continue
        c.execute(f"""INSERT INTO geochem.analytical_results (sample_id, source_system, package_id, analyte_id, analyte_name, analyte_symbol, unit_id, unit_code, qualifier_id, qualifier_code, method_code, method_name, digest_name,
            value, lower_detection_limit, reviewed, is_active, created_by, created_date)
          SELECT m.sample_id, '{SRC}', p.package_id, an.analyte_id, an.analyte_name, an.element_symbol, u.unit_id, u.unit_code, qq.qualifier_id, qq.qualifier_code, me.method_code, p.package_name, me.digest_name,
            abs(x.val), CASE WHEN x.val < 0 THEN -x.val END, false, true, '{TAG}', now()
          FROM geochem._stage_wa_m m JOIN geochem._stage_wa_v v USING (k) CROSS JOIN LATERAL (VALUES {vlist}) x(aid, unit, val)
          JOIN (VALUES {pmap}) pm(meth, dig, code) ON pm.meth = v.meth AND pm.dig = v.dig JOIN geochem.analytical_packages p ON p.package_code = pm.code LEFT JOIN geochem.analytical_methods me ON me.method_id = p.method_id
          JOIN geochem.analytes an ON an.analyte_id = x.aid JOIN geochem.units u ON u.unit_code = x.unit LEFT JOIN geochem.qualifiers qq ON qq.qualifier_code = '<' AND x.val < 0
          WHERE m.sample_id BETWEEN %s AND %s AND x.val IS NOT NULL""", (a, z)); n = c.rowcount
        c.execute(f"""INSERT INTO geochem.result_classifications (result_id, source_system, result_status, dl_value, dl_source, use_in_statistics)
          SELECT result_id, source_system, CASE WHEN qualifier_code = '<' THEN 'BELOW_DL_QUALIFIED' ELSE 'DETECTED' END, lower_detection_limit, CASE WHEN qualifier_code = '<' THEN 'SOURCE_NEGATIVE' END, qualifier_code IS NULL
          FROM geochem.analytical_results_{PART} WHERE sample_id BETWEEN %s AND %s""", (a, z)); assert c.rowcount == n
        g.commit(); log(f"5 samples {a}-{z}: {n:,} values")
    tot = q1(f"SELECT count(*) FROM geochem.analytical_results_{PART}"); nb = q1(f"SELECT count(*) FROM geochem.analytical_results_{PART} WHERE qualifier_code = '<'")
    assert (tot, nb) == (NV, NB), (tot, nb, NV, NB)
    c.execute("""INSERT INTO geochem.classification_batches (source_system, classified_by, first_classified_at, last_classified_at, n_rows, note) VALUES (%s,%s,now(),now(),%s,'negative = below detection')
      ON CONFLICT (source_system, classified_by) DO UPDATE SET last_classified_at = now(), n_rows = excluded.n_rows""", (SRC, "rule_" + TAG, tot))
    for n in STAGE: c.execute(f"DROP TABLE IF EXISTS geochem.{n}")
    g.commit(); log("LOADED", TAG, f"{tot:,} values")


if __name__ == "__main__": main()
