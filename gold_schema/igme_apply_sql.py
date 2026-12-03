"""Run a .sql file (statements separated by ';' + newline) in ONE transaction on interzona_cm. Usage: python igme_apply_sql.py <file.sql>"""
import sys, psycopg2
E = {}
for l in open("../.env", encoding="utf-8"):
    l = l.strip()
    if l and not l.startswith("#") and "=" in l: k, v = l.split("=", 1); E[k.strip()] = v.strip().strip('"').strip("'")
g = psycopg2.connect(host=E["LITHODAT_DB_HOST"], port=E["LITHODAT_DB_PORT"], dbname="interzona_cm", user=E["LITHODAT_DB_USER"], password=E["LITHODAT_DB_PASSWORD"])
c = g.cursor(); c.execute("SET statement_timeout = 0")
for s in open(sys.argv[1], encoding="utf-8").read().split(";\n"):
    body = "\n".join(x for x in s.splitlines() if not x.strip().startswith("--")).strip()
    if body: c.execute(body); print(c.statusmessage, flush=True)
c.execute("SELECT * FROM igme_floor ORDER BY 1, 2"); print(c.fetchall())
g.commit(); print("COMMITTED")
