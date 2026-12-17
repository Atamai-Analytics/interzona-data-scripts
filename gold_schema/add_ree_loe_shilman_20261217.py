"""Adds REE as a SECONDARY commodity of Loe Shilman (occurrence 1222830, Khyber District, Pakistan), 2026-12-17.
Basis: the carbonatite is reported to carry REE (with Nb, U, Th) - Mateen et al. 1995, as cited in library doc 1052 (Ahmad, unreviewed review);
the USGS SW Asia record lists only phosphate rock and Sr. No grade or tonnage is known, so nothing goes into resource tables.
Usage: python add_ree_loe_shilman_20261217.py [--dry | --undo]
"""
import sys, psycopg2
from pathlib import Path
DRY, UNDO = "--dry" in sys.argv, "--undo" in sys.argv
OID, TAG = 1222830, "add_ree_loe_shilman_20261217"
NOTE = " | REE added as secondary commodity 2026-12-17 (reported in the literature, Mateen et al. 1995 via library doc 1052; no grade known)."
HERE = Path(__file__).resolve().parent
ENV = {k.strip(): v.strip().strip('"').strip("'") for k, v in (l.split("=", 1) for l in (HERE.parent / ".env").read_text(encoding="utf-8").splitlines() if "=" in l and not l.startswith("#"))}
g = psycopg2.connect(host=ENV["LITHODAT_DB_HOST"], port=ENV["LITHODAT_DB_PORT"], dbname="interzona_cm", user=ENV["LITHODAT_DB_USER"], password=ENV["LITHODAT_DB_PASSWORD"])
c = g.cursor()
c.execute("SELECT commodity_id FROM core.commodities WHERE commodity_name = 'REE'"); ree = c.fetchone()[0]
if UNDO:
    c.execute("DELETE FROM core.occurrence_commodities WHERE occurrence_id = %s AND created_by = %s", (OID, TAG)); print("removed", c.rowcount)
    c.execute("UPDATE core.occurrences SET comments = replace(comments, %s, '') WHERE occurrence_id = %s", (NOTE, OID)); print("note removed", c.rowcount)
else:
    c.execute("SELECT count(*) FROM core.occurrence_commodities WHERE occurrence_id = %s AND commodity_id = %s AND is_active", (OID, ree))
    assert c.fetchone()[0] == 0, "REE already listed"
    c.execute("INSERT INTO core.occurrence_commodities (occurrence_id, commodity_id, commodity_role, is_active, created_by, created_date) VALUES (%s,%s,'SECONDARY',true,%s,now())", (OID, ree, TAG))
    c.execute("UPDATE core.occurrences SET comments = coalesce(comments, '') || %s, modified_by = %s, modified_date = now() WHERE occurrence_id = %s", (NOTE, TAG, OID))
    print("added REE to", OID)
if DRY: g.rollback(); print("DRY - rolled back")
else: g.commit()
