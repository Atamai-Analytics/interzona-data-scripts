"""National critical-mineral lists, transcribed from the official documents held in the library (docs.documents), into
markets.critical_mineral_lists for the policy comparison (/tools/compare, compare_sources chat tool).

Input: data/critical_lists.json - one object per list with its document_id and members as published (each with a mineral key), made by
reading the document text (no members added from memory; 'derivation' says how each list was established).
Only current lists are loaded (superseded lists and lists not stated in full are skipped). Individual rare earths and platinum-group
metals are keyed to the group (rare_earths, pgm) with the element kept, so lists that group them and lists that name them line up.
Usage: python build_critical_lists.py [--dry]
"""
import os, sys, json
import psycopg2
from psycopg2.extras import execute_values

HERE = os.path.dirname(os.path.abspath(__file__))
ENV = {}
for l in open(os.path.join(HERE, "..", ".env"), encoding="utf-8"):
    l = l.strip()
    if l and not l.startswith("#") and "=" in l:
        k, v = l.split("=", 1); ENV[k.strip()] = v.strip().strip('"').strip("'")

# (jurisdiction in the file, list starts with) -> (short jurisdiction, short list name); anything not here is not loaded
KEEP = [
    ("United States", "USGS/Department of the Interior Final 2025", "US", "Critical minerals (USGS)"),
    ("United States", "DOE 2023", "US", "Critical materials for energy (DOE)"),
    ("EU", "Strategic raw materials", "EU", "Strategic raw materials (CRMA)"),
    ("EU", "Critical raw materials", "EU", "Critical raw materials (CRMA)"),
    ("United Kingdom", "UK critical minerals list", "UK", "Critical minerals (2024 assessment)"),
    ("Australia", "Critical Minerals List", "Australia", "Critical minerals"),
    ("Australia", "Strategic Materials List", "Australia", "Strategic materials"),
    ("New Zealand", "Critical Minerals List", "New Zealand", "Critical minerals"),
]
PGM = {"platinum": "Pt", "palladium": "Pd", "iridium": "Ir", "rhodium": "Rh", "ruthenium": "Ru", "osmium": "Os"}


def main():
    dry = "--dry" in sys.argv
    lists = json.load(open(os.path.join(HERE, "data", "critical_lists.json"), encoding="utf-8"))
    rows = []
    for l in lists:
        m = [k for k in KEEP if l["jurisdiction"] == k[0] and l["list"].startswith(k[1])]
        if not m or not l["members"]:
            print("skip:", l["jurisdiction"], "|", l["list"][:60]); continue
        _, _, jur, name = m[0]
        seen = set()
        for x in l["members"]:
            key, el = x["key"], x.get("element")
            if key in PGM:
                key, el = "pgm", PGM[x["key"]]
            k = (key, el, x["as_published"])
            if k in seen:
                continue
            seen.add(k)
            rows.append((jur, name, l["year"], l["document_id"], l.get("page"), key, el, x["as_published"]))
        print(f"{jur} | {name} ({l['year']}): {len(l['members'])} entries, doc {l['document_id']}")
    print(len(rows), "rows")
    if dry:
        return
    g = psycopg2.connect(host=ENV["LITHODAT_DB_HOST"], port=ENV.get("LITHODAT_DB_PORT", "5432"), dbname="interzona_cm",
                         user=ENV["LITHODAT_DB_USER"], password=ENV["LITHODAT_DB_PASSWORD"], sslmode="require")
    cur = g.cursor()
    cur.execute("DROP TABLE IF EXISTS markets.critical_mineral_lists")
    cur.execute("""CREATE TABLE markets.critical_mineral_lists (id serial PRIMARY KEY, jurisdiction text NOT NULL, list text NOT NULL, year int, document_id bigint,
                   page int, mineral_key text NOT NULL, element text, as_published text NOT NULL)""")
    execute_values(cur, "INSERT INTO markets.critical_mineral_lists (jurisdiction, list, year, document_id, page, mineral_key, element, as_published) VALUES %s", rows)
    cur.execute("GRANT SELECT ON markets.critical_mineral_lists TO cm_app_readonly")
    g.commit()
    print("written")


if __name__ == "__main__":
    main()
