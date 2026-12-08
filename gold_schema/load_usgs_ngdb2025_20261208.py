"""USGS consolidated NGDB release (Parquet) -> interzona_cm gold, source USA_USGS_NGDB: only the samples NOT already in gold.

Release: Geochemical data for rock, sediment, soil, and mineral samples, United States and territories, 1962 to 2023. USGS data release
doi:10.5066/P1FXE9GK (published 2026-01-21), CC0 1.0 (evidence Licence_Evidence/USGS_NGDB/EVIDENCE.md). File: Geochem_DataRelease_2025_11_18.parquet.zip
(MD5 c3591dfcc4858716d95caa9b57f5331c) extracted to D:/CriticalMineralsDB/USA/Exports December 2026/ngdb_2025_parquet. Needs pyarrow.
Tables: tbl_geol (1,524,014 samples, one row per lab_id) and tbl_chem (59.8M results, long format, joined on lab_id).

Already in gold, skipped: lab ids loaded as USA_USGS_NGDB (rock migration: sample_number; sediment/soil/concentrate loads: external id
USGS_NGDB_LAB_ID), NURE-HSSR samples (nure_rec_no or lab id = external id NURE_HSSR_REC_NO) and Alaska AGDB3 samples (lab id = AGDB3 sample_number;
same points, checked 2026-12-08). About 246,000 samples / 12M results are new (140k rock, 58k sediment, 38k soil, 8k mineral, 2k unspecified).

Conventions are the same as the earlier NGDB loads (load_usgs_ngdb_sedsoil.py): negative value or qualifier L N < = below the lower limit
(|value| = the limit) -> '<'; qualifier G > = above the upper limit, value = limit + ".11111" marker -> '>' with the limit; USGS letter in
result_comment; one package per USGS method USGS-NGDB-<method>; mesh size = fraction. Left out: computed (CP) and gravimetric weights / water by
weight loss (GV, GV_Flux, TT_Flux), soil pH (INST), non-element species (organic / carbonate carbon and sulfur, sulfide, ash, densities, H2O+/-),
units other than ppm / pct, zero values.
Sample types: sediment and soil as in the sediment/soil loads; rock by how it was taken (drill core -> ROCK_CORE, cuttings -> CHIPS_SAMPLE,
other drill -> DRILL_SAMPLE, channel -> CHANNEL_SAMPLE, composite -> ROCK_COMPOSITE, float/talus -> ROCK_FLOAT, waste/tailings -> TAILINGS_GENERAL,
else ROCK_GRAB); mineral separates from placers (mostly gold grains) -> SED_HMC, other mineral separates -> ROCK_SAMPLE ("USGS NGDB mineral: biotite");
"geologic material" (no detail) -> SAMPLE_UNKNOWN. Drill samples get sample_context DRILLHOLE_POINT, the rest SURFACE.
After the load run: setup_usgs_priorities.py, build_chem_wide.py USA_USGS_NGDB, qc_results.py USA_USGS_NGDB, sample links, build_country_coverage.py.

Usage: python load_usgs_ngdb2025_20261208.py [--dry | --check | --undo]
  --dry   = read and stage in Python only, print counts (no database writes)
  --check = stage in the database and insert samples, then ROLLBACK
  --undo  = delete everything with created_by = TAG (results, classifications, external ids, samples, packages and methods added by it)
"""
import os, sys, io, csv, re, json, time, collections
import psycopg2
import pyarrow as pa, pyarrow.parquet as pq, pyarrow.compute as pc

DRY, CHECK, UNDO = "--dry" in sys.argv, "--check" in sys.argv, "--undo" in sys.argv
TAG = "usgs_ngdb2025_20261208"
SRC, PART, XID = "USA_USGS_NGDB", "usa_usgs_ngdb", "USGS_NGDB_LAB_ID"
D = "D:/CriticalMineralsDB/USA/Exports December 2026/ngdb_2025_parquet/"
HERE = os.path.dirname(os.path.abspath(__file__))
ENV = {}
for l in open(os.path.join(HERE, "..", ".env"), encoding="utf-8"):
    l = l.strip()
    if l and not l.startswith("#") and "=" in l:
        k, v = l.split("=", 1); ENV[k.strip()] = v.strip().strip('"').strip("'")
