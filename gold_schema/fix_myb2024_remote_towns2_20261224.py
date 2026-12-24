"""Move the remaining USGS Minerals Yearbook 2024 mines from a nearby town to their own site (24 Dec 2026): 11 listings 47-60 km off, and Nifty (196 km).

Same method, decision types and safeguards as fix_myb2024_state_review_20261223.py; decisions in data/myb2024_remote_town_decisions2_20261224.csv.
  python fix_myb2024_remote_towns2_20261224.py --dry | (none) | --undo      then the four rebuilds listed in that script
"""
import csv, os
import fix_myb2024_state_review_20261223 as m

m.TAG = "fix_myb2024_remote_towns2_20261224"
m.DATE = "24 Dec 2026"
m.BAK = "core.occurrences_position_bak_20261224"
m.LINKS = {t: b.replace("_review_", "_remote2_").replace("20261223", "20261224") for t, b in m.LINKS.items()}
m.ROWS = list(csv.DictReader(open(os.path.join(m.HERE, "data", "myb2024_remote_town_decisions2_20261224.csv"), encoding="utf-8")))
m.IDS = m.LINKED = [int(r["occurrence_id"]) for r in m.ROWS]

if __name__ == "__main__":
    g, c = m.connect()
    (m.undo if m.UNDO else m.apply)(c)
    if m.DRY: g.rollback(); print("DRY - rolled back")
    else: g.commit(); print("COMMITTED")
