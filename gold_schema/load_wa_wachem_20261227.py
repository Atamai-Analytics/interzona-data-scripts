"""Load the GSWA State Geochemistry database (WACHEM, CC BY 4.0) as source AUSTRALIA_WA_WACHEM.

  python -X utf8 load_wa_wachem_20261227.py --dry     read the files, apply every rule, print counts; the database is only read (read-only session)
  python -X utf8 load_wa_wachem_20261227.py --load    load in one transaction
  python -X utf8 load_wa_wachem_20261227.py --undo    remove everything this load added

Source rows are sample x laboratory batch. One sample per SAMPLEID; the batch number goes in report_number. -9999 = not analysed.
Other negatives are taken as below detection with the size as the limit: INFERRED from the values, the data dictionary does not say so.
"""
import sys, os, re, io, csv, json, collections
import numpy as np, pandas as pd, pyogrio
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from load_gbase_grids_20261222 import connect

DIR = "D:/CriticalMineralsDB/Australia/WA_WACHEM_20261227/"
SRC, PART, TAG, XID = "AUSTRALIA_WA_WACHEM", "australia_wa_wachem", "wa_wachem_20261227", "GSWA_WACHEM"
MODE = [a for a in ("--dry", "--load", "--undo") if a in sys.argv]
assert len(MODE) == 1, __doc__
MODE = MODE[0]
# batches whose immobile elements (Zr, Nb, Ta, Fe, Th) sit 10-1,000 times below the total analyses: partial or weak leaches
PARTIAL = {"nichregpar", "21800106728", "gs0907590TL9", "gs218001003405", "gs21800907590", "gs21800910593", "gs21800911078", "gs21801003404", "gssworg1", "EW_12", "21800101461"}
SUSPECT = {("178617_C1M3S0", "21800206610", "ta_ppm"): "impossible: over 100 % Ta", ("178618_C1M3S0", "21800206610", "ta_ppm"): "58 % Ta, same batch as an impossible Ta value",
           ("152956_CUMUSU", "GANelson2001", "sio2_pct"): "impossible: over 100 % SiO2", ("122716_C1M3SD3", "menzreg3", "loi_pct"): "oxide total 190 %, LOI not possible",
           ("99767_C1M1S0", "PAM742", "loi_pct"): "oxide total 148 %; another batch gives LOI 1.65 %", ("99970_C1M1S0", "PAM742", "loi_pct"): "oxide total 109 %"}
HELD = {"186356_C3M1S0": "position about 300 km offshore"}
CODE = {"ars": "As", "ind": "In", "fe2o3t": "FETO3", "h2oneg": "Moisture", "h2opos": "H2O", "loi": "LOI"}
SOIL_T = {"Sheetwash", "Eolian sand", "Colluvium", "Sand"}
SED = {"Alluvium", "Lacustrine sediment", "Tidal sediment"}
ROCKY = {"Gossan", "Ironstone", "Saprock", "Ferruginised rock fragments", "Silcrete", "Calcrete", "Ferricrete", "Alcrete", "Bauxite"}