N = "\\N"


def log(*a):
    print(time.strftime("%H:%M:%S"), *a, flush=True)


# USGS method -> (gold method code, basis, priority); lower priority wins in the wide table (same scheme as load_usgs_ngdb_sedsoil.py)
M = {
    "MS_HF": ("4A-ICPMS", "T", 1), "AES_HF": ("4A-ICPOES", "T", 2), "AES_HF_REE": ("4A-ICPOES", "T", 2), "AES_IE": ("4A-ICPOES", "T", 2),
    "MS_AR_P": ("AR-ICPMS", "P", 1), "AES_AR_P": ("AR-ICPOES", "P", 2), "AES_AZ_P": ("AZ-ICPOES", "P", 3), "AES_Acid_P": ("ACIDP-ICPOES", "P", 3),
    "AES_Fuse": ("LIBOR-ICPOES", "T", 2), "AES_ST": ("NAPEROX-ICPOES", "T", 2), "MS_ST": ("NAPEROX-ICPMS", "T", 1), "MS_ST_REE": ("NAPEROX-ICPMS", "T", 1),
    "NA_SC": ("NONE-INAA", "T", 2), "NA_LC": ("NONE-INAA", "T", 2), "DN": ("NONE-DNC", "T", 1),
    "WDX_Fuse": ("LIBOR-XRF", "T", 2), "WDX_Raw": ("NONE-XRF", "T", 3), "EDX": ("NONE-EDXRF", "T", 4),
    "ES_SQ": ("NONE-DCARC", "T", 7), "ES_Q": ("NONE-ESQ", "T", 4),
    "AA_F_HNO3_P": ("HNO3-AAS", "P", 4), "AA_F_HBr": ("HBR-AAS", "T", 3), "AA_GF_HBr": ("HBR-GFAAS", "T", 2), "AA_F_HF": ("4A-AAS", "T", 3),
    "AA_GF_HF": ("4A-GFAAS", "T", 2), "AA_F_AZ_H2O2_P": ("AZ-AAS", "P", 4), "AA_F_AZ_Fuse_P": ("AZ-AAS", "P", 4), "AA_F_AZ_HCl_P": ("HCL-AAS", "P", 4),
    "AA_F_HCl_P": ("HCL-AAS", "P", 4), "AA_F_HCl_OE_P": ("NH4I-AAS", "P", 4), "AA_F_Fuse_P": ("NH4I-AAS", "P", 4), "AA_F_Fuse": ("LIBOR-AAS", "T", 3),
    "AA_FE": ("MX-FES", "T", 3), "AA_TR": ("NONE-TRAAS", "T", 3), "AA_TR_W": ("NONE-TRAAS", "T", 3), "AA_CV": ("MX-CVAAS", "T", 2),
    "AA_CV_WO": ("MX-CVAAS", "T", 2), "AA_HG_HF": ("MX-HGAAS", "T", 2), "AA_HG_Acid": ("MX-HGAAS", "T", 2), "AA_HG_ST": ("SINTER-HGAAS", "T", 3),
    "AA_GF_ST": ("SINTER-GFAAS", "T", 3), "TC_Jrm": ("NONE-JEROME", "T", 4),
    "FA_MS": ("FA-ICPMS", "T", 1), "FA_DC": ("FA-DCP", "T", 1), "FA_AA": ("FA-AAS", "T", 1), "FA_ES": ("FA-ES", "T", 2),
    "FL_HF": ("4A-FLUOR", "T", 3), "FL_HNO3": ("HNO3-FLUOR", "T", 4), "FL_Acid_P": ("HNO3-FLUOR", "P", 4),
    "CM_Fuse": ("FUS-COLORIMETRY", "T", 5), "CM_Fuse_P": ("FUSP-COLORIMETRY", "P", 5), "CM_Acid_P": ("MX-COLORIMETRY", "P", 5),
    "CM_Acid": ("MX-COLORIMETRY", "T", 5), "CM_HSF": ("MX-COLORIMETRY", "T", 4), "CM_HF": ("MX-COLORIMETRY", "T", 5), "CM_SDDC": ("MX-COLORIMETRY", "T", 4),
    "CM_HNO3_P": ("HNO3-COLORIMETRY", "P", 5), "CM_PC_P": ("HNO3-COLORIMETRY", "P", 6), "CM_ST_P": ("SINTER-COLORIMETRY", "P", 5),
    "CM_ST": ("SINTER-COLORIMETRY", "T", 5), "ISE_Fuse": ("FUS-ISE", "T", 3), "ISE_HF": ("ISE-F", "T", 4), "IC_ST": ("KOH-IC", "T", 4),
    "CB_IRC": ("NONE-LECO", "T", 1), "CB_TC": ("NONE-INDFUR", "T", 2), "CB_TT": ("NONE-INDFUR", "T", 3), "CB_CHN": ("NONE-INDFUR", "T", 3),
    "TT_HCl": ("MX-TITRATION", "T", 3), "TT_Fuse": ("MX-TITRATION", "T", 4), "VOL": ("MX-TITRATION", "T", 4), "GV_WO": ("NONE-GRAV", "T", 5),
    # methods first seen in this release (USGS descriptions in tbl_analytic_method)
    "MS_HF_UT": ("4A-ICPMS", "T", 1), "AES_HF_UT": ("4A-ICPOES", "T", 2), "MS_AZ_HF": ("4A-ICPMS", "T", 2),
    "MS_HFST": ("NAPEROX-ICPMS", "T", 1), "AES_HFST": ("NAPEROX-ICPOES", "T", 2), "MS_Fuse": ("LIBOR-ICPMS", "T", 1),
    "MS_MW": ("MW-ICPMS", "T", 2), "AES_MW": ("MW-ICPOES", "T", 3), "AES_HNO3_P": ("HNO3-ICPOES", "P", 3), "AES_AR": ("AR-ICPOES", "P", 2),
    "FA_AES": ("FA-ICPOES", "T", 1), "FA_DCP": ("FA-DCP", "T", 1), "FA_NA": ("NIS-INAA", "T", 1), "FA_GV": ("FA-GRAV", "T", 2),
    "NA_REE": ("NONE-INAA", "T", 2), "WDX_PP": ("NONE-XRF", "T", 3), "WDX_Fuse_BM": ("LIBOR-XRF", "T", 2), "GRC": ("NONE-GAMMA", "T", 3),
    "AFS_CV": ("AR-CVAFS", "T", 2), "AA_F_AR": ("AR-AAS", "P", 4), "AA_F_CN_P": ("CN-AAS", "P", 4), "FL_CB": ("UNK-FLUOR", "T", 5),
    "FL_ST_P": ("UNK-FLUOR", "P", 5), "IC_ST_P": ("KOH-IC", "P", 4), "TB_AR": ("AR-COLORIMETRY", "P", 5), "CM_EL": ("MX-COLORIMETRY", "T", 5),
    "CM_Cat_P": ("MX-COLORIMETRY", "P", 5), "TT_HF": ("MX-TITRATION", "T", 3), "VOL_HCl": ("MX-TITRATION", "T", 4), "VOL_Acid": ("MX-TITRATION", "T", 4),
    "GV_Fuse": ("NONE-GRAV", "T", 4), "GV_Acid": ("NONE-GRAV", "T", 4), "GV_HF": ("NONE-GRAV", "T", 4), "GV_CR": ("NONE-GRAV", "T", 4),
}
SKIP_M = {"CP", "GV", "GV_Flux", "TT_Flux", "INST"}
NEW_METHODS = {"NIS-INAA": ("NiS fire assay / instrumental neutron activation", "FireAssay", "Nickel sulfide fire assay", "INAA", "Instrumental Neutron Activation Analysis")}
SKIP_SPECIES = {"Corg", "CCO3", "Sorg", "Sulfide", "Ash", "DensB", "DensP", "H2Ob", "H2Om", "pH", "SplWtAu", "SplWtFA"}
UNIT = {"ppm": "ppm", "pct": "%"}
PLACER = {"stream placer", "beach placer", "placer mine", "marine placer", "stream", "stream/river", "alluvium"}


