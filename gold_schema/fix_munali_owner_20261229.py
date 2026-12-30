"""Munali nickel mine, Zambia (occurrence 508949): USGS 2017 names the listed Jinchuan International as owner. Its own January 2024 presentation leaves Munali out of its structure chart (p. 5)
and shows it in the global operations section with its parent's projects (p. 27); USGS 2014 names Jin Tuo Investments, a Jinchuan unit, as the party that leased it to Consolidated Nickel Mines.
Moves the company link from the listed company (703) to Jinchuan Group (702), on the Jin Tuo row, and adds notes. Published names, shares and years stay as they are.
  python -X utf8 fix_munali_owner_20261229.py --dry | --apply | --undo      (then build_knowledge_graph.py)"""
import json, os, sys
from load_gbase_grids_20261222 import connect
MODE = [a for a in sys.argv[1:] if a in ("--dry", "--apply", "--undo")]; assert len(MODE) == 1, __doc__
MODE = MODE[0]; BAK = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data", "munali_before_20261229.json"); OCC, GROUP, LISTED = 508949, 702, 703
DECK = "https://www.jinchuan-intl.com/pdf/presentation/2023IRP_EN.pdf"; NEWS = "https://makanday.org/new-hope-for-closed-munali-nickel-mine/"
USGS = "https://d9-wret.s3.us-west-2.amazonaws.com/assets/palladium/production/mineral-pubs/country/2014/myb3-2014-za.pdf"
CLOSED = "The mine closed in July 2025; no restart had been confirmed when we checked in December 2026."
OWN = f"Appears to belong to the parent, Jinchuan Group, not to the listed Jinchuan International: the listed company's January 2024 presentation leaves Munali out of its own structure chart. {CLOSED} Sources: {DECK} and {NEWS}"
TUO = f"Jin Tuo Investments is a Jinchuan company that leased the mine to Consolidated Nickel Mines for ten years in May 2014. {CLOSED} Sources: {USGS} and {NEWS}"
CNM = f"Consolidated Nickel Mines ran the mine under a ten-year lease signed with Jinchuan in May 2014, through its subsidiary Mabiza Resources; it was the operator, not the owner of the mine. {CLOSED} Sources: {USGS} and {NEWS}"
NEW = {11290: (GROUP, "subsidiary", TUO), 11291: (None, None, OWN), 11292: (None, None, CNM), 11293: (None, None, CNM)}; IDS = sorted(NEW)
OLD = {11290: "Jin Tuo Investments Ltd.", 11291: "Jinchuan Group International Resources Co. Ltd.", 11292: "Consolidated Nickel Mines Ltd.", 11293: "Consolidated Nickel Mines Ltd."}
con, c = connect(); c.execute("SET lock_timeout = '10s'"); c.execute("SET statement_timeout = '60s'")
def look(): c.execute("SELECT ownership_id, owner_name, company_id, link_basis, link_note FROM core.occurrence_ownership WHERE ownership_id = ANY(%s) AND occurrence_id = %s AND is_active ORDER BY 1", (IDS, OCC)); return [list(r) for r in c.fetchall()]
def put(rows):
    for i, k, b, n in rows: c.execute("UPDATE core.occurrence_ownership SET company_id = %s, link_basis = %s, link_note = %s WHERE ownership_id = %s", (k, b, n, i)); assert c.rowcount == 1
def sites(k): c.execute("SELECT count(DISTINCT occurrence_id) FROM core.occurrence_ownership WHERE company_id = %s AND is_active", (k,)); return c.fetchone()[0]
def undo(b): put([(r[0], *r[2:]) for r in b])
if MODE == "--undo": undo(json.load(open(BAK, encoding="utf-8"))); con.commit(); sys.exit("restored")
start = look(); assert {r[0]: r[1] for r in start} == OLD and [r[2] for r in start] == [None, LISTED, None, None] and all(r[4] is None for r in start), start
if MODE == "--apply": json.dump(start, open(BAK, "x", encoding="utf-8"), ensure_ascii=False)
s0 = (sites(GROUP), sites(LISTED)); put([(i, *NEW[i]) for i in IDS]); print("own sites, Jinchuan Group and Jinchuan International:", s0, "->", (sites(GROUP), sites(LISTED))); print(*look(), sep="\n")
if MODE == "--apply": con.commit(); print("SAVED")
else: undo(start); print("undo tested:", look() == start); con.rollback(); print("practice run, nothing saved")
