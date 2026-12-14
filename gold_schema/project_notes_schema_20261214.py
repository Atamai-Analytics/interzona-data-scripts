"""Project notes pilot (14 Dec 2026): move per-project warnings out of the app note (src/lib/schema-context.ts) into the database.
Creates
  core.project_notes          one row per project-level note (kind: study_status, caution, superseded, basis, price_case, ownership)
  core.v_project_latest_study one row per project with study economics: its LATEST study (by document date) - post-/pre-tax NPV with the
                              discount rate in the fact type, IRR, initial capex, price case(s) - plus the project's active notes.
Read access for the app role cm_app_readonly. --undo drops both.
Usage: python -E -X utf8 project_notes_schema_20261214.py [--undo]
"""
import os, sys, psycopg2

HERE = os.path.dirname(os.path.abspath(__file__))
ENV = {}
for l in open(os.path.join(HERE, "..", ".env"), encoding="utf-8"):
    l = l.strip()
    if l and not l.startswith("#") and "=" in l:
        k, v = l.split("=", 1); ENV.setdefault(k.strip(), v.strip().strip('"').strip("'"))
g = psycopg2.connect(host=ENV["LITHODAT_DB_HOST"], port=ENV["LITHODAT_DB_PORT"], dbname="interzona_cm", user=ENV["LITHODAT_DB_USER"], password=ENV["LITHODAT_DB_PASSWORD"])
c = g.cursor()
if "--undo" in sys.argv:
    c.execute("DROP VIEW IF EXISTS core.v_project_latest_study"); c.execute("DROP TABLE IF EXISTS core.project_notes")
    g.commit(); print("dropped"); sys.exit()

c.execute("""
CREATE TABLE IF NOT EXISTS core.project_notes (
  note_id serial PRIMARY KEY,
  project_id integer NOT NULL REFERENCES core.projects(project_id),
  kind varchar(20) NOT NULL CHECK (kind IN ('study_status','caution','superseded','basis','price_case','ownership')),
  note text NOT NULL,
  source_document_id bigint,
  is_active boolean NOT NULL DEFAULT true,
  created_by varchar(100) NOT NULL,
  created_date timestamptz NOT NULL DEFAULT now())""")
c.execute("CREATE INDEX IF NOT EXISTS idx_project_notes_project ON core.project_notes(project_id) WHERE is_active")
c.execute("COMMENT ON TABLE core.project_notes IS 'Project-level answer notes (study status, cautions, superseded studies, reporting basis, price cases). Quote them whenever the project is discussed.'")

NPV_POST = ["fs_npv_posttax_8pct", "fs_npv_posttax_10pct", "fs_npv_posttax_7_5pct", "fs_npv_posttax_7pct", "fs_npv_posttax_6pct",
            "fs_npv_posttax_5pct", "fs_npv_posttax", "fs_npv_posttax_real"]
NPV_PRE = ["fs_npv_pretax_8pct", "fs_npv_pretax", "fs_npv_pretax_5pct"]
NPV_UNL = ["fs_npv", "fs_npv_10pct", "fs_npv_7pct", "fs_npv_5pct"]
def pick(types, alias):
    # 14 Dec 2026: prefer the figure the study calls its BASE CASE (e.g. South Crofty NPV6%), then the fixed rate order. "base case is 6%" on a
    # sensitivity row does not count; a US$-equivalent restatement ranks below the study's own currency. When the label has no rate, the rate
    # in the fact text (NPV6%, 'at a 6% discount rate') is shown.
    order = " ".join(f"WHEN '{t}' THEN {i}" for i, t in enumerate(types))
    tl = ",".join(f"'{t}'" for t in types)
    base = ("(x.fact_value_text ~* 'base[- ]?case' AND x.fact_value_text !~* 'base[- ]?case (is|was|uses|of|at|discount rate is) [0-9]'"
            " AND x.fact_value_text !~* '(not|other than|instead of) the base'"
            " AND x.fact_value_text !~* '(no|names no|without an?|not a) (single |clear |stated )?base[- ]?case')")
    rate = ("coalesce(substring(x.fact_value_text from '(?i)([0-9]+(?:\\.[0-9]+)?) ?% (?:real |nominal |post-tax |pre-tax |after-tax )*discount'),"
            " substring(x.fact_value_text from '(?i)NPV ?\\(?([0-9]+(?:\\.[0-9]+)?) ?%'))")
    return f"""(SELECT x.fact_type || ': ' || x.fact_value_numeric || ' ' || coalesce(x.fact_value_unit,'')
                      || CASE WHEN x.fact_type !~ 'pct$' AND {rate} IS NOT NULL THEN ' at ' || {rate} || '%' ELSE '' END
                      || CASE WHEN {base} THEN ' (study base case)' ELSE '' END
               FROM docs.extracted_facts x
               WHERE x.document_id = s.document_id AND x.fact_type IN ({tl}) AND x.fact_value_numeric IS NOT NULL
               ORDER BY CASE WHEN {base} THEN 0 ELSE 1 END,
                        CASE WHEN x.fact_value_text ~* '(US\\$|dollar) equivalent|equivalent of|converted' THEN 1 ELSE 0 END,
                        CASE x.fact_type {order} END LIMIT 1) AS {alias}"""
