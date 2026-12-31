"""Label errors found by the two-limit trial run of 31 Dec 2026 (result_limits.py). Measured numbers are never changed, only what they are called or whether they are used.
nsw     NSW GSNSW, ALS ME-MS61 (package 200): titanium and thallium swapped. Where one sample has 'Tl' in % and 'Ti' in ppm, the two analytes are exchanged
        (ME-MS61 reports Ti in % and Tl in ppm; medians 0.37 % and 0.87 ppm are ordinary soil levels). 'Tl' in % without such a partner -> SUSPECT.
cdogs   NRCan CDoGS method 1084 (package 2286, 'LOI_450'): 'Al' is loss on ignition (correlation 0.996 with LOI at 500 C in the same samples) -> analyte LOI.
sarig   SARIG FA2 fire assay (package 3635): Pd and Pt labelled ppm with limit '<1' are ppb -> unit ppb, for '<' limits and values of 1 or more, except in samples whose other
        platinum-group result has a limit below 1 ppm (a real ppm method). Package 3633: Pd of 100,000 ppb or more, all round numbers -> SUSPECT (true value unknown).
sarig2  Second SARIG group, found when checking the first. Package 3634, method AR/ICPES: Pd labelled ppm (limit '<10') is ppb; Pt of the same samples and method is in ppb.
        Package 3633, method FA/MS: Pd of exactly 50,000 ppb (75), same round-number fault as the 700 above -> SUSPECT.
sarig3  Last SARIG groups, by company. ppm -> ppb: Renascor ME-MS41 Pd and Pt of 5 or more (its AR10MS set has the same ranges in ppb; the '<0.1' limits are left), Tasman B/MS
        Pd and Au (its other B/MS samples have the same limits in ppb), Aberfoyle method UKN Pd and Pt ('<1', '<5'). ppb -> ppm: OZ Minerals fire assays FA25/MS and FA3 with limits of
        0.001-0.02 (far below what fire assay reaches in ppb). Avoca enzyme leach Pd of 1,000-5,000 ppb, whole thousands with limit '<1000' -> SUSPECT.
sweden  SGU lithogeochemistry: results with a '>' sign counted as measurements -> ABOVE_UDL.
Usage: python -X utf8 fix_label_errors_20261231.py nsw|cdogs|sarig|sarig2|sarig3|sweden [--apply | --undo FILE.csv]     without --apply: practice, rolled back
Afterwards: python build_chem_wide.py <SOURCE_SYSTEM>"""
import sys, os, csv, time
from load_gbase_grids_20261222 import connect
W = sys.argv[1]; APPLY = "--apply" in sys.argv; HERE = os.path.dirname(os.path.abspath(__file__)); t0 = time.time()
SRC = {"nsw": "AUSTRALIA_NSW_GSNSW", "cdogs": "CANADA_NRCAN_CDOGS", "sarig": "AUSTRALIA_SA_SARIG", "sarig2": "AUSTRALIA_SA_SARIG", "sarig3": "AUSTRALIA_SA_SARIG", "sweden": "SWEDEN_SGU_LITHOGEOCHEMISTRY"}[W]
R, K = f"geochem.analytical_results_{SRC.lower()}", f"geochem.result_classifications_{SRC.lower()}"
g, c = connect(); c.execute("SET statement_timeout = '110s'" if not APPLY else "SET statement_timeout = 0"); c.execute("SET lock_timeout = '15s'")
if "--undo" in sys.argv:
    n = 0
    for r in csv.DictReader(open(sys.argv[sys.argv.index("--undo") + 1], encoding="utf-8")):
        c.execute(f"UPDATE {R} SET analyte_id = %s, unit_id = %s, result_comment = %s WHERE result_id = %s", (r["analyte_id"], r["unit_id"], r["result_comment"] or None, r["result_id"]))
        c.execute(f"UPDATE {K} SET result_status = %s, use_in_statistics = %s WHERE result_id = %s", (r["result_status"], r["use_in_statistics"] == "True", r["result_id"])); n += c.rowcount
    g.commit(); print("restored", n); sys.exit()
