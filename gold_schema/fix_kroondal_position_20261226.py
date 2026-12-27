"""Kroondal Platinum Mine, South Africa (occurrence 1198888): the USGS Africa GIS gives its latitude without the minus sign, so it was plotted in Egypt.
Latitude 25.707186 -> -25.707186; the water-risk basin is looked up again. Noticed in the correction notes of the Lenga Maps Africa file (26 Dec 2026).
Afterwards: python load_ucdp_ged_20261214.py --derive.     python -X utf8 fix_kroondal_position_20261226.py --dry | (none) | --undo"""
import sys
from load_gbase_grids_20261222 import connect
ID, LON, LAT = 1198888, 27.356989, 25.707186
NOTE = " | Position corrected 26 Dec 2026: the source gives the latitude without its minus sign (25.707186), which placed the mine in Egypt."
g, c = connect(); undo = "--undo" in sys.argv; a, b = (-LAT, LAT) if undo else (LAT, -LAT)
c.execute("""UPDATE core.occurrences SET geom = ST_SetSRID(ST_MakePoint(%s,%s),4326), comments = CASE WHEN %s THEN replace(comments,%s,'') ELSE comments || %s END,
             modified_by='fix_kroondal_position_20261226', modified_date=now() WHERE occurrence_id=%s AND name='Kroondal Platinum Mine' AND abs(ST_Y(geom)-%s)<1e-6 AND abs(ST_X(geom)-%s)<1e-6""", (LON, b, undo, NOTE, NOTE, ID, a, LON)); assert c.rowcount == 1
c.execute("DELETE FROM core.occurrence_water_risk WHERE occurrence_id=%s", (ID,))
c.execute("""INSERT INTO core.occurrence_water_risk (occurrence_id,string_id,pfaf_id) SELECT o.occurrence_id,u.string_id,u.pfaf_id FROM core.occurrences o JOIN core.water_risk_units u ON ST_Intersects(u.geom,o.geom)
             WHERE o.occurrence_id=%s ORDER BY u.string_id LIMIT 1 RETURNING string_id""", (ID,)); print("basin", c.fetchall())
c.execute("SELECT name,country_name,lat,lon FROM core.occurrences WHERE occurrence_id=%s", (ID,)); print(c.fetchone())
if "--dry" in sys.argv: g.rollback(); print("DRY")
else: g.commit(); print("COMMITTED")