def prepare():
    d = pyogrio.read_dataframe(DIR + "gdb/ESRI/GEODATABASE/StateGeochem.gdb", read_geometry=False)
    d.columns = [c.lower() for c in d.columns]
    el = [c for c in d.columns if c.endswith(("_ppm", "_pct", "_ppb"))]
    v = d[el].astype(float)
    st = collections.Counter({"source rows": len(d), "source samples": d.sampleid.nunique()})
    d["prep"] = [x.split("_", 1)[1] if "_" in x else "" for x in d.sampleid]
    d["mill"] = d.prep.str.extract(r"M([0-9A-Z])S")[0].fillna("")
    # tungsten carbide mills: W is contamination. Unknown mills: only batches whose median W is over 20 ppm
    wpos = v.w_ppm.where(v.w_ppm > 0)
    um = wpos[d.mill == "U"].groupby(d.batch_no).agg(["count", "median"])
    ubad = set(um[(um["count"] >= 5) & (um["median"] > 20)].index)
    wbad = (d.mill == "1") | ((d.mill == "U") & d.batch_no.isin(ubad))
    samples, results = {}, []
    V = v.values
    for i, r in enumerate(d.itertuples(index=False)):
        sid = r.sampleid
        if sid in HELD: st["rows held: " + HELD[sid]] += 1; continue
        lith, screened = (r.lithname or "").strip(), bool(re.search(r"S[WDL]", r.prep))
        note2 = ""
        if r.sampletype == "Drill": t = "DRILL_SAMPLE"
        elif r.sampletype == "Regol":
            t = "SEDIMENT_SAMPLE" if lith in SED else "SOIL_TRANSPORTED" if lith in SOIL_T else "SOIL_SAMPLE" if lith == "Soil" else "ROCK_SAMPLE" if lith in ROCKY \
                else "SAMPLE_UNKNOWN" if "unspecified" in lith else "SOIL_RESIDUAL"
        elif screened and lith == "unknown lithology":
            t = "SED_HMC" if "hmc" in r.batch_no else "SAMPLE_UNKNOWN"
            note2 = "listed by the source as outcrop, but it was screened, so probably regolith or sediment"
        else: t = "ROCK_OUTCROP"
        if sid not in samples:
            rel = r.reliability or ""
            pos = "position accuracy not recorded" if rel in ("", "Within:9999") else "position accuracy " + rel.replace("Within:", "within ") + " m"
            samples[sid] = [sid, t, (r.sampletype + ": " + lith)[:100], r.dlat, r.dlong, r.siteid, str(int(r.gswano)) if r.gswano == r.gswano else sid,
                            "; ".join(x for x in ["GSWA WACHEM", "collected by " + r.origname if r.origname else "", "map sheet " + r.qmapid if r.qmapid else "", pos,
                                                  "preparation code " + r.prep if r.prep else "", "drill sample: hole and depth not given" if t == "DRILL_SAMPLE" else "", note2] if x),
                            "DRILLHOLE_INTERVAL" if t == "DRILL_SAMPLE" else "SURFACE"]
            st["samples " + t] += 1
        pkg = "GSWA-WACHEM-PARTIAL" if r.batch_no in PARTIAL else "GSWA-WACHEM"
        for j, e in enumerate(el):
            x = V[i, j]
            if not x > -9998 : continue
            if x == 0: st["zeros left out"] += 1; continue
            name, u = e.rsplit("_", 1)
            code = CODE.get(name) or name
            why, status = None, "DETECTED"
            if x < 0: status = "BELOW_DL_QUALIFIED"
            elif (sid, r.batch_no, e) in SUSPECT: status, why = "SUSPECT", SUSPECT[(sid, r.batch_no, e)]
            elif e == "w_ppm" and wbad.iat[i]: status, why = "SUSPECT", "W likely added by a tungsten carbide mill" if r.mill == "1" else "W likely added in milling (mill not recorded; batch median over 20 ppm)"
            val = float("%.6g" % abs(x))
            results.append([sid, pkg, code, "%" if u == "pct" else u, val, val if x < 0 else None, "<" if x < 0 else None, r.batch_no, why, status])
            st[status + (" (tungsten)" if why and why.startswith("W ") else "")] += 1
            st["results " + pkg] += 1
    st["samples"], st["results"] = len(samples), len(results)
    return samples, results, st, len(ubad)


con = connect(); con = con[0] if isinstance(con, tuple) else con; con.rollback(); con.autocommit = False; c = con.cursor()
c.execute("SET statement_timeout = 0")
if MODE == "--undo":
    c.execute("DELETE FROM core.external_ids WHERE source_system = %s AND created_by = %s", (XID, TAG)); print("external ids", c.rowcount)
    for t in ("result_classifications", "analytical_results"): c.execute(f"DROP TABLE IF EXISTS geochem.{t}_{PART}")
    for t in ("classification_batches", "source_package_rules"): c.execute(f"DELETE FROM geochem.{t} WHERE source_system = %s", (SRC,)); print(t, c.rowcount)
    c.execute("DELETE FROM geochem.samples WHERE source_system = %s AND created_by = %s", (SRC, TAG)); print("samples", c.rowcount)
    c.execute("DELETE FROM geochem.package_wide_rules WHERE package_id IN (SELECT package_id FROM geochem.analytical_packages WHERE created_by = %s)", (TAG,))
    c.execute("DELETE FROM geochem.analytical_packages WHERE created_by = %s", (TAG,)); print("packages", c.rowcount)
    c.execute("DELETE FROM core.data_sources WHERE source_system = %s AND created_by = %s", (SRC, TAG)); con.commit(); print("UNDONE"); sys.exit()

