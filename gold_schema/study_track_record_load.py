"""Load the study track record (45 projects, 56 project-stage rows) as core.study_track_record.
python study_track_record_load.py            check the files and print what would be loaded; no database connection
python study_track_record_load.py --commit   create the table and load it (needs the owner's go-ahead)
Undo: DROP TABLE core.study_track_record;"""
import csv, json, os, re, sys
sys.stdout.reconfigure(encoding="utf-8")
HERE = os.path.dirname(os.path.abspath(__file__))
COLS = "project_id project country metals stage study_date company filing_date filing_url outcome construction_start production_date reason study_capex_text final_capex_text read_twice sources note as_of".split()
DDL = """CREATE TABLE core.study_track_record (
  project_id text NOT NULL, project text NOT NULL, country text NOT NULL, metals text NOT NULL,
  stage text NOT NULL CHECK (stage IN ('SCOPING','PFS','FS')), study_date text NOT NULL, company text NOT NULL, filing_date date NOT NULL, filing_url text NOT NULL,
  outcome text NOT NULL CHECK (outcome IN ('PRODUCED','BUILDING','NOT_BUILT','UNKNOWN')), construction_start text, production_date text, reason text,
  study_capex_text text, final_capex_text text, read_twice boolean NOT NULL, sources jsonb NOT NULL, note text, as_of date NOT NULL,
  PRIMARY KEY (project_id, stage), CHECK ((outcome = 'PRODUCED') = (production_date IS NOT NULL)));
COMMENT ON TABLE core.study_track_record IS 'Pilot: outcome by 24 Dec 2026 of copper-bearing projects whose study results were filed with the SEC 2005-2015. Announced studies only; mostly Canadian companies; small sample. Method: gold_schema/study_track_record_rules.md.'"""

def rows():
    read = lambda f: list(csv.DictReader(open(os.path.join(HERE, f), encoding="utf-8")))
    out = {r["project_id"]: r for r in read("study_track_record_outcomes.csv")}; res = []
    for s in read("study_track_record_sample.csv"):
        o = out[s["project_id"]]
        def cap(v):  # some projects keep one figure per study stage
            if v.startswith("{"): v = json.loads(v).get(s["stage"])
            return None if v in (None, "") else str(v)
        res.append((s["project_id"], s["project"], s["country"], s["metals"], s["stage"], s["study_date"], s["company"], s["filing_date"], s["filing_url"], o["outcome"], o["construction_start"] or None,
            o["production_date"] or None, o["reason"] or None, cap(o["study_capex"]), cap(o["final_capex"]), o["read_twice"] == "yes", o["sources"], "; ".join(x for x in (s["note"], o["note"]) if x) or None, "2026-12-24"))
    return res

if __name__ == "__main__":
    R = rows(); d = [dict(zip(COLS, r)) for r in R]
    assert len(R) == 56 and len({(x["project_id"], x["stage"]) for x in d}) == 56
    for x in d:
        assert (x["outcome"] == "PRODUCED") == bool(x["production_date"]), x["project"]
        assert json.loads(x["sources"]) and x["filing_url"].startswith("https://www.sec.gov/"), x["project"]
        assert re.fullmatch(r"\d{4}(-\d\d)?", x["study_date"]), x["project"]
    print("rows", len(R), "projects", len({x["project_id"] for x in d}), "with study cost", sum(bool(x["study_capex_text"]) for x in d), "- files check out")
    if "--commit" in sys.argv:
        import psycopg2; from psycopg2.extras import execute_values
        ENV = dict(l.strip().split("=", 1) for l in open(os.path.join(HERE, "..", ".env"), encoding="utf-8") if "=" in l and not l.startswith("#"))
        g = psycopg2.connect(host=ENV["LITHODAT_DB_HOST"], port=ENV["LITHODAT_DB_PORT"], dbname="interzona_cm", user=ENV["LITHODAT_DB_USER"], password=ENV["LITHODAT_DB_PASSWORD"])
        with g, g.cursor() as c:
            c.execute(DDL); execute_values(c, f"INSERT INTO core.study_track_record ({','.join(COLS)}) VALUES %s", R)
            c.execute("SELECT count(*), count(DISTINCT project_id) FROM core.study_track_record"); n = c.fetchone(); assert n == (56, 45), n
        print("loaded", n)
