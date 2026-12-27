"""Buffalo Fluorspar Mine, Limpopo (occurrence 376587): owner and history (26 Dec 2026, approved by the user).
Sallies Ltd. operator row (USGS 2024 list) switched off; Rooiberg Stone (Pty) Ltd added as 100% owner and operator as of 2015; notes on the site and its capacity row.
Status stays PRODUCER: a trader's undated page says it produces fluorspar; no dated source confirms it. Undo this before undoing the merge.
  python -X utf8 fix_buffalo_owner_20261226.py --dry | (none) | --undo      (then build_knowledge_graph.py)"""
import sys
from load_gbase_grids_20261222 import connect
ID, OWN, CAP, TAG = 376587, 63999, 42664, "fix_buffalo_owner_20261226"
GUIDE = "https://opac.geologie.ac.at/ais312/dokumente/rohstoffinformationen-22.pdf"; YB = "https://d9-wret.s3.us-west-2.amazonaws.com/assets/palladium/production/mineral-pubs/fluorspar/myb1-2012-fluor.pdf"; FO = "https://www.fluorone.com/buffalo-mine-south-africa"
OLDNOTE = f"Out of date: Fluormin sold the Buffalo project in 2012 (buyer not named), and it was 100% owned by Rooiberg Stone by 2015. Sources: {YB} ; {GUIDE}"
NEWNOTE = f"100% owner in 2015 (DERA and Council for Geoscience guide), after Fluormin sold the project in 2012. Fluorspar sales have been handled by FluorOne since 2017. Current output is not confirmed by a dated source. Sources: {GUIDE} ; {FO}"
CAPNOTE = "The same figure is the yearly output planned for a restart in the 2015 DERA / Council for Geoscience guide, so it may be a plan rather than actual output."
SITE = (" | HISTORY (checked 26 Dec 2026): the mine shut in 1994 (DERA / Council for Geoscience guide, 2015); the site was on care and maintenance from 2008 and was sold by Fluormin in 2012 "
        "(USGS 2012 Minerals Yearbook). In 2015 Rooiberg Stone owned it, was producing crushed stone and planned to restart fluorspar. A trader's undated page (FluorOne) says it now produces acid and "
        "metallurgical grade fluorspar; a company profile says this comes from reworking old slimes dams. Producing therefore means old tailings, not mining, and current output is not confirmed by a dated source. "
        f"The guide puts the north pit at 24 28 29 S, 28 39 19 E, about 0.7 km from this point. Sources: {GUIDE} ; {YB} ; {FO}")
g, c = connect(); c.execute("SET lock_timeout='15s'")
def one(q, a):
    c.execute(q, a); assert c.rowcount == 1, (c.rowcount, q[:60])
if "--undo" in sys.argv:
    c.execute("DELETE FROM core.occurrence_ownership WHERE created_by=%s", (TAG,))
    one("UPDATE core.occurrence_ownership SET is_active=true, link_note=NULL WHERE ownership_id=%s AND link_note=%s", (OWN, OLDNOTE))
    one("UPDATE core.facility_capacity SET capacity_notes=NULL WHERE facility_capacity_id=%s AND capacity_notes=%s", (CAP, CAPNOTE))
    one("UPDATE core.occurrences SET comments=replace(comments,%s,''), modified_by=%s, modified_date=now() WHERE occurrence_id=%s", (SITE, TAG + "_undo", ID))
else:
    one("UPDATE core.occurrence_ownership SET is_active=false, link_note=%s WHERE ownership_id=%s AND occurrence_id=%s AND is_active AND owner_name LIKE 'Sallies%%' AND link_note IS NULL", (OLDNOTE, OWN, ID))
    for role, pct in (("EQUITY_OWNER", 100), ("OPERATOR", None)):
        one("""INSERT INTO core.occurrence_ownership (occurrence_id,owner_name,ownership_role,share_pct,as_of_year,source_system,is_active,created_by,created_date,link_note)
               VALUES (%s,'Rooiberg Stone (Pty) Ltd',%s,%s,2015,'COMPANY_SALES_2026',true,%s,now(),%s)""", (ID, role, pct, TAG, NEWNOTE))
    one("UPDATE core.facility_capacity SET capacity_notes=%s WHERE facility_capacity_id=%s AND occurrence_id=%s AND capacity_notes IS NULL", (CAPNOTE, CAP, ID))
    one("UPDATE core.occurrences SET comments=comments||%s, modified_by=%s, modified_date=now() WHERE occurrence_id=%s AND is_active AND comments NOT LIKE '%%HISTORY (checked%%'", (SITE, TAG, ID))
c.execute("SELECT owner_name,ownership_role,share_pct,as_of_year,is_active FROM core.occurrence_ownership WHERE occurrence_id=%s ORDER BY 1", (ID,)); print(*c.fetchall(), sep="\n")
c.execute("SELECT annual_capacity,facility_status,capacity_notes FROM core.facility_capacity_published WHERE occurrence_id=%s", (ID,)); print(c.fetchall())
if "--dry" in sys.argv: g.rollback(); print("DRY")
else: g.commit(); print("COMMITTED")
