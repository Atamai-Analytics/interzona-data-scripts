"""Project notes for build-out loaders (from 14 Dec 2026): a project's study status, reporting basis, price case, superseded studies,
ownership and other warnings go into core.project_notes (see project_notes_schema_20261214.py), NOT into paragraphs of the app note
(src/lib/schema-context.ts). The app's project_brief tool and the search_documents / read_document results return them with the project.
"""
KINDS = ("study_status", "caution", "superseded", "basis", "price_case", "ownership")


def check_notes(notes, where=""):
    """Validate a list of {"kind", "note"} dicts from a spec; raises on a bad kind or empty text."""
    for n in notes or []:
        assert n.get("kind") in KINDS, (where, n)
        assert (n.get("note") or "").strip(), (where, n)
        assert "`" not in n["note"], (where, "backtick", n)
    return len(notes or [])


def insert_notes(c, project_id, notes, source_document_id, tag):
    """Insert notes for one project; source_document_id is the library document they come from (may be None)."""
    for n in notes or []:
        c.execute("INSERT INTO core.project_notes (project_id, kind, note, source_document_id, created_by) VALUES (%s,%s,%s,%s,%s)",
                  (project_id, n["kind"], n["note"].strip(), n.get("source_document_id", source_document_id), tag))
    return len(notes or [])


def undo_notes(c, tag):
    c.execute("DELETE FROM core.project_notes WHERE created_by = %s", (tag,))
    return c.rowcount
