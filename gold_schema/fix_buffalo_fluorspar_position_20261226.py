"""Buffalo Fluorspar, South Africa (occurrence 467865, MRDS 10183060): the source position (65.69526, -65.68813) is in the Canadian Arctic and holds no usable
latitude or longitude. Moved to occurrence 376587 'Buffalo Fluorspar Mine' (MRDS 10079240, quality A), which describes the same mine; a third record, 488578
'Buffalo Mine' (its processing plant), is within 1 km of that point. position_accuracy UNRELIABLE -> SNAPPED; water-risk basin looked up.
Afterwards: python load_ucdp_ged_20261214.py --derive.     python -X utf8 fix_buffalo_fluorspar_position_20261226.py --dry | (none) | --undo"""
import sys
from load_gbase_grids_20261222 import connect
ID, SRC, OLD = 467865, 376587, (-65.68813, 65.69526)
NOTE = (" | Position corrected 26 Dec 2026: the source position (65.69526, -65.68813) is in the Canadian Arctic. Moved to the position of occurrence 376587 "
        "'Buffalo Fluorspar Mine' (USGS MRDS 10079240); the two records describe the same mine.")
g, c = connect(); undo = "--undo" in sys.argv
if undo:
    c.execute("""UPDATE core.occurrences SET geom=ST_SetSRID(ST_MakePoint(%s,%s),4326), comments=replace(comments,%s,''), position_accuracy='UNRELIABLE',
                 modified_by='fix_buffalo_undo', modified_date=now() WHERE occurrence_id=%s AND position_accuracy='SNAPPED'""", (*OLD, NOTE, ID))
else:
    c.execute("""UPDATE core.occurrences o SET geom=s.geom, comments=o.comments||%s, position_accuracy='SNAPPED', modified_by='fix_buffalo_fluorspar_position_20261226', modified_date=now()
                 FROM core.occurrences s WHERE s.occurrence_id=%s AND s.name='Buffalo Fluorspar Mine' AND o.occurrence_id=%s AND o.name='Buffalo Fluorspar'
                 AND abs(ST_Y(o.geom)-%s)<1e-4 AND abs(ST_X(o.geom)-%s)<1e-4""", (NOTE, SRC, ID, OLD[1], OLD[0]))
assert c.rowcount == 1
c.execute("DELETE FROM core.occurrence_water_risk WHERE occurrence_id=%s", (ID,))
if not undo:
    c.execute("INSERT INTO core.occurrence_water_risk (occurrence_id,string_id,pfaf_id) SELECT %s,string_id,pfaf_id FROM core.occurrence_water_risk WHERE occurrence_id=%s RETURNING string_id", (ID, SRC)); print("basin", c.fetchall())
c.execute("SELECT name,country_name,lat,lon,position_accuracy FROM core.occurrences WHERE occurrence_id=%s", (ID,)); print(c.fetchone())
if "--dry" in sys.argv: g.rollback(); print("DRY")
else: g.commit(); print("COMMITTED")
