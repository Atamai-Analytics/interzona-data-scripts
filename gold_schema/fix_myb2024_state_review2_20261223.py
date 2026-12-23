"""Second review of USGS Minerals Yearbook 2024 town positions (23 Dec 2026): every facility tested against the official area of its published state.

Same method, decision types and safeguards as fix_myb2024_state_review_20261223.py; decisions in data/myb2024_state_decisions2_20261223.csv.
  python fix_myb2024_state_review2_20261223.py --dry | (none) | --undo      then the four rebuilds listed in that script
"""
import csv, os
import fix_myb2024_state_review_20261223 as m

m.TAG = "fix_myb2024_state_review2_20261223"
m.BAK = "core.occurrences_position_bak_20261223c"
m.LINKS = {t: b.replace("_review_", "_review2_") for t, b in m.LINKS.items()}
m.ROWS = [r for r in csv.DictReader(open(os.path.join(m.HERE, "data", "myb2024_state_decisions2_20261223.csv"), encoding="utf-8")) if r["decision"] != "KEEP"]
m.IDS = [int(r["occurrence_id"]) for r in m.ROWS]
m.LINKED = [int(r["occurrence_id"]) for r in m.ROWS if r["decision"] != "REGIONAL"]

if __name__ == "__main__":
    g, c = m.connect()
    (m.undo if m.UNDO else m.apply)(c)
    if m.DRY: g.rollback(); print("DRY - rolled back")
    else: g.commit(); print("COMMITTED")