def stype(r):
    pcl, src, z = r["primary_class"], r["sample_source"] or "", r["sample_zone"] or ""
    how = (r["method_collected"] or "").lower()
    if pcl == "sediment":
        if src in ("mine/mill tailings", "mine dump/waste rock"): return "TAILINGS_GENERAL"
        if src in ("stream", "stream/river", "alluvium"): return "SED_STREAM"
        if src == "lake": return "SED_LAKE"
        if src.startswith("wetland"): return "SED_BOG"
        if src.startswith("glacial"): return "TILL_SAMPLE"
        return "SEDIMENT_SAMPLE"
    if pcl == "soil":
        if src in ("mine dump/waste rock", "mine/mill tailings"): return "TAILINGS_GENERAL"
        if z in ("A horizon", "Ap horizon"): return "SOIL_A"
        if z == "B horizon": return "SOIL_B"
        if z == "C horizon": return "SOIL_C"
        return "SOIL_SAMPLE"
    if pcl == "mineral":
        return "SED_HMC" if src in PLACER else "ROCK_SAMPLE"
    if pcl == "rock":
        if src == "drill core": return "ROCK_CORE"
        if src.startswith("drill cutting"): return "CHIPS_SAMPLE"
        if src.startswith("drill"): return "DRILL_SAMPLE"
        if how == "channel": return "CHANNEL_SAMPLE"
        if how == "composite": return "ROCK_COMPOSITE"
        if src.startswith("float"): return "ROCK_FLOAT"
        if src in ("mine dump/waste rock", "mine/mill tailings"): return "TAILINGS_GENERAL"
        return "ROCK_GRAB"
    return "SAMPLE_UNKNOWN"


