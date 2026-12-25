"""Links USGS mines and plants to company records (25 Dec 2026, approved by the user after reviewing company_site_links_20261225.xlsx).
Sets core.occurrence_ownership.company_id on 750 rows whose owner name is the company itself (link_basis 'same_company') or a unit carrying its name
('subsidiary'). Owner names, shares and years stay as published. data/company_site_links_20261225.csv holds every reviewed row, including those left
unlinked (joint ventures, sites believed sold, parents without a record, different companies). Earlier links keep link_basis NULL.
  python -X utf8 link_company_sites_20261225.py --dry | (none) | --undo"""
import csv, os, sys
from psycopg2.extras import execute_values
from load_gbase_grids_20261222 import connect
sys.stdout.reconfigure(encoding="utf-8")
HERE = os.path.dirname(os.path.abspath(__file__)); BASIS = {"SAME": "same_company", "SUBSIDIARY": "subsidiary"}
R = [r for r in csv.DictReader(open(f"{HERE}/data/company_site_links_20261225.csv", encoding="utf-8")) if r["decision"] in BASIS]
assert len(R) == 750 and len({r["ownership_id"] for r in R}) == 750
con, c = connect(); c.execute("SET lock_timeout='15s'")
c.execute("CREATE TEMP TABLE m(ownership_id bigint PRIMARY KEY, company_id int, owner_name text, occurrence_id int, basis text)")
execute_values(c, "INSERT INTO m VALUES %s", [(r["ownership_id"], r["company_id"], r["owner_name"], r["occurrence_id"], BASIS[r["decision"]]) for r in R], page_size=1000)
count = "SELECT count(*), count(company_id), count(DISTINCT company_id) FROM core.occurrence_ownership WHERE is_active"
c.execute(count); before = c.fetchone()
if "--undo" in sys.argv:
    c.execute("UPDATE core.occurrence_ownership o SET company_id=NULL, link_basis=NULL FROM m WHERE o.ownership_id=m.ownership_id AND o.company_id=m.company_id AND o.link_basis=m.basis"); print("unlinked", c.rowcount)
else:
    c.execute("ALTER TABLE core.occurrence_ownership ADD COLUMN IF NOT EXISTS link_basis text CHECK (link_basis IN ('same_company','subsidiary'))")
    c.execute("COMMENT ON COLUMN core.occurrence_ownership.link_basis IS 'How company_id was matched: same_company = the owner name is the company; subsidiary = a unit carrying its name; NULL = links made before 25 Dec 2026 (parent or former name)'")
    c.execute("""UPDATE core.occurrence_ownership o SET company_id=m.company_id, link_basis=m.basis FROM m JOIN core.companies k ON k.company_id=m.company_id
                 WHERE o.ownership_id=m.ownership_id AND o.company_id IS NULL AND o.is_active AND o.owner_name=m.owner_name AND o.occurrence_id=m.occurrence_id""")
    assert c.rowcount == 750, c.rowcount
c.execute(count); after = c.fetchone(); print("active rows, linked rows, companies:", before, "->", after); assert before[0] == after[0]
if "--dry" in sys.argv: con.rollback(); print("DRY - rolled back")
else: con.commit(); print("COMMITTED")
