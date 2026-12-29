"""GLEIF (CC0; terms accepted by the user for Interzona.ai LLC on 29 Dec 2026): LEI codes for the 241 sure matches and the head-office COUNTRY for 128 companies that had none. User approved 29 Dec 2026.
Input is the reviewed trial list data/gleif_match_trial_20261229.csv (gleif_match_dryrun.py), status SURE only. Existing values are never overwritten. Addresses are not loaded: many are old or a registration office.
Rare Element Resources gets its LEI but no country (GLEIF's Vancouver address looks out of date).
  python -X utf8 load_gleif_companies_20261229.py --dry | --apply | --undo"""
import collections, csv, json, os, sys
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
from load_gbase_grids_20261222 import connect
from psycopg2.extras import execute_values
MODE = [a for a in sys.argv[1:] if a in ("--dry", "--apply", "--undo")]; assert len(MODE) == 1, __doc__
MODE = MODE[0]; TAG = "gleif_companies_20261229"; SRC = "GLEIF_LEI"; BAK = os.path.join(HERE, "data", "gleif_companies_before_20261229.json")
g, c = connect(); c.execute("SET statement_timeout = '60s'"); c.execute("SET lock_timeout = '10s'")
def one(q, a=()): c.execute(q, a); return c.fetchone()[0]
if MODE == "--undo":
    for i, mb, md in json.load(open(BAK)): c.execute("UPDATE core.companies SET hq_jurisdiction_id = NULL, modified_by = %s, modified_date = %s WHERE company_id = %s AND modified_by = %s", (mb, md, i, TAG))
    c.execute("DELETE FROM core.external_ids WHERE entity_type = 'company' AND source_system = %s AND created_by = %s", (SRC, TAG)); print("IDs removed", c.rowcount)
    c.execute("DELETE FROM core.data_sources WHERE source_system = %s AND created_by = %s", (SRC, TAG)); g.commit(); print("undone"); sys.exit()
R = [r for r in csv.DictReader(open(os.path.join(HERE, "data", "gleif_match_trial_20261229.csv"), encoding="utf-8-sig")) if r["status"] == "SURE"]
assert len(R) == 241 and len({r["lei"] for r in R}) == 241 and all(len(r["lei"]) == 20 for r in R), "approved list has changed"
c.execute("SELECT iso_code, jurisdiction_id FROM core.jurisdictions WHERE level = 'COUNTRY'"); J = dict(c.fetchall())
c.execute("SELECT company_id, name, hq_jurisdiction_id, modified_by, modified_date::text FROM core.companies"); CO = {r[0]: r[1:] for r in c.fetchall()}
assert all(CO[int(r["company_id"])][0] == r["our_name"] for r in R), "a company was renamed since the trial"
H = [(int(r["company_id"]), J[r["hq"]]) for r in R if r["has_hq"] == "False" and r["our_name"] != "Rare Element Resources Ltd"]
assert len(H) == 128 and all(CO[i][1] is None for i, _ in H), "head offices changed since the trial"
before = one("SELECT count(*) FROM core.companies WHERE hq_jurisdiction_id IS NULL")
if MODE == "--apply": json.dump([(i, CO[i][2], CO[i][3]) for i, _ in H], open(BAK, "x"))
execute_values(c, "UPDATE core.companies k SET hq_jurisdiction_id = v.j, modified_by = '" + TAG + "', modified_date = now() FROM (VALUES %s) v(i, j) WHERE k.company_id = v.i AND k.hq_jurisdiction_id IS NULL", H, page_size=500); assert c.rowcount == 128
execute_values(c, "INSERT INTO core.external_ids (entity_type, entity_id, source_system, source_id, match_confidence, created_by) VALUES %s", [("company", int(r["company_id"]), SRC, r["lei"], "EXACT", TAG) for r in R], page_size=500)
c.execute("""INSERT INTO core.data_sources(source_system,publisher,dataset_name,licence,licence_url,attribution_required,attribution_text,is_loaded,licence_status,caveats,evidence_location,evidence_date,is_active,created_by)
  VALUES (%s,'Global Legal Entity Identifier Foundation (GLEIF)','LEI Golden Copy, 29 December 2026 08:00 edition (Level 1)','CC0 1.0','https://creativecommons.org/publicdomain/zero/1.0/',false,
  'Company identifiers (LEI) and some head-office countries: GLEIF LEI data, 29 December 2026 (CC0 1.0). Interzona is not affiliated with, supported by or endorsed by GLEIF. Matching to our company records is our own work.',true,
  'Cleared: LEI Data Terms of Use section II.3 gives the data under CC0 (https://www.gleif.org/en/meta/lei-data-terms-of-use, read 2026-12-29); terms accepted by the user for Interzona.ai LLC on 2026-12-29. No logo, no implied link with GLEIF, official download only; CHF 100,000 per breach.',
  'Matched by company name, not checked against company reports. GLEIF records can be out of date or show a registration office, so only the country was used, and only where we held none.',%s,'2026-12-29',true,%s)""", (SRC, "D:/CriticalMineralsDB/GLEIF/20261229/", TAG))
assert one("SELECT count(*) FROM core.companies WHERE hq_jurisdiction_id IS NULL") == before - 128
assert one("SELECT count(*) FROM core.external_ids WHERE entity_type = 'company' AND source_system = %s", (SRC,)) == 241
print("no head office", before, "->", before - 128, "|", collections.Counter(r["hq"] for r in R if r["has_hq"] == "False").most_common(4))
if MODE == "--apply": g.commit(); print("SAVED")
else: g.rollback(); print("practice run, nothing saved")