g = psycopg2.connect(host=ENV["LITHODAT_DB_HOST"], port=ENV["LITHODAT_DB_PORT"], dbname="interzona_cm", user=ENV["LITHODAT_DB_USER"],
                     password=ENV["LITHODAT_DB_PASSWORD"], keepalives=1, keepalives_idle=60, keepalives_interval=15, keepalives_count=4)
g.autocommit = False
c = g.cursor()
c.execute("SET statement_timeout = 0")
c.execute("SET work_mem = '512MB'")

if UNDO:
    c.execute(f"DELETE FROM geochem.result_classifications rc USING geochem.analytical_results_{PART} r WHERE rc.result_id = r.result_id AND r.created_by = %s", (TAG,)); log("classifications", c.rowcount)
    c.execute(f"DELETE FROM geochem.analytical_results_{PART} WHERE created_by = %s", (TAG,)); log("results", c.rowcount)
    c.execute("DELETE FROM core.external_ids WHERE created_by = %s", (TAG,)); log("external ids", c.rowcount)
    c.execute("DELETE FROM geochem.sample_occurrence_links l USING geochem.samples s WHERE l.sample_id = s.sample_id AND s.created_by = %s", (TAG,)); log("links", c.rowcount)
    c.execute("DELETE FROM geochem.samples WHERE created_by = %s", (TAG,)); log("samples", c.rowcount)
    c.execute("DELETE FROM geochem.source_package_rules WHERE note LIKE %s", ("%" + TAG,))
    c.execute("""DELETE FROM geochem.package_wide_rules w USING geochem.analytical_packages p WHERE w.package_id = p.package_id AND p.created_by = %s""", (TAG,))
    c.execute("DELETE FROM geochem.analytical_packages WHERE created_by = %s", (TAG,)); log("packages", c.rowcount)
    c.execute("DELETE FROM geochem.analytical_methods WHERE created_by = %s", (TAG,)); log("methods", c.rowcount)
    g.commit(); log("UNDONE", TAG); sys.exit(0)