def one(t, alias):
    return f"""(SELECT x.fact_value_numeric || ' ' || coalesce(x.fact_value_unit,'') FROM docs.extracted_facts x
               WHERE x.document_id = s.document_id AND x.fact_type = '{t}' AND x.fact_value_numeric IS NOT NULL LIMIT 1) AS {alias}"""

c.execute("DROP VIEW IF EXISTS core.v_project_latest_study")
c.execute(f"""
CREATE VIEW core.v_project_latest_study AS
WITH studies AS (
  SELECT DISTINCT ON (f.project_id) f.project_id, d.document_id, d.title, d.publication_date
  FROM docs.extracted_facts f JOIN docs.documents d ON d.document_id = f.document_id AND d.is_active
  WHERE f.fact_type LIKE 'fs\\_%' AND f.project_id IS NOT NULL
  ORDER BY f.project_id, d.publication_date DESC NULLS LAST, d.document_id DESC)
SELECT p.project_id, p.name AS project, co.name AS company, p.status, cm.commodity_symbol AS primary_commodity, j.name AS country,
       s.document_id AS study_document_id, s.title AS latest_study, s.publication_date AS study_date,
       {pick(NPV_POST, 'npv_posttax')},
       {pick(NPV_PRE, 'npv_pretax')},
       {pick(NPV_UNL, 'npv_tax_basis_unlabelled')},
       {one('fs_irr_posttax', 'irr_posttax')},
       {one('fs_initial_capex', 'initial_capex')},
       (SELECT string_agg(x.fact_value_numeric || ' ' || coalesce(x.fact_value_unit,''), '; ' ORDER BY x.extracted_fact_id) FROM docs.extracted_facts x
         WHERE x.document_id = s.document_id AND x.fact_type = 'fs_price_assumption') AS price_case,
       (SELECT count(DISTINCT x.document_id) FROM docs.extracted_facts x WHERE x.project_id = p.project_id AND x.fact_type LIKE 'fs\\_%') AS studies_in_library,
       (SELECT string_agg(upper(n.kind) || ': ' || n.note, ' | ' ORDER BY n.note_id) FROM core.project_notes n
         WHERE n.project_id = p.project_id AND n.is_active) AS notes
FROM studies s JOIN core.projects p ON p.project_id = s.project_id AND p.is_active
LEFT JOIN core.companies co ON co.company_id = p.company_id
LEFT JOIN core.commodities cm ON cm.commodity_id = p.primary_commodity_id
LEFT JOIN core.jurisdictions j ON j.jurisdiction_id = p.jurisdiction_id""")
c.execute("COMMENT ON VIEW core.v_project_latest_study IS 'One row per project with study economics in the library: latest study (by document date), NPV with the discount rate and tax basis in the label, IRR, capex, price case, and the project notes.'")
c.execute("GRANT SELECT ON core.project_notes, core.v_project_latest_study TO cm_app_readonly")
g.commit()
c.execute("SELECT count(*) FROM core.v_project_latest_study"); print("view rows", c.fetchone()[0])
