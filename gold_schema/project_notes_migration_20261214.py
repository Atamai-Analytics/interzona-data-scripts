"""Project notes migration (14 Dec 2026), after the tin + rare-earth pilot (project_notes_pilot_20261214.py): the per-project text of the
other build-out paragraphs of the app note (EU CRMA, Canada, tungsten, copper, Black Butte, nickel + cobalt, graphite, lithium, PGM,
manganese / vanadium / antimony) as core.project_notes rows. The rows are in project_notes_migration_20261214.json (converted from the
app-note paragraphs as of app commit 7832989 and checked against core.projects). --dry checks only; --undo removes the rows.
Usage: python -E -X utf8 project_notes_migration_20261214.py [--dry | --undo]
"""
import json, os, sys, psycopg2

TAG = "claude_project_notes_migration_20261214"
KINDS = {"study_status", "caution", "superseded", "basis", "price_case", "ownership"}
HERE = os.path.dirname(os.path.abspath(__file__))
N = json.load(open(os.path.join(HERE, "project_notes_migration_20261214.json"), encoding="utf-8"))["notes"]

ENV = {}
for l in open(os.path.join(HERE, "..", ".env"), encoding="utf-8"):
    l = l.strip()
    if l and not l.startswith("#") and "=" in l:
        k, v = l.split("=", 1); ENV.setdefault(k.strip(), v.strip().strip('"').strip("'"))
g = psycopg2.connect(host=ENV["LITHODAT_DB_HOST"], port=ENV["LITHODAT_DB_PORT"], dbname="interzona_cm", user=ENV["LITHODAT_DB_USER"], password=ENV["LITHODAT_DB_PASSWORD"])
c = g.cursor()
if "--undo" in sys.argv:
    c.execute("DELETE FROM core.project_notes WHERE created_by = %s", (TAG,)); g.commit(); print("undone", c.rowcount); sys.exit()

bad = [n for n in N if n["kind"] not in KINDS or not n["note"].strip() or not isinstance(n["project_id"], int)]
assert not bad, bad[:3]
c.execute("SELECT project_id, name FROM core.projects WHERE project_id = ANY(%s) AND is_active", (list({n["project_id"] for n in N}),))
names = dict(c.fetchall())
missing = sorted({n["project_id"] for n in N} - set(names)); assert not missing, missing
docs = sorted({n["source_document_id"] for n in N if n.get("source_document_id")})
c.execute("SELECT document_id FROM docs.documents WHERE document_id = ANY(%s)", (docs,))
nodoc = sorted(set(docs) - {r[0] for r in c.fetchall()}); assert not nodoc, nodoc
print("notes", len(N), "projects", len(names), "docs", len(docs))
if "--dry" in sys.argv:
    sys.exit()
c.execute("SELECT count(*) FROM core.project_notes WHERE created_by = %s", (TAG,)); assert c.fetchone()[0] == 0, "already loaded"
for n in N:
    c.execute("INSERT INTO core.project_notes (project_id, kind, note, source_document_id, created_by) VALUES (%s,%s,%s,%s,%s)",
              (n["project_id"], n["kind"], n["note"].strip(), n.get("source_document_id"), TAG))
g.commit(); print("loaded")
