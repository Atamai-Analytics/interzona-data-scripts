"""Sherritt operating figures: nickel, cobalt and mixed-sulphide rows say 'Fort Site 100%', which only applies to fertilizer (and spending). The metal is all from the
Moa Joint Venture at 50% (2025: 12,620 t here, 25,240 t on a 100% basis in the same report, p22). Wording only, no figure changes.
Usage: python -X utf8 fix_sherritt_basis_20261230.py --dry | --apply"""
import sys
from load_gbase_grids_20261222 import connect
assert sys.argv[1:] in (["--dry"], ["--apply"]), __doc__
g, c = connect(); W = "created_by='claude_sherritt_fin_20261230' AND asset_name LIKE 'Moa%'"
c.execute(f"SELECT count(*), sum(value) FROM financials.operating_metrics WHERE {W}"); before = c.fetchone()
c.execute(f"UPDATE financials.operating_metrics SET basis = replace(basis, '50%% of the Moa Joint Venture; Fort Site 100%%', '50%% of the Moa Joint Venture') WHERE {W.replace('%', '%%')} AND commodity <> 'Fertilizer' AND metric <> 'capex_sustaining' AND basis LIKE '%%Fort Site 100%%'", ()) ; print("rows reworded", c.rowcount)
c.execute(f"SELECT count(*), sum(value) FROM financials.operating_metrics WHERE {W}"); assert c.fetchone() == before
c.execute(f"SELECT commodity, metric, count(*), max(basis) FROM financials.operating_metrics WHERE {W} GROUP BY 1,2 ORDER BY 1,2"); [print(*r, sep=" | ") for r in c.fetchall()]
if sys.argv[1] == "--apply": g.commit(); print("SAVED")
else: g.rollback(); print("TRIAL ONLY: nothing saved")
