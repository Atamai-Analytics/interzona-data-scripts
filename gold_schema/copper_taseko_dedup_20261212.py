"""Copper build-out fix 12 Dec 2026: round 1 created company 782 'Taseko Mines Ltd.' for Florence, but Taseko already exists as
company 583 'Trekor Metals Limited' (renamed; same TKO ticker). Repoint Florence (project 3682, doc 784, its chunks and facts) to 583
and delete 782. --undo recreates 782 and points those rows back.
"""
import os, sys, psycopg2
HERE = os.path.dirname(os.path.abspath(__file__))
ENV = {}
for l in open(os.path.join(HERE, "..", ".env"), encoding="utf-8"):
    l = l.strip()
    if l and not l.startswith("#") and "=" in l:
        k, v = l.split("=", 1); ENV[k.strip()] = v.strip().strip('"').strip("'")
g = psycopg2.connect(host=ENV["LITHODAT_DB_HOST"], port=ENV["LITHODAT_DB_PORT"], dbname="interzona_cm", user=ENV["LITHODAT_DB_USER"], password=ENV["LITHODAT_DB_PASSWORD"])
c = g.cursor()
OLD, NEW, PRJ, DOC = 782, 583, 3682, 784
if "--undo" in sys.argv:
    c.execute("""INSERT INTO core.companies (company_id, name, ticker, exchange, company_type, primary_commodity_id, created_by)
                 VALUES (%s,'Taseko Mines Ltd.','TKO','TSX','MINING',1106,'claude_report_summaries_copper_20261212')""", (OLD,))
    NEW, OLD = OLD, NEW
c.execute("UPDATE core.projects SET company_id=%s WHERE project_id=%s AND company_id=%s", (NEW, PRJ, OLD)); print("projects", c.rowcount)
c.execute("UPDATE docs.documents SET company_id=%s WHERE document_id=%s AND company_id=%s", (NEW, DOC, OLD)); print("documents", c.rowcount)
c.execute("UPDATE docs.document_chunks SET company_id=%s WHERE document_id=%s AND company_id=%s", (NEW, DOC, OLD)); print("chunks", c.rowcount)
c.execute("UPDATE docs.extracted_facts SET company_id=%s WHERE document_id=%s AND company_id=%s", (NEW, DOC, OLD)); print("facts", c.rowcount)
if "--undo" not in sys.argv:
    for t in ("core.projects", "docs.documents", "docs.document_chunks", "docs.extracted_facts", "core.project_ownership", "core.occurrence_ownership"):
        c.execute(f"SELECT count(*) FROM {t} WHERE company_id=%s", (OLD,)); n = c.fetchone()[0]; assert n == 0, (t, n)
    c.execute("DELETE FROM core.companies WHERE company_id=%s AND created_by='claude_report_summaries_copper_20261212'", (OLD,)); print("deleted company", c.rowcount)
g.commit()
