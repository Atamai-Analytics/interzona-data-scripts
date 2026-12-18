"""Adds a 'study_status' project note for Kangankunde (project 3639, Lindian Resources, Malawi): Stage 1 ramp-up dates and the Stage 2 DFS timing.
Source: Lindian ASX announcement 'Government of Malawi Officially Opens Kangankunde Mine' (14 Dec 2026); ASX LIN announcements list checked
17 Dec 2026 (no Stage 2 DFS released). Earlier company updates (June and September 2026 quarterlies) gave December 2026 for the Stage 2 DFS.
The announcement is not in the library, so source_document_id is NULL; the Stage 1 FS is doc 762.
Usage: python load_kangankunde_status_note_20261217.py [--dry | --undo]
"""
import sys, psycopg2

TAG = "kangankunde_status_note_20261217"
PROJECT = 3639
ENV = {}
for line in open(r"C:\Users\dean\claude_lithosurfer\lithosurfer-work\.env", encoding="utf-8"):
    if "=" in line and not line.startswith("#"):
        k, v = line.strip().split("=", 1); ENV[k] = v.strip().strip('"')

NOTE = ("Stage 1 producing: first monazite concentrate 7 December 2026; mine officially opened by the Government of Malawi (Lindian ASX "
        "announcement 14 Dec 2026). First commercial shipments from Nacala Port, Mozambique, scheduled for January 2027, then monthly. "
        "Nameplate 20,000 tpa concentrate targeted by the end of the March 2027 quarter - Lindian calls this an objective under optimised plant "
        "capacity, not a revised production target (Stage 1 FS average 15,323 tpa, doc 762). Stage 2 expansion DFS: earlier company updates gave "
        "December 2026 for completion, but it had not been released by 17 Dec 2026 and the 14 Dec announcement gives no date (it says only that "
        "the DFS and early works continue, funded by the December placement). Do not quote a Stage 2 DFS date or Stage 2 economics.")

g = psycopg2.connect(host=ENV["LITHODAT_DB_HOST"], port=ENV["LITHODAT_DB_PORT"], dbname="interzona_cm", user=ENV["LITHODAT_DB_USER"], password=ENV["LITHODAT_DB_PASSWORD"])
c = g.cursor()
if "--undo" in sys.argv:
    c.execute("DELETE FROM core.project_notes WHERE created_by = %s", (TAG,)); print("deleted", c.rowcount); g.commit(); sys.exit()
c.execute("SELECT count(*) FROM core.project_notes WHERE created_by = %s", (TAG,)); assert c.fetchone()[0] == 0, "already loaded"
c.execute("SELECT name FROM core.projects WHERE project_id = %s", (PROJECT,)); print("project:", c.fetchone()[0])
c.execute("INSERT INTO core.project_notes (project_id, kind, note, is_active, created_by, created_date) VALUES (%s, 'study_status', %s, true, %s, now()) RETURNING note_id", (PROJECT, NOTE, TAG))
nid = c.fetchone()[0]
if "--dry" in sys.argv:
    g.rollback(); print("DRY RUN - would add note", nid)
else:
    g.commit(); print("added note", nid)