# ---------------------------------------------------------------- what is already in gold
c.execute("SELECT DISTINCT sample_number FROM geochem.samples WHERE source_system IN (%s, 'ALASKA_AGDB3') AND sample_number IS NOT NULL", (SRC,))
have = {r[0].strip() for r in c.fetchall()}
c.execute("SELECT source_id FROM core.external_ids WHERE entity_type = 'SAMPLE' AND source_system = %s", (XID,))
have |= {r[0].strip() for r in c.fetchall()}
c.execute("SELECT source_id FROM core.external_ids WHERE entity_type = 'SAMPLE' AND source_system = 'NURE_HSSR_REC_NO'")
nure = {r[0].strip() for r in c.fetchall()}
log("ids already in gold: NGDB/AGDB3", len(have), "NURE", len(nure))

# ---------------------------------------------------------------- samples
stats = collections.Counter()
samples = {}
cols = ["lab_id", "nure_rec_no", "field_id", "job_id", "submitter", "project_name", "date_collect", "country", "state", "quad", "district_name",
        "deposit_name", "mine_name", "latitude", "longitude", "coords_comment", "locate_desc", "depth", "sample_source", "method_collected",
        "primary_class", "secondary_class", "specific_name", "sample_zone", "deposit_type", "prep", "mesh_pore_size"]
for r in pq.read_table(D + "tbl_geol.parquet", columns=cols).to_pylist():
    lab = (r["lab_id"] or "").strip()
    nr = (r["nure_rec_no"] or "").strip()
    if not lab: stats["no lab id"] += 1; continue
    if lab in have: stats["already in gold (NGDB / AGDB3)"] += 1; continue
    if (nr and nr in nure) or lab in nure: stats["already in gold (NURE)"] += 1; continue
    if lab in samples: stats["duplicate lab id in file"] += 1; continue
    lat, lon = r["latitude"], r["longitude"]
    if lat is None or lon is None or not (-90 <= lat <= 90 and -180 <= lon <= 180) or (lat == 0 and lon == 0): stats["no / bad position"] += 1; continue
    st = stype(r)
    pcl = r["primary_class"] or "sample"
    local = f"USGS NGDB {pcl}: " + " / ".join(x for x in [r["sample_source"], r["secondary_class"], r["specific_name"], r["sample_zone"], r["method_collected"]] if x)
    note = "; ".join(x for x in [
        f"USGS NGDB lab id {lab}", f"job {r['job_id']}" if r["job_id"] else "", f"project {r['project_name']}" if r["project_name"] else "",
        f"submitter {r['submitter']}" if r["submitter"] else "", ", ".join(x for x in [r["state"], r["country"]] if x),
        f"district {r['district_name']}" if r["district_name"] else "", f"deposit {r['deposit_name']}" if r["deposit_name"] else "",
        f"mine {r['mine_name']}" if r["mine_name"] else "", f"deposit type {r['deposit_type']}" if r["deposit_type"] else "",
        f"depth {r['depth']}" if r["depth"] else "", f"mesh {r['mesh_pore_size']}" if r["mesh_pore_size"] else "",
        f"preparation {r['prep']}" if r["prep"] else "", (r["coords_comment"] or "")[:120], (r["locate_desc"] or "")[:200],
        "source: USGS NGDB 1962-2023 release doi:10.5066/P1FXE9GK"] if x)
    d = r["date_collect"]
    sdate = d.isoformat() if d is not None and 1900 < d.year <= 2026 else None
    ctx = "DRILLHOLE_POINT" if (r["sample_source"] or "").startswith("drill") else "SURFACE"
    samples[lab] = [lab, st, local[:100], lat, lon, r["field_id"] or None, lab, note, ctx, sdate, (r["mesh_pore_size"] or "").strip() or None]
    stats["samples " + st] += 1
log("samples staged", len(samples), dict(stats))

