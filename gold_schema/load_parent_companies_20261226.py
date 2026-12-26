"""Parent companies for Imerys, Mitsubishi Materials, Solvay, Orano, Nyrstar, Trafigura and Savannah Resources (26 Dec 2026, approved by the user after
reviewing parent_companies_review_20261226.xlsx). 7 new core.companies, new column core.companies.parent_company_id (9 existing subsidiaries + Nyrstar ->
Trafigura), clearer short names on 6 subsidiaries, and company_id on 153 core.occurrence_ownership rows. Owner names, shares and years stay as published,
except Gresik (Mitsubishi Materials 60.5% -> 33.98% since 30 June 2024). New column core.occurrence_ownership.link_note: why a row is unlinked, or what changed since. data/parent_companies_20261226.json also lists the 28 rows left
unlinked and why (sold sites, Arlit, joint-venture strings, name-alikes). Earlier links: link_company_sites_20261225.py.
  python -X utf8 load_parent_companies_20261226.py --dry | (none) | --undo      (then build_knowledge_graph.py)"""
import json, os, sys
from psycopg2.extras import execute_values
from load_gbase_grids_20261222 import connect
sys.stdout.reconfigure(encoding="utf-8")
D = json.load(open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "data", "parent_companies_20261226.json"), encoding="utf-8")); TAG = "parent_companies_20261226"
G_ID, G_OCC = 60293, 1225425
NOTES = [(x["ownership_id"], x["note"]) for x in D["links"] if x["note"] and x["ownership_id"] != 35690] + [(x["ownership_id"], x["reason"]) for x in D["left_unlinked"]]
assert len(D["links"]) == 153 == len({x["ownership_id"] for x in D["links"]}) and len(D["parents"]) == 7
g, c = connect(); c.execute("SET lock_timeout='15s'")
if "--undo" in sys.argv:
    c.execute("UPDATE core.occurrence_ownership SET company_id=NULL, link_basis=NULL WHERE ownership_id = ANY(%s) AND company_id IN (SELECT company_id FROM core.companies WHERE created_by=%s)", ([x["ownership_id"] for x in D["links"]], TAG)); print("unlinked", c.rowcount)
    c.execute("UPDATE core.occurrence_ownership SET share_pct=60.5 WHERE ownership_id=%s AND share_pct=33.98", (G_ID,)); c.execute("ALTER TABLE core.occurrence_ownership DROP COLUMN link_note")
    for s in D["subsidiaries"]: c.execute("UPDATE core.companies SET short_name=%s WHERE company_id=%s", (s["short_was"], s["company_id"]))
    c.execute("ALTER TABLE core.companies DROP COLUMN parent_company_id"); c.execute("DELETE FROM core.companies WHERE created_by=%s", (TAG,)); g.commit(); print("UNDONE"); sys.exit()
count = "SELECT count(*), count(company_id), count(DISTINCT company_id) FROM core.occurrence_ownership WHERE is_active"
c.execute(count); before = c.fetchone()
c.execute("ALTER TABLE core.companies ADD COLUMN parent_company_id integer REFERENCES core.companies(company_id) CHECK (parent_company_id <> company_id)")
c.execute("COMMENT ON COLUMN core.companies.parent_company_id IS 'The company that controls this one, where we hold a record for it. Filled for 10 companies on 26 Dec 2026 only (Imerys, Mitsubishi Materials, Solvay, Orano, Nyrstar, Trafigura, Savannah Resources groups): NULL does not mean independent.'")
c.execute("SELECT name, jurisdiction_id FROM core.jurisdictions WHERE level='COUNTRY'"); J = dict(c.fetchall()); ids = {}
for p in D["parents"]:
    c.execute("SELECT company_id FROM core.companies WHERE lower(name)=lower(%s) AND is_active", (p["name"],)); assert not c.fetchone(), p["name"]
    c.execute("INSERT INTO core.companies (name,short_name,ticker,exchange,isin,hq_jurisdiction_id,company_type,is_active,created_by,created_date) VALUES (%s,%s,%s,%s,%s,%s,%s,true,%s,now()) RETURNING company_id",
              (p["name"], p["short_name"], p["ticker"], p["exchange"], p["isin"], J[p["hq"]] if p["hq"] else None, p["company_type"], TAG)); ids[p["key"]] = c.fetchone()[0]
for s in D["subsidiaries"]:
    c.execute("UPDATE core.companies SET parent_company_id=%s, short_name=%s, modified_by=%s, modified_date=now() WHERE company_id=%s AND name=%s AND short_name IS NOT DISTINCT FROM %s", (ids[s["parent"]], s["short_now"], TAG, s["company_id"], s["name"], s["short_was"])); assert c.rowcount == 1, s
c.execute("UPDATE core.companies SET parent_company_id=%s WHERE company_id=%s", (ids["trafigura"], ids["nyrstar"]))
c.execute("CREATE TEMP TABLE m(ownership_id bigint PRIMARY KEY, company_id int, owner_name text, occurrence_id int, basis text)")
execute_values(c, "INSERT INTO m VALUES %s", [(x["ownership_id"], ids[x["parent"]], x["owner_name"], x["occurrence_id"], x["basis"]) for x in D["links"]])
c.execute("UPDATE core.occurrence_ownership o SET company_id=m.company_id, link_basis=m.basis FROM m WHERE o.ownership_id=m.ownership_id AND o.company_id IS NULL AND o.is_active AND o.owner_name=m.owner_name AND o.occurrence_id=m.occurrence_id"); assert c.rowcount == 153, c.rowcount
c.execute("UPDATE core.occurrence_ownership SET share_pct=33.98 WHERE ownership_id=%s AND occurrence_id=%s AND share_pct=60.5", (G_ID, G_OCC)); assert c.rowcount == 1
c.execute("ALTER TABLE core.occurrence_ownership ADD COLUMN link_note text")
c.execute("COMMENT ON COLUMN core.occurrence_ownership.link_note IS 'Interzona note on this ownership row (26 Dec 2026): why it is not linked to a company record (sold, control lost, different company), or what has changed since the data year. Not from USGS.'")
execute_values(c, "UPDATE core.occurrence_ownership o SET link_note=v.n FROM (VALUES %s) v(i,n) WHERE o.ownership_id=v.i", NOTES, page_size=500); assert c.rowcount == len(NOTES); print("notes", len(NOTES))
c.execute(count); after = c.fetchone(); print("active rows, linked rows, companies:", before, "->", after); assert before[0] == after[0] and after[1] == before[1] + 153
c.execute("""SELECT k.company_id, k.name, k.short_name, k.ticker, j.name, p.short_name, (SELECT count(DISTINCT occurrence_id) FROM core.occurrence_ownership w WHERE w.company_id=k.company_id AND w.is_active) FROM core.companies k
             LEFT JOIN core.companies p ON p.company_id=k.parent_company_id LEFT JOIN core.jurisdictions j ON j.jurisdiction_id=k.hq_jurisdiction_id WHERE k.created_by=%s OR k.parent_company_id IS NOT NULL ORDER BY 1""", (TAG,)); [print("  ", *x, sep=" | ") for x in c.fetchall()]
if "--dry" in sys.argv: g.rollback(); print("DRY - rolled back")
else: g.commit(); print("COMMITTED")
