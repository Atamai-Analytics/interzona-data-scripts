"""Result-level QC for one geochemistry source (same rules as qc_mrt_results.py, which stays as the record of the Tasmania run), plus a plausibility
check on that source's drilling.intercepts.

Rules (values are never changed, only the classification or is_active):
  1. SHARED LIMITS CHECK (result_limits.screen): above geochem.analytes.impossible_above_pct -> SUSPECT; '<' or '>' results still used in statistics ->
     BELOW_DL_QUALIFIED / ABOVE_UDL; above unusual_above_pct -> listed for review only (qc_<source>_unusual_*.csv).
  2. EXACT DUPLICATE -> is_active = false on all but the first: same sample, analyte, package, value, qualifier, report number and analysis date.
  3. VALUE BELOW ITS OWN DETECTION LIMIT -> BELOW_DL_PROBABLE (not used in statistics, dl_value = the reported limit).
  4. LOW OXIDE TOTAL -> the 'Sum' result only is SUSPECT when a whole-rock total is below 90 %.
  6. UNIT / PLACEHOLDER SCREEN (report only, after the commit): runs unit_screen.py on the source - '%' results with ppm-sized detection limits,
     same-sample results >= 300x apart, and one exact value repeated far above the element's median (a detection limit without its '<'). Nothing is
     changed; review the groups (many are partial-vs-total method differences) and fix only with source evidence.
  5. IMPOSSIBLE INTERCEPT -> drilling.intercepts.is_active = false (comment says why): same tests as rule 1 on the grade, with Au, Ag and PGE allowed up
     to 5 % (50,000 g/t) instead of being exempt.
Every rule writes the affected ids to qc_<source>_<rule>_<timestamp>.csv (rollback list). Rollback: rule 2 / 5 -> is_active = true; rules 1, 3, 4 ->
  result_status = 'DETECTED', use_in_statistics = true, dl_value = NULL, dl_source = NULL for the listed ids.
Rebuild the wide rows afterwards: python build_chem_wide.py <source>
Usage: python qc_results.py <SOURCE_SYSTEM> [--dry] [--max U=880000,U3O8=1000000]
  --max raises the 'unusual' limit (in ppm) for the listed analytes, for this run only - for a source whose samples are ore by design (e.g. Athabasca
  drill core through uranium ore).
"""
import os, sys, csv, datetime
import psycopg2

SRC = sys.argv[1]
DRY = "--dry" in sys.argv
P = SRC.lower()
R, K = f"geochem.analytical_results_{P}", f"geochem.result_classifications_{P}"
HERE = os.path.dirname(os.path.abspath(__file__))
STAMP = f"{datetime.datetime.now():%Y%m%d_%H%M%S}"
ENV = {}
for l in open(os.path.join(HERE, "..", ".env"), encoding="utf-8"):
    l = l.strip()
    if l and not l.startswith("#") and "=" in l:
        k, v = l.split("=", 1); ENV[k.strip()] = v.strip().strip('"').strip("'")
g = psycopg2.connect(host=ENV["LITHODAT_DB_HOST"], port=ENV["LITHODAT_DB_PORT"], dbname="interzona_cm", user=ENV["LITHODAT_DB_USER"], password=ENV["LITHODAT_DB_PASSWORD"])
c = g.cursor()
c.execute("SET statement_timeout = 0")
PPM = "CASE {u} WHEN '%' THEN 10000 WHEN 'ppb' THEN 0.001 ELSE 1 END"
PRECIOUS = "('Au','Ag','Pt','Pd','Rh','Ru','Ir','Os')"
OVERRIDE = {}
if "--max" in sys.argv:
    for part in sys.argv[sys.argv.index("--max") + 1].split(","):
        k, v = part.split("="); OVERRIDE[k.strip()] = float(v)
    print("plausible-max overrides for this run (ppm):", OVERRIDE, flush=True)
# the ceiling in ppm for rule 5
CEIL = "a.impossible_above_pct * 10000"


def save(rule, sql):
    c.execute(sql)
    rows = c.fetchall()
    path = os.path.join(HERE, f"qc_{P}_{rule}_{STAMP}.csv")
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f); w.writerow([d[0] for d in c.description]); w.writerows(rows)
    return [r[0] for r in rows], path


# 1. impossible, unusual and signed results: the shared check
sys.path.insert(0, HERE)
from result_limits import screen
found = screen(c, SRC, {k: v / 1e4 for k, v in OVERRIDE.items()})
for rule, head, rows in (("signed", ["result_id"], [(x,) for x in found["signed"]]), ("impossible", ["result_id"], [(x,) for x in found["impossible"]]),
                         ("unusual", ["result_id", "analyte", "unit", "package_id", "value"], found["unusual"])):
    with open(os.path.join(HERE, f"qc_{P}_{rule}_{STAMP}.csv"), "w", newline="", encoding="utf-8") as f: w = csv.writer(f); w.writerow(head); w.writerows(rows)