# ---------------------------------------------------------------- results
keys = pa.array(list(samples))
res_path = os.path.join(HERE, "_ngdb2025_results.csv")
used_methods = collections.Counter()
species_n = collections.Counter()
nres = 0
GT = re.compile(r"^(\d+)\.(\d*?)1{3,}\d?$")
with open(res_path, "w", newline="", encoding="utf-8") as out:
    w = csv.writer(out)
    for b in pq.ParquetFile(D + "tbl_chem.parquet").iter_batches(batch_size=2_000_000, columns=["lab_id", "species", "units", "analytic_method", "qualified_value", "qualifier"]):
        t = b.filter(pc.is_in(b.column(0), value_set=keys)).to_pydict()
        for lab, sp, un, am, v, q in zip(t["lab_id"], t["species"], t["units"], t["analytic_method"], t["qualified_value"], t["qualifier"]):
            am = (am or "").strip(); sp = (sp or "").strip(); q = (q or "").strip()
            if am in SKIP_M: stats["method left out " + am] += 1; continue
            assert am in M, ("unmapped method", am)
            if sp in SKIP_SPECIES: stats["species left out " + sp] += 1; continue
            u = UNIT.get((un or "").strip())
            if u is None: stats["unit left out " + str(un)] += 1; continue
            if v is None: stats["no value"] += 1; continue
            if q in ("G", ">"):
                # limit + ".11111" marker (100.11111 = > 100, 0.51111 = > 0.5, 0.11111 = > 0.1)
                m = GT.match(f"{v:.6f}".rstrip("0"))
                if m:
                    dec = m.group(2)
                    lim = float(f"{m.group(1)}.{dec}" if dec else m.group(1))
                    if lim == 0: lim = float(f"{m.group(1)}.{dec}1")
                else:
                    lim = v; stats["above limit without marker"] += 1
                qual, val, ldl, udl = ">", lim, None, lim; stats["above upper limit"] += 1
            elif v < 0 or q in ("L", "N", "<"):
                if v == 0: stats["zero value"] += 1; continue
                qual, val, ldl, udl = "<", abs(v), abs(v), None; stats["below detection"] += 1
            else:
                if v == 0: stats["zero value"] += 1; continue
                qual, val, ldl, udl = None, v, None, None
            used_methods[am] += 1; species_n[sp] += 1
            w.writerow([lab, f"USGS-NGDB-{am}", sp, u, qual or N, val, N if ldl is None else ldl, N if udl is None else udl,
                        f"USGS {am}" + (f"; USGS qualifier {q}" if q else ""), samples[lab][10] or N])
            nres += 1
        log("results staged", nres)
log("results staged", nres, {k: v for k, v in stats.items() if not k.startswith("samples ")})
log("methods", used_methods.most_common())
log("species", len(species_n), species_n.most_common(20))

if DRY:
    os.remove(res_path); g.rollback(); g.close(); log("DRY RUN - nothing written"); sys.exit(0)

# ---------------------------------------------------------------- gold load
MDESC = {r["analytic_method"]: r["analytic_method_desc"] for r in pq.read_table(D + "tbl_analytic_method.parquet").to_pylist()}
for code, (name, dcode, dname, icode, iname) in NEW_METHODS.items():
    c.execute("""INSERT INTO geochem.analytical_methods (method_code, method_name, digest_code, digest_name, instrument_code, instrument_name,
                   notes, is_active, created_by, created_date)
                 SELECT %s, %s, %s, %s, %s, %s, %s, true, %s, now()
                 WHERE NOT EXISTS (SELECT 1 FROM geochem.analytical_methods WHERE method_code = %s)""",
              (code, name, dcode, dname, icode, iname, "Added for the USGS NGDB 1962-2023 release load", TAG, code))
c.execute("SELECT method_code, method_id FROM geochem.analytical_methods")
mid = dict(c.fetchall())
for am in used_methods:
    mcode, basis, prio = M[am]
    assert mcode in mid, ("gold method missing", mcode)
    pcode = f"USGS-NGDB-{am}"
    c.execute("""INSERT INTO geochem.analytical_packages (package_code, package_name, lab_id, method_id, description, is_active, created_by, created_date)
                 VALUES (%s,%s,(SELECT lab_id FROM geochem.laboratories WHERE lab_code = 'UNK'),%s,%s,true,%s,now()) ON CONFLICT (package_code) DO NOTHING""",
              (pcode, f"USGS NGDB {am}", mid[mcode], (MDESC.get(am) or "USGS NGDB analytical method " + am)[:1000], TAG))
    c.execute("""INSERT INTO geochem.package_wide_rules (package_id, basis, priority, note)
                 SELECT package_id, %s, %s, 'USGS NGDB method mapping' FROM geochem.analytical_packages WHERE package_code = %s ON CONFLICT DO NOTHING""",
              (basis, prio, pcode))
    c.execute("""INSERT INTO geochem.source_package_rules (source_system, package_id, basis, priority, note)
                 SELECT %s, package_id, %s, %s, %s FROM geochem.analytical_packages WHERE package_code = %s
                 ON CONFLICT (source_system, package_id) DO NOTHING""",
              (SRC, basis, prio, "USGS NGDB method mapping " + TAG, pcode))


