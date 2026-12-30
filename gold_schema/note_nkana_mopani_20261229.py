"""Our own note on the two rows that name Konkola/Vedanta at Mopani's Nkana mine (occurrence 1199160, USGS 2024 data also lists Mopani there). Owner names and shares stay as published.
  python -X utf8 note_nkana_mopani_20261229.py --dry | --apply | --undo"""
import sys
from load_gbase_grids_20261222 import connect
MODE = [a for a in sys.argv[1:] if a in ("--dry", "--apply", "--undo")]; assert len(MODE) == 1, __doc__
IDS = [66176, 66177]; NOTE = ("Not a Konkola or Vedanta mine: USGS lists two operators on this entry, and the Nkana mine belongs to Mopani Copper Mines. Konkola Copper Mines has the separate Nkana refinery. "
    "Source: https://miningdataonline.com/property/1256/Mopani-Operation.aspx")
con, c = connect(); c.execute("SET lock_timeout = '10s'")
def look(): c.execute("SELECT ownership_id, owner_name, link_note FROM core.occurrence_ownership WHERE ownership_id = ANY(%s) AND occurrence_id = 1199160 AND is_active AND company_id IS NULL ORDER BY 1", (IDS,)); return c.fetchall()
def undo(): c.execute("UPDATE core.occurrence_ownership SET link_note = NULL WHERE ownership_id = ANY(%s) AND link_note = %s", (IDS, NOTE)); assert c.rowcount == 2
if MODE[0] == "--undo": undo(); con.commit(); sys.exit("notes removed")
start = look(); assert len(start) == 2 and all(r[2] is None for r in start), start
c.execute("UPDATE core.occurrence_ownership SET link_note = %s WHERE ownership_id = ANY(%s)", (NOTE, IDS)); assert c.rowcount == 2; print(*look(), sep="\n")
if MODE[0] == "--apply": con.commit(); print("SAVED")
else: undo(); print("undo tested:", look() == start); con.rollback(); print("practice run, nothing saved")