if MODE == "--dry": con.rollback(); con.set_session(readonly=True)
samples, results, st, nub = prepare()
c.execute("SELECT analyte_code FROM geochem.analytes"); an = {}
for (a,) in c.fetchall(): an.setdefault(a.lower(), a)
for r in results: r[2] = r[2] if r[2] in an.values() else an.get(r[2].lower(), "?" + r[2])
assert not [r for r in results if r[2][0] == "?"], {r[2] for r in results if r[2][0] == "?"}
c.execute("SELECT unit_code FROM geochem.units"); un = {x[0] for x in c.fetchall()}; assert {r[3] for r in results} <= un
c.execute("SELECT sample_type_code FROM geochem.sample_types"); ty = {x[0] for x in c.fetchall()}; assert {s[1] for s in samples.values()} <= ty
c.execute("SELECT count(*) FROM geochem.samples WHERE source_system = %s", (SRC,)); assert c.fetchone()[0] == 0, "already loaded"
assert {r[0] for r in results} == set(samples)
key = collections.Counter((r[0], r[7], r[2], r[3]) for r in results); assert max(key.values()) == 1, [k for k, n in key.items() if n > 1][:5]
for k in sorted(st): print(f"{k:60s}{st[k]:>12,}")
print("unknown-mill batches flagged for W:", nub, "| analytes", len({r[2] for r in results}))
if MODE == "--dry": print("DRY RUN: nothing written"); con.close(); sys.exit()

for t in ("analytical_results", "result_classifications"):
    c.execute(f"CREATE TABLE geochem.{t}_{PART} PARTITION OF geochem.{t} FOR VALUES IN ('{SRC}')")
for pk, name, basis, desc in [
        ("GSWA-WACHEM", "GSWA WACHEM State Geochemistry (lab method not given per result)", "T",
         "Whole-rock, regolith and drill analyses compiled by the Geological Survey of Western Australia; XRF, ICP and other methods; the release gives the laboratory batch but not the method of each result"),
        ("GSWA-WACHEM-PARTIAL", "GSWA WACHEM partial-leach batches (inferred)", "P",
         "Batches whose immobile elements are 10-1,000 times below total analyses of similar samples: treated as partial or weak leaches; inferred from the values, not stated by the source")]:
    c.execute("""INSERT INTO geochem.analytical_packages (package_code, package_name, lab_id, method_id, description, is_active, created_by, created_date)
                 VALUES (%s,%s,(SELECT lab_id FROM geochem.laboratories WHERE lab_code = 'UNK'),(SELECT method_id FROM geochem.analytical_methods WHERE method_code = 'UNKNOWN-UNKNOWN'),
                 %s,true,%s,now()) RETURNING package_id""", (pk, name, desc, TAG)); pid = c.fetchone()[0]
    c.execute("INSERT INTO geochem.package_wide_rules (package_id, basis, priority, note) VALUES (%s,%s,1,'WACHEM')", (pid, basis))
    c.execute("INSERT INTO geochem.source_package_rules (source_system, package_id, basis, priority, note) VALUES (%s,%s,%s,1,%s)", (SRC, pid, basis, TAG))


def copy(table, cols, data):
    c.execute(f"CREATE TEMP TABLE {table} ({cols}) ON COMMIT DROP"); buf = io.StringIO(); w = csv.writer(buf)
    for r in data: w.writerow(["\\N" if x is None or x == "" else x for x in r])
    buf.seek(0); c.copy_expert(f"COPY {table} FROM STDIN WITH (FORMAT csv, NULL '\\N')", buf); c.execute(f"ANALYZE {table}")