def copy(table, cols_sql, data):
    c.execute(f"CREATE TEMP TABLE {table} ({cols_sql}) ON COMMIT DROP")
    buf = io.StringIO(); wr = csv.writer(buf)
    for r in data:
        wr.writerow([N if x is None or x == "" else x for x in r])
    buf.seek(0)
    c.copy_expert(f"COPY {table} FROM STDIN WITH (FORMAT csv, NULL '\\N')", buf)


copy("st_sample", "k text, stype text, stype_local text, lat float8, lon float8, field_no text, sample_no text, comments text, ctx text, sdate date, frac text",
     samples.values())
c.execute("""CREATE TEMP TABLE st_result (k text, pkg text, analyte text, unit text, qual text, val numeric, ldl numeric, udl numeric, comment text,
  fraction text) ON COMMIT DROP""")
with open(res_path, encoding="utf-8") as fh:
    c.copy_expert("COPY st_result FROM STDIN WITH (FORMAT csv, NULL '\\N')", fh)
c.execute("SELECT count(*) FROM st_result"); assert c.fetchone()[0] == nres
for label, sql in [("analyte", "SELECT DISTINCT r.analyte FROM st_result r LEFT JOIN geochem.analytes a ON a.analyte_code = r.analyte WHERE a.analyte_id IS NULL"),
                   ("unit", "SELECT DISTINCT r.unit FROM st_result r LEFT JOIN geochem.units u ON u.unit_code = r.unit WHERE u.unit_id IS NULL"),
                   ("package", "SELECT DISTINCT r.pkg FROM st_result r LEFT JOIN geochem.analytical_packages p ON p.package_code = r.pkg WHERE p.package_id IS NULL"),
                   ("sample type", "SELECT DISTINCT s.stype FROM st_sample s LEFT JOIN geochem.sample_types t ON t.sample_type_code = s.stype WHERE t.sample_type_id IS NULL")]:
    c.execute(sql); miss = [r[0] for r in c.fetchall()]
    assert not miss, (label, miss)
log("dictionary checks passed; staged", len(samples), "samples,", nres, "results")

c.execute("""CREATE TEMP TABLE st_map ON COMMIT DROP AS SELECT s.k, nextval('geochem.samples_sample_id_seq') AS sample_id FROM st_sample s
             WHERE EXISTS (SELECT 1 FROM st_result r WHERE r.k = s.k)""")
c.execute("CREATE UNIQUE INDEX ON st_map (k)")
c.execute(f"""
INSERT INTO geochem.samples (sample_id, geom, field_id, sample_number, sample_type_id, sample_type_local, sample_context, comments, sample_date, is_active,
  created_by, created_date, source_system)
OVERRIDING SYSTEM VALUE
SELECT m.sample_id, ST_SetSRID(ST_MakePoint(s.lon, s.lat), 4326), s.field_no, s.sample_no, t.sample_type_id, s.stype_local, s.ctx, s.comments, s.sdate, true,
  '{TAG}', now(), '{SRC}'
FROM st_sample s JOIN st_map m USING (k) JOIN geochem.sample_types t ON t.sample_type_code = s.stype""")
log("samples inserted", c.rowcount, "| without any result (not loaded)", len(samples) - c.rowcount)
c.execute(f"""INSERT INTO core.external_ids (entity_type, entity_id, source_system, source_id, created_by, created_date)
              SELECT 'SAMPLE', sample_id, '{XID}', k, '{TAG}', now() FROM st_map""")