c.execute("SELECT analyte_code, analyte_id, analyte_name FROM geochem.analytes WHERE analyte_code IN ('Ti','Tl','Al','LOI','Pd','Pt','Au')"); AN = {a: (i, n) for a, i, n in c.fetchall()}
c.execute("SELECT unit_code, unit_id FROM geochem.units WHERE unit_code IN ('ppb','ppm','%')"); U = dict(c.fetchall())
COL = "r.result_id, r.sample_id, r.analyte_id, r.unit_id, r.value, r.unit_code, r.qualifier_code, r.result_comment, k.result_status, k.use_in_statistics"
def rows(where, args=()): c.execute(f"SELECT {COL} FROM {R} r JOIN {K} k USING (result_id) WHERE r.is_active AND {where}", args); return c.fetchall()
def save(tag, rs):
    p = os.path.join(HERE, "data" if APPLY else "previews", f"fix_label_errors_20261231_{tag}.csv")
    with open(p, "w", newline="", encoding="utf-8") as f: w = csv.writer(f); w.writerow([x.split(".")[1] for x in COL.split(", ")]); w.writerows(rs)
def relabel(rs, note, analyte=None, unit=None):
    ids = [r[0] for r in rs]; c.execute(f"UPDATE {R} SET analyte_id = coalesce(%s, analyte_id), unit_id = coalesce(%s, unit_id), result_comment = concat_ws(' | ', nullif(result_comment, ''), %s) WHERE result_id = ANY(%s)", (analyte and AN[analyte][0], unit and U[unit], note, ids)); assert c.rowcount == len(ids)
def status(rs, st, use): c.execute(f"UPDATE {K} SET result_status = %s, use_in_statistics = %s WHERE result_id = ANY(%s)", (st, use, [r[0] for r in rs])); print(f"   {c.rowcount:,} -> {st}")
def show(title, ids):
    c.execute(f"SELECT r.analyte_name, r.unit_code, k.result_status, count(*), min(r.value)::float8, percentile_cont(.5) WITHIN GROUP (ORDER BY r.value), max(r.value)::float8 FROM {R} r JOIN {K} k USING (result_id) WHERE r.result_id = ANY(%s) GROUP BY 1,2,3 ORDER BY 4 DESC", (ids,))
    print(title); [print(f"   {a} {u}, {s}: {n:,} results, {lo:g} to {hi:g}, middle {m:g}") for a, u, s, n, lo, m, hi in c.fetchall()]
NOTE = "Corrected 2026-12-31: "
if W == "nsw":
    tl = rows("r.package_id = 200 AND r.unit_code = '%%' AND r.analyte_name = %s", (AN["Tl"][1],)); smp = [r[1] for r in tl]
    ti = rows("r.package_id = 200 AND r.unit_code = 'ppm' AND r.analyte_name = %s AND r.sample_id = ANY(%s)", (AN["Ti"][1], smp)); have = {r[1] for r in ti}
    a = [r for r in tl if r[1] in have]; b = [r for r in tl if r[1] not in have]; assert len(a) == len({r[1] for r in a}) == len(ti), (len(a), len(ti)); assert max(r[4] for r in ti) < 100
    save(W, tl + ti); ids = [r[0] for r in tl + ti]; show("BEFORE", ids)
    relabel(a, NOTE + "labelled thallium in the source, is titanium (Ti and Tl swapped in this ME-MS61 batch)", "Ti"); relabel(ti, NOTE + "labelled titanium in the source, is thallium (Ti and Tl swapped in this ME-MS61 batch)", "Tl")
    status([r for r in a + ti if r[8] == "SUSPECT"], "DETECTED", True); status(b, "SUSPECT", False)
elif W == "cdogs":
    al = rows("r.package_id = 2286 AND r.analyte_name = %s", (AN["Al"][1],)); assert all(r[5] == "%" and r[4] <= 100 for r in al); save(W, al); ids = [r[0] for r in al]; show("BEFORE", ids)
    relabel(al, NOTE + "labelled aluminium, is loss on ignition at 450 C (CDoGS method 1084)", "LOI"); status([r for r in al if r[8] == "SUSPECT"], "DETECTED", True)
elif W == "sarig":
    pg = rows("r.package_id = 3635 AND r.unit_code = 'ppm' AND r.analyte_name = ANY(%s)", ([AN["Pd"][1], AN["Pt"][1]],))
    real = {r[1] for r in pg if r[6] == "<" and r[4] < 1}; x = [r for r in pg if r[4] >= 1 and r[1] not in real and r[6] != ">"]
    print(f"left as ppm: {sum(r[4] < 1 for r in pg):,} below 1, {sum(r[4] >= 1 and r[1] in real for r in pg):,} in samples with a finer ppm limit")
    y = rows("r.package_id = 3633 AND r.unit_code = 'ppb' AND r.value >= 100000 AND k.use_in_statistics AND r.analyte_name = %s", (AN["Pd"][1],)); print("round values:", sum(r[4] % 100000 == 0 for r in y), "of", len(y))
    save(W, x + y); ids = [r[0] for r in x + y]; show("BEFORE", ids)
    relabel(x, NOTE + "unit label ppm in the source, values and '<1' limit are ppb", unit="ppb"); status(y, "SUSPECT", False)