copy("st_s", "k text, stype text, local text, lat float8, lon float8, field text, num text, comments text, ctx text", samples.values())
copy("st_r", "k text, pkg text, analyte text, unit text, val numeric, dl numeric, q text, batch text, why text, status text", results)
c.execute("CREATE TEMP TABLE st_m ON COMMIT DROP AS SELECT k, nextval('geochem.samples_sample_id_seq') AS sample_id FROM st_s")
c.execute(f"""INSERT INTO geochem.samples (sample_id, geom, field_id, sample_number, sample_number_alt, sample_type_id, sample_type_local, sample_context, comments, is_active, created_by, created_date, source_system)
  OVERRIDING SYSTEM VALUE SELECT m.sample_id, ST_SetSRID(ST_MakePoint(s.lon, s.lat), 4326), s.field, s.num, s.k, t.sample_type_id, s.local, s.ctx, s.comments, true, '{TAG}', now(), '{SRC}'
  FROM st_s s JOIN st_m m USING (k) JOIN geochem.sample_types t ON t.sample_type_code = s.stype"""); assert c.rowcount == len(samples)
c.execute(f"INSERT INTO core.external_ids (entity_type, entity_id, source_system, source_id, created_by, created_date) SELECT 'SAMPLE', sample_id, '{XID}', k, '{TAG}', now() FROM st_m")
c.execute(f"""INSERT INTO geochem.analytical_results (sample_id, source_system, package_id, analyte_id, analyte_name, analyte_symbol, unit_id, unit_code, qualifier_id, qualifier_code,
    method_code, method_name, value, lower_detection_limit, report_number, reviewed, is_active, created_by, created_date, result_comment)
  SELECT m.sample_id, '{SRC}', p.package_id, a.analyte_id, a.analyte_name, a.element_symbol, u.unit_id, u.unit_code, q.qualifier_id, r.q, 'UNKNOWN-UNKNOWN', p.package_name,
    r.val, r.dl, r.batch, false, true, '{TAG}', now(), r.why
  FROM st_r r JOIN st_m m USING (k) JOIN geochem.analytes a ON a.analyte_code = r.analyte JOIN geochem.units u ON u.unit_code = r.unit
  JOIN geochem.analytical_packages p ON p.package_code = r.pkg LEFT JOIN geochem.qualifiers q ON q.qualifier_code = r.q"""); assert c.rowcount == len(results), (c.rowcount, len(results))
c.execute(f"""INSERT INTO geochem.result_classifications (result_id, source_system, result_status, dl_value, dl_source, use_in_statistics)
  SELECT result_id, source_system, CASE WHEN qualifier_code = '<' THEN 'BELOW_DL_QUALIFIED' WHEN result_comment IS NOT NULL THEN 'SUSPECT' ELSE 'DETECTED' END,
    lower_detection_limit, CASE WHEN qualifier_code = '<' THEN 'SOURCE_NEGATIVE' END, qualifier_code IS NULL AND result_comment IS NULL FROM geochem.analytical_results_{PART}"""); assert c.rowcount == len(results)
c.execute("INSERT INTO geochem.classification_batches (source_system, classified_by, first_classified_at, last_classified_at, n_rows, note) VALUES (%s,%s,now(),now(),%s,%s)",
          (SRC, "rule_" + TAG, len(results), "negative = below detection (inferred); W from tungsten carbide or contaminated unknown mills and six impossible values = SUSPECT"))
c.execute("""INSERT INTO core.data_sources (source_system, publisher, dataset_name, licence, licence_url, attribution_required, attribution_text, is_loaded, licence_status, caveats, evidence_location, evidence_date, is_active, created_by, created_date)
  VALUES (%s,%s,%s,%s,%s,true,%s,true,%s,%s,%s,now(),true,%s,now())""", (SRC, "Geological Survey of Western Australia (Department of Mines, Petroleum and Exploration)", "State Geochemistry (WACHEM), extract of 25 December 2026",
  "CC BY 4.0", "https://creativecommons.org/licenses/by/4.0/", "Contains data from the Geological Survey of Western Australia, State Geochemistry (WACHEM), © State of Western Australia, CC BY 4.0; reformatted and quality-flagged by Interzona.",
  "Cleared: CC BY 4.0 licence in the download package and the catalogue record",
  "Laboratory method and sample date not given; drill samples have no hole or depth; below-detection reading of negative values and the partial-leach batches are inferred; tungsten unreliable where milled in tungsten carbide",
  DIR + "gdb/DOCUMENTS/Licence_CCBY4.pdf", TAG))
con.commit(); print("LOADED", TAG); con.close()
