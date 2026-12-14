"""Duke Nicholas Institute permission (14 Dec 2026): Lauren Ramsdell (Nicholas Institute) granted permission to use 'Beneath the Bottleneck'
(Yadav, Pai & Broadhurst 2026, NI 26-14, CC BY-NC 4.0) in the platform, crediting the Nicholas Institute for Energy, Environment &
Sustainability, Duke University. Restores the full text of doc 40 from licence_hold.doc_chunks_20261125_step2 (rollback pattern in
library_hold_20261125.sql) and switches off our own-words summary doc 491 so searches do not return both. --undo puts it back on hold.
Also (--title, run once after the restore) appends " (CC BY-NC 4.0, used with permission)" to the doc 40 title, which is the credit line.
Usage: python -E -X utf8 duke_fulltext_restore_20261214.py [--undo | --title]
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
HOLD = "licence_hold.doc_chunks_20261125_step2"
SUFFIX = " (CC BY-NC 4.0, used with permission)"
if "--title" in sys.argv:
    c.execute("UPDATE docs.documents SET title = title || %s WHERE document_id = 40 AND title NOT LIKE %s", (SUFFIX, "%" + SUFFIX))
    g.commit(); print("title rows", c.rowcount); sys.exit()
if "--undo" in sys.argv:
    c.execute(f"INSERT INTO {HOLD} SELECT * FROM docs.document_chunks WHERE document_id = 40")
    c.execute("DELETE FROM docs.document_chunks WHERE document_id = 40")
    c.execute("UPDATE docs.documents SET is_active = false, title = replace(title, %s, '') WHERE document_id = 40", (SUFFIX,))
    c.execute("UPDATE docs.documents SET is_active = true WHERE document_id = 491")
    g.commit(); print("undone"); sys.exit()
c.execute(f"SELECT count(*), count(embedding) FROM {HOLD} WHERE document_id = 40"); n, e = c.fetchone()
assert n > 0 and n == e, (n, e)
c.execute("SELECT count(*) FROM docs.document_chunks WHERE document_id = 40"); assert c.fetchone()[0] == 0
c.execute(f"INSERT INTO docs.document_chunks OVERRIDING SYSTEM VALUE SELECT * FROM {HOLD} WHERE document_id = 40")
c.execute(f"DELETE FROM {HOLD} WHERE document_id = 40")
c.execute("UPDATE docs.documents SET is_active = true WHERE document_id = 40")
c.execute("UPDATE docs.documents SET is_active = false WHERE document_id = 491")
g.commit(); print("restored chunks", n)