elif W == "sarig2":
    x = rows("r.package_id = 3634 AND r.unit_code = 'ppm' AND r.result_comment LIKE 'SARIG method AR/ICPES:%%' AND r.analyte_name = %s", (AN["Pd"][1],))
    c.execute(f"SELECT count(DISTINCT sample_id) FROM {R} WHERE is_active AND package_id = 3634 AND analyte_name = %s AND unit_code = 'ppb' AND result_comment LIKE 'SARIG method AR/ICPES:%%' AND sample_id = ANY(%s)", (AN["Pt"][1], [r[1] for r in x]))
    n = c.fetchone()[0]; print(f"{len(x):,} Pd results, {n:,} samples with Pt in ppb by the same method"); assert len(x) == n == 8497 and min(r[4] for r in x) >= 10
    y = rows("r.package_id = 3633 AND r.unit_code = 'ppb' AND r.value = 50000 AND r.result_comment LIKE 'SARIG method FA/MS:%%' AND k.use_in_statistics AND r.analyte_name = %s", (AN["Pd"][1],)); assert len(y) == 75, len(y)
    save(W, x + y); ids = [r[0] for r in x + y]; show("BEFORE", ids)
    relabel(x, NOTE + "unit label ppm in the source, values and '<10' limit are ppb (Pt of the same samples is in ppb)", unit="ppb"); status(y, "SUSPECT", False)
elif W == "sarig3":
    def grp(name, company, pkg, method, unit, codes, extra, expect):
        q = f"""SELECT {COL} FROM {R} r JOIN {K} k USING (result_id) JOIN geochem.samples s USING (sample_id) WHERE r.is_active AND r.package_id = %s AND r.unit_code = %s AND r.analyte_name = ANY(%s)
                AND r.result_comment LIKE %s AND s.comments LIKE %s AND {extra}"""
        c.execute(q, (pkg, unit, [AN[a][1] for a in codes], f"SARIG method {method}:%", f"%collected by {company}%")); x = c.fetchall(); print(f"{name}: {len(x):,}"); assert len(x) == expect, (name, len(x), expect); return x
    down = [(grp("Renascor", "RENASCOR", 3617, "ME-MS41", "ppm", ["Pd", "Pt"], "r.qualifier_code IS NULL AND r.value >= 5", 13), "the same ranges are in ppb in this company's AR10MS set"),
            (grp("Tasman", "TASMAN", 3617, "B/MS", "ppm", ["Pd", "Au"], "true", 72), "the same limits are in ppb in this company's other B/MS samples"),
            (grp("Aberfoyle", "ABERFOYLE", 3618, "UKN", "ppm", ["Pd", "Pt"], "true", 16), "limits '<1' and '<5' are ppb limits")]
    up = grp("OZ Minerals FA25/MS", "OZ MINERALS", 3633, "FA25/MS", "ppb", ["Pd", "Pt"], "r.value < 1", 3584) + grp("OZ Minerals FA3", "OZ MINERALS", 3629, "FA3", "ppb", ["Pd", "Pt"], "r.value < 1", 9074)
    y = grp("Avoca", "AVOCA", 3649, "ESE", "ppb", ["Pd"], "r.qualifier_code IS NULL AND r.value >= 1000 AND k.use_in_statistics", 26); assert all(r[4] % 1000 == 0 for r in y)
    x = [r for g_, _ in down for r in g_]; save(W, x + up + y); ids = [r[0] for r in x + up + y]; assert len(ids) == len(set(ids)); show("BEFORE", ids)
    for g_, why in down: relabel(g_, NOTE + "unit label ppm in the source, values are ppb (" + why + ")", unit="ppb")
    relabel(up, NOTE + "unit label ppb in the source, values and limits are ppm (fire assay cannot reach these limits in ppb)", unit="ppm"); status(y, "SUSPECT", False)
else:
    x = rows("r.qualifier_code = '>' AND k.use_in_statistics"); save(W, x); ids = [r[0] for r in x]; show("BEFORE", ids); status(x, "ABOVE_UDL", False)
show("AFTER", ids)
if APPLY: g.commit(); print("SAVED", f"{time.time() - t0:.0f}s")
else: g.rollback(); print("PRACTICE, rolled back", f"{time.time() - t0:.0f}s")
