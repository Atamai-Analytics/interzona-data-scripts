"""Whole-operation (100% basis) finished nickel and cobalt, as printed in the outlook tables of Sherritt's 2018-2025 reports, next to the share figures
already stored (same approach as Kazatomprom). 2015-2017 reports were not found to print them, so they are not added. Checked: Moa share = 50%, Ambatovy = 12%.
Usage: python -X utf8 add_sherritt_100pct_20261230.py --dry | --apply | --undo"""
import re, sys, datetime
from load_gbase_grids_20261222 import connect
MODE = sys.argv[1] if sys.argv[1:] in (["--dry"], ["--apply"], ["--undo"]) else sys.exit(__doc__); TAG = "claude_sherritt_100pct_20261230"
MOA = {2018: (20, 30708, 3234), 2019: (21, 33108, 3376), 2020: (24, 31506, 3370), 2021: (19, 31184, 3526), 2022: (39, 32268, 3368), 2023: (29, 28672, 2876), 2024: (31, 30331, 3206), 2025: (22, 25240, 2728)}
AMB = {2018: (20, 33183, 2850), 2019: (21, 33733, 2900)}
g, c = connect()
def undo(): c.execute("DELETE FROM financials.operating_metrics WHERE created_by=%s", (TAG,)); return c.rowcount
if MODE == "--undo": print("removed", undo()); g.commit(); sys.exit()
c.execute("SELECT count(*) FROM financials.operating_metrics WHERE created_by=%s", (TAG,)); assert c.fetchone()[0] == 0
c.execute("SELECT document_id,title FROM docs.documents WHERE company_id=575 AND title LIKE 'Sherritt International Corporation - Annual Report%'"); doc = {int(re.search(r"Report (\d{4})", t)[1]): i for i, t in c.fetchall()}
n = 0
for asset, name, share, T in (("Moa Joint Venture and Fort Site", "Moa Joint Venture", .5, MOA), ("Ambatovy", "Ambatovy", .12, AMB)):
    for y, (p, ni, co) in T.items():
        for com, v in (("Nickel", ni), ("Cobalt", co)):
            end = datetime.date(y, 12, 31)
            c.execute("SELECT value FROM financials.operating_metrics WHERE company_id=575 AND asset_name=%s AND commodity=%s AND metric='production' AND period_end_date=%s", (asset, com, end)); s = c.fetchall(); assert len(s) == 1 and abs(float(s[0][0]) - v * share) <= 1, (asset, y, com, s, v)
            c.execute("SELECT count(*) FROM docs.document_chunks WHERE document_id=%s AND content LIKE %s", (doc[y], f"%{v:,}%")); assert c.fetchone()[0], (y, v)
            c.execute("""INSERT INTO financials.operating_metrics (company_id,period_end_date,period_type,asset_name,commodity,metric,value,unit,basis,source_document_id,page_number,source_note,extraction_confidence,created_by)
              VALUES (575,%s,'FY',%s,%s,'production',%s,'tonnes',%s,%s,%s,%s,'high',%s)""", (end, asset, com, v, f"finished {com.lower()}; whole operation: 100% of {name}", doc[y], p, f"Management's discussion and analysis, outlook table, {y} report", TAG)); n += 1
print("rows added", n, "- all match Sherritt's share and appear in the loaded report text")
if MODE == "--apply": g.commit(); print("SAVED")
else: assert undo() == n; g.rollback(); print("undo tested; TRIAL ONLY: nothing saved")
