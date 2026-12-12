"""Kangankunde (Lindian Resources, Malawi) -> PRODUCER, 12 Dec 2026 (user decision).

Basis: Lindian release of 8 Dec 2026 - first monazite concentrate produced on 7 Dec 2026, on time and on budget;
nameplate 20,000 t/y concentrate targeted by end of the March 2027 quarter; first shipments from Nacala in January 2027.
Context files (not loaded): Ingest/ree_20261211/Lindian_Kangankunde_Update_20261016.pdf, Lindian_Quarterly_Q2_20260730.pdf.

Changes project 3639 and occurrence 3804 from DEVELOPMENT to PRODUCER and appends a status note to the project description.
Usage: python kangankunde_producer_20261212.py [--undo]
"""
import os, sys, psycopg2

HERE = os.path.dirname(os.path.abspath(__file__))
ENV = {}
for l in open(os.path.join(HERE, "..", ".env"), encoding="utf-8"):
    l = l.strip()
    if l and not l.startswith("#") and "=" in l:
        k, v = l.split("=", 1); ENV[k.strip()] = v.strip().strip('"').strip("'")

TAG = "claude_status_kangankunde_20261212"
PROJECT, OCC = 3639, 3804
OLD_DESC = ("Lindian Resources Limited (ASX: LIN). Latest study: Lindian Resources - Kangankunde Project Stage 1 Feasibility Study "
            "Results (FS, JORC 2012, 1 Jul 2024) (library, loaded 11 Dec 2026).")
OLD_OCC_MODIFIED_BY = "claude_sdsg_pilot_20261007"
NOTE = (" Status PRODUCER from 12 Dec 2026: Lindian reported first monazite concentrate produced on 7 Dec 2026 (release 8 Dec 2026), "
        "ramping to a 20,000 t/y concentrate nameplate targeted by the end of the March 2027 quarter, first shipments January 2027. "
        "Stage 2 expansion study (4 Mtpa) not yet published.")

conn = psycopg2.connect(host=ENV["LITHODAT_DB_HOST"], port=ENV["LITHODAT_DB_PORT"], dbname="interzona_cm",
                        user=ENV["LITHODAT_DB_USER"], password=ENV["LITHODAT_DB_PASSWORD"])
cur = conn.cursor()
if "--undo" in sys.argv:
    cur.execute("UPDATE core.projects SET status='DEVELOPMENT', description=%s, modified_by=NULL, modified_date=NULL "
                "WHERE project_id=%s AND modified_by=%s", (OLD_DESC, PROJECT, TAG))
    p = cur.rowcount
    cur.execute("UPDATE core.occurrences SET status='DEVELOPMENT', modified_by=%s, modified_date=now() "
                "WHERE occurrence_id=%s AND modified_by=%s", (OLD_OCC_MODIFIED_BY, OCC, TAG))
    print(f"undo: project {p}, occurrence {cur.rowcount}")
else:
    cur.execute("SELECT status, description FROM core.projects WHERE project_id=%s", (PROJECT,))
    st, desc = cur.fetchone()
    if st != "DEVELOPMENT" or desc != OLD_DESC:
        sys.exit(f"project {PROJECT} not in the expected state ({st}) - nothing changed")
    cur.execute("UPDATE core.projects SET status='PRODUCER', description=description || %s, modified_by=%s, modified_date=now() "
                "WHERE project_id=%s", (NOTE, TAG, PROJECT))
    cur.execute("UPDATE core.occurrences SET status='PRODUCER', modified_by=%s, modified_date=now() "
                "WHERE occurrence_id=%s AND status='DEVELOPMENT'", (TAG, OCC))
    print(f"project {PROJECT} -> PRODUCER; occurrence {OCC} rows {cur.rowcount}")
conn.commit(); conn.close()