# 2. exact duplicates
ids, path = save("duplicate", f"""
SELECT result_id, sample_id, analyte_id, package_id, value FROM (
  SELECT r.*, row_number() OVER (PARTITION BY sample_id, analyte_id, package_id, value, qualifier_code, report_number, date_analysed ORDER BY result_id) AS rn
  FROM {R} r WHERE r.is_active) x WHERE rn > 1""")
c.execute(f"UPDATE {R} SET is_active = false WHERE result_id = ANY(%s)", (ids,))
print("2 exact duplicates -> inactive:", c.rowcount, path, flush=True)

# 3. detected value below its own detection limit
ids, path = save("below_own_dl", f"""
SELECT r.result_id, r.value, r.lower_detection_limit FROM {R} r JOIN {K} k USING (result_id)
WHERE r.is_active AND k.result_status = 'DETECTED' AND r.lower_detection_limit IS NOT NULL AND r.value < r.lower_detection_limit * 0.999""")
c.execute(f"""UPDATE geochem.result_classifications k SET result_status = 'BELOW_DL_PROBABLE', use_in_statistics = false, dl_value = r.lower_detection_limit,
              dl_source = 'REPORTED_LDL' FROM {R} r WHERE k.source_system = %s AND k.result_id = r.result_id AND r.result_id = ANY(%s)""", (SRC, ids))
print("3 value below own detection limit -> BELOW_DL_PROBABLE:", c.rowcount, path, flush=True)

# 4. low oxide totals
ids, path = save("low_total", f"""
SELECT r.result_id, r.sample_id, r.value FROM {R} r JOIN geochem.analytes a USING (analyte_id) JOIN {K} k USING (result_id)
WHERE r.is_active AND k.result_status = 'DETECTED' AND a.analyte_code = 'Sum' AND r.unit_code = '%' AND r.value < 90""")
c.execute("UPDATE geochem.result_classifications SET result_status = 'SUSPECT', use_in_statistics = false WHERE source_system = %s AND result_id = ANY(%s)", (SRC, ids))
print("4 oxide total below 90 % -> Sum SUSPECT:", c.rowcount, path, flush=True)

# 5. impossible intercepts
ids, path = save("intercept_impossible", f"""
SELECT i.intercept_id, a.analyte_code, i.unit_code, i.grade FROM drilling.intercepts i JOIN geochem.analytes a USING (analyte_id)
WHERE i.source_system = '{SRC}' AND i.is_active AND i.grade IS NOT NULL AND (
  (i.unit_code = '%' AND i.grade > 100) OR (i.unit_code = 'ppm' AND i.grade > 1000000)
  OR (a.is_element AND a.analyte_code NOT IN ('C','S') AND i.grade * {PPM.format(u='i.unit_code')} >= 990000)
  OR (a.analyte_code IN {PRECIOUS} AND i.grade * {PPM.format(u='i.unit_code')} > 50000)
  OR ((a.is_element OR a.is_oxide) AND a.impossible_above_pct IS NOT NULL AND a.analyte_code NOT IN {PRECIOUS}
      AND i.grade * {PPM.format(u='i.unit_code')} > {CEIL}))""")
c.execute("""UPDATE drilling.intercepts SET is_active = false,
               comments = concat_ws('; ', comments, 'QC: grade physically implausible (likely a unit or element error in the source); not used')
             WHERE intercept_id = ANY(%s)""", (ids,))
print("5 impossible intercepts -> inactive:", c.rowcount, path, flush=True)

c.execute(f"SELECT k.result_status, k.use_in_statistics, r.is_active, count(*) FROM {R} r JOIN {K} k USING (result_id) GROUP BY 1,2,3 ORDER BY 4 DESC")
print(c.fetchall())
if DRY:
    g.rollback(); print("DRY RUN - rolled back")
else:
    g.commit(); print("COMMITTED")
g.close()
# Rule 6: unit and placeholder screen, report only (reads the committed state; after --dry it shows the state before this run's rules).
import subprocess
print("6 unit / placeholder screen (report only):", flush=True)
subprocess.run([sys.executable, os.path.join(HERE, "unit_screen.py"), SRC], check=False)
print("   -> review any A, B or C groups above before building the wide rows; fix only with source evidence (see fix_mrt_unit_labels.py, fix_qc_tl_vic_mn.py).")
