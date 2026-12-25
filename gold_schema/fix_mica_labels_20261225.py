"""markets.mcs_us_statistics, mica chapter: USGS prints two blocks (scrap and flake; sheet) with the same row names, so imports, exports, consumption, reliance
and 'sold or used' could not be told apart. Prefix the detail with the block, in the order USGS prints them (16 rows a year: 9 scrap and flake, 7 sheet).
Run after load_mcs_us_20261223.py and before load_mcs2025_us_2020.py.   python -X utf8 fix_mica_labels_20261225.py [--dry] | --undo"""
import sys
from load_gbase_grids_20261222 import connect
CH, NAMES = "MICA (NATURAL)", ("Sold or used", "Imports", "Exports", "Consumption, apparent", "Net import reliance as a percentage of apparent consumption", "Production: Sold or used", "Production: Ground")
con, c = connect()
if "--undo" in sys.argv:
    c.execute("UPDATE markets.mcs_us_statistics SET detail=regexp_replace(detail,'^(Scrap and flake|Sheet): ','') WHERE chapter=%s AND data_year>2020", (CH,)); print("restored", c.rowcount); con.commit(); sys.exit()
c.execute("SELECT source_row,data_year,detail,value FROM markets.mcs_us_statistics WHERE chapter=%s AND data_year>2020 ORDER BY source_row", (CH,)); R = c.fetchall()
assert len(R) == 80 and [r[0] for r in R] == list(range(R[0][0], R[0][0] + 80)); n = 0
for i, (row, yr, d, v) in enumerate(R):
    assert yr == 2021 + i // 16, (row, yr)
    if d in NAMES:
        block = "Scrap and flake" if i % 16 < 9 else "Sheet"
        if d.startswith("Net import"): assert (v == 100) == (block == "Sheet"), (row, v)   # sheet mica is 100% imported
        c.execute("UPDATE markets.mcs_us_statistics SET detail=%s WHERE source_row=%s", (f"{block}: {d}", row)); n += 1
c.execute("SELECT count(*) FROM (SELECT 1 FROM markets.mcs_us_statistics WHERE data_year>2020 GROUP BY chapter,commodity,statistic,detail,unit,data_year HAVING count(*)>1) x"); assert c.fetchone()[0] == 0
print("relabelled", n); con.rollback() if "--dry" in sys.argv else con.commit()
