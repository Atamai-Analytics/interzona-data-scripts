"""Second tungsten pass for AUSTRALIA_WA_WACHEM (run after load_wa_wachem_20261227.py): marks SUSPECT, values unchanged.
 A: six batches whose typical rock W is 85-550 ppm in ordinary rocks with low Sn / Mo / Bi, although the preparation code does not name a carbide mill.
 B: other rock or drill samples with W over 50 ppm whose mill is not recorded.
Kept: high W where a clean mill is recorded (e.g. pegmatite 178617, carbonatite 245377). Regolith is not touched.
Usage: --dry | --apply | --undo ; then build_chem_wide.py AUSTRALIA_WA_WACHEM"""
import sys
from load_gbase_grids_20261222 import connect
g, c = connect(); T, S = "geochem.analytical_results_australia_wa_wachem", "geochem.result_classifications_australia_wa_wachem"
A = ["PH10193781", "gs07082014", "gs06052014", "gs24032014", "gs2002082012", "gs04072024"]
WA, WB = "W likely added in milling (batch-wide high W in ordinary rocks; 2nd pass)", "W over 50 ppm and mill not recorded: may be added in milling (2nd pass)"
if "--undo" in sys.argv:
    c.execute(f"UPDATE {S} k SET result_status='DETECTED', use_in_statistics=true FROM {T} r WHERE r.result_id=k.result_id AND r.result_comment = ANY(%s)", ([WA, WB],)); print("status", c.rowcount)
    c.execute(f"UPDATE {T} SET result_comment=NULL WHERE result_comment = ANY(%s)", ([WA, WB],)); g.commit(); print("undone", c.rowcount); sys.exit()
c.execute(f"""CREATE TEMP TABLE f ON COMMIT DROP AS SELECT r.result_id, r.value, CASE WHEN r.report_number = ANY(%s) THEN %s ELSE %s END why FROM {T} r JOIN {S} k USING (result_id) JOIN geochem.samples s USING (sample_id)
  WHERE r.analyte_name = 'Tungsten' AND k.use_in_statistics AND s.sample_type_local NOT LIKE 'Regol%%'
    AND (r.report_number = ANY(%s) OR (r.value > 50 AND coalesce(substring(s.sample_number_alt from 'M([0-9A-Z])S'), 'U') = 'U'))""", (A, WA, WB, A))
c.execute("SELECT why, count(*), min(value), max(value) FROM f GROUP BY 1"); print(*c.fetchall(), sep="\n")
c.execute("SELECT count(*) FROM f"); n = c.fetchone()[0]
c.execute(f"UPDATE {S} k SET result_status='SUSPECT', use_in_statistics=false FROM f WHERE f.result_id=k.result_id"); assert c.rowcount == n
c.execute(f"UPDATE {T} r SET result_comment=f.why FROM f WHERE f.result_id=r.result_id"); assert c.rowcount == n
if "--apply" in sys.argv: g.commit(); print("APPLIED", n)
else: g.rollback(); print("DRY", n)
