"""Paladin operating results, year to 30 June 2026 (Langer Heinrich, 100% basis) into financials.operating_metrics, beside the 2025 rows.
Also adds the short name (SMCC) to one Kazatomprom mine, so a search by that name finds it.
--dry = trial, --run = save, --undo = remove."""
import re, sys
import pymupdf
from load_gbase_grids_20261222 import connect
MODE = sys.argv[1] if len(sys.argv) > 1 else "--dry"; assert MODE in ("--dry", "--run", "--undo")
TAG = "paladin_opmetrics_20261231"; g, c = connect()
OLD, NEW = "JV South Mining Chemical Company", "JV South Mining Chemical Company (SMCC)"
if MODE == "--undo": c.execute("UPDATE core.mine_production_sites SET name=%s WHERE site_id='KAP-SMCC'", (OLD,)); c.execute("DELETE FROM financials.operating_metrics WHERE created_by=%s", (TAG,)); print("removed", c.rowcount); g.commit(); sys.exit()
c.execute("SELECT document_id, file_path FROM docs.documents WHERE created_by='claude_report_summaries_uranium2_20261231'"); (doc, path), = c.fetchall()
p = re.sub(r"\s+", " ", pymupdf.open(path)[20].get_text())
ROWS = [("production", 4.82, "million lb U3O8", "Langer Heinrich mine production, 100% basis (Paladin owns 75%)", "produced Mlb 4.82"),
        ("sales_volume", 4.35, "million lb U3O8", "100% basis", "sold Mlb 4.35"),
        ("average_realised_price", 70.0, "US$/lb U3O8", None, "US$/lb 70.0"),
        ("unit_cost_total", 43.3, "US$/lb U3O8", "average cost of production (company non-IFRS measure)", "US$/lb 43.3")]
c.execute("SELECT count(*) FROM financials.operating_metrics WHERE company_id=16 AND period_end_date='2026-06-30'"); assert c.fetchone()[0] == 0, "already there"
for m, v, u, b, s in ROWS:
    assert s in p, s
    c.execute("""INSERT INTO financials.operating_metrics (company_id, period_end_date, period_type, asset_name, commodity, metric, value, unit, basis, source_document_id, page_number, source_note, extraction_confidence, created_by, is_active)
                 VALUES (16,'2026-06-30','FY','Langer Heinrich','Uranium (U3O8)',%s,%s,%s,%s,%s,19,'Paladin Energy Annual Report 2026, LHM summary table','high',%s,true)""", (m, v, u, b, doc, TAG))
c.execute("SELECT metric, unit, max(value) FILTER (WHERE period_end_date='2025-06-30'), max(value) FILTER (WHERE period_end_date='2026-06-30') FROM financials.operating_metrics WHERE company_id=16 AND is_active GROUP BY 1,2 ORDER BY 1"); [print(r) for r in c.fetchall()]
c.execute("UPDATE core.mine_production_sites SET name=%s WHERE site_id='KAP-SMCC' AND name=%s RETURNING site_id, name", (NEW, OLD)); assert c.rowcount == 1; print("renamed", c.fetchone())
if MODE == "--run": g.commit(); print("SAVED")
else: g.rollback(); print("TRIAL RUN: nothing saved")