c.execute(f"""SELECT t.sample_type_code, count(*) FROM geochem.samples s JOIN geochem.sample_types t USING (sample_type_id)
              WHERE s.created_by = '{TAG}' GROUP BY 1 ORDER BY 2 DESC"""); log("sample types", c.fetchall())
if CHECK:
    c.execute("SELECT pkg, count(*) FROM st_result GROUP BY 1 ORDER BY 2 DESC LIMIT 25"); log("values per package", c.fetchall())
    g.rollback(); g.close(); os.remove(res_path); log("CHECK RUN - rolled back before the result rows"); sys.exit(0)

c.execute("ALTER TABLE geochem.analytical_results DISABLE TRIGGER trg_resolve_analytical_result_labels")
t0 = time.time()
c.execute(f"""
INSERT INTO geochem.analytical_results (sample_id, occurrence_id, source_system, package_id, analyte_id, analyte_name, analyte_symbol,
  unit_id, unit_code, qualifier_id, qualifier_code, laboratory, method_code, method_name, digest_name,
  value, lower_detection_limit, upper_detection_limit, report_number, date_analysed, reviewed, is_active, created_by, created_date,
  source_result_id, fraction, result_comment)
SELECT m.sample_id, NULL, '{SRC}', p.package_id, a.analyte_id, a.analyte_name, a.element_symbol, u.unit_id, u.unit_code, q.qualifier_id, q.qualifier_code,
  'USGS', meth.method_code, p.package_name, meth.digest_name, r.val, r.ldl, r.udl, NULL, NULL, false, true, '{TAG}', now(),
  NULL, r.fraction, r.comment
FROM st_result r
JOIN st_map m ON m.k = r.k
JOIN geochem.analytes a ON a.analyte_code = r.analyte
JOIN geochem.units u ON u.unit_code = r.unit
JOIN geochem.analytical_packages p ON p.package_code = r.pkg
LEFT JOIN geochem.analytical_methods meth ON meth.method_id = p.method_id
LEFT JOIN geochem.qualifiers q ON q.qualifier_code = r.qual""")
nins = c.rowcount
c.execute("ALTER TABLE geochem.analytical_results ENABLE TRIGGER trg_resolve_analytical_result_labels")
log("results inserted", nins, "of", nres, "in", round(time.time() - t0), "s")
assert nins == nres, (nins, nres)
c.execute(f"""
INSERT INTO geochem.result_classifications (result_id, source_system, result_status, dl_value, dl_source, use_in_statistics)
SELECT r.result_id, r.source_system,
  CASE WHEN r.qualifier_code = '<' THEN 'BELOW_DL_QUALIFIED' WHEN r.qualifier_code = '>' THEN 'ABOVE_UDL' WHEN r.value IS NULL THEN 'NULL_RESULT' ELSE 'DETECTED' END,
  CASE WHEN r.qualifier_code = '<' THEN r.lower_detection_limit END, CASE WHEN r.qualifier_code = '<' THEN 'QUALIFIER_LDL' END,
  r.qualifier_code IS NULL AND r.value IS NOT NULL
FROM geochem.analytical_results_{PART} r WHERE r.created_by = '{TAG}'""")
log("classified", c.rowcount)
c.execute("""INSERT INTO geochem.classification_batches (source_system, classified_by, first_classified_at, last_classified_at, n_rows, note)
 VALUES (%s, %s, now(), now(), %s, 'rule-based classification at load (USGS NGDB negative / L N < = below detection, G > = above range)')
 ON CONFLICT (source_system, classified_by) DO UPDATE SET last_classified_at = now(), n_rows = excluded.n_rows""", (SRC, "rule_" + TAG, nins))
c.execute(f"""SELECT count(*) FROM geochem.samples s WHERE s.created_by = '{TAG}'
              AND NOT EXISTS (SELECT 1 FROM geochem.analytical_results r WHERE r.sample_id = s.sample_id AND r.source_system = '{SRC}')""")
nores = c.fetchone()[0]
log("samples without results (must be 0)", nores)
assert nores == 0
g.commit(); log("COMMITTED", TAG)
g.close()
os.remove(res_path)
