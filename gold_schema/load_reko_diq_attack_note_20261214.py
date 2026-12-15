"""Adds a 'caution' project note for Reko Diq (project 3680) on the 4-5 December 2026 attack. It is after the UCDP data end (31 Oct 2026),
so it is NOT in core.ucdp_events / core.conflict_proximity; it is recorded here from news reports, kept apart from the UCDP (CC BY) data.
When the UCDP Candidate file for December 2026 is loaded (monthly_refresh step 3b), the event will probably appear there too: then the
UCDP figures cover it and this note only adds the detail - do not add it to core.ucdp_events by hand.

Sources (checked 14 Dec 2026): Express Tribune (tribune.com.pk/story/2644027), Al Jazeera (5 Dec 2026), Geo News (geo.tv/latest/693927),
France 24 (5 Dec 2026), NPR (6 Dec 2026), Wikipedia '2026 Reko Diq mine attack'. One outlet (7newz) gives about 21 deaths; not corroborated.
Usage: python load_reko_diq_attack_note_20261214.py [--dry | --undo]
"""
import sys, psycopg2

TAG = "reko_diq_attack_note_20261214"
ENV = {}
for line in open(r"C:\Users\dean\claude_lithosurfer\lithosurfer-work\.env", encoding="utf-8"):
    if "=" in line and not line.startswith("#"):
        k, v = line.strip().split("=", 1); ENV[k] = v.strip().strip('"')

NOTE = ("Security incident after the UCDP conflict data end (31 Oct 2026), so NOT in the UCDP counts: on the night of 4-5 December 2026 "
        "armed separatists (the Balochistan Liberation Front claimed it) attacked the Reko Diq project camp in Chagai district and took hostages. "
        "Reported deaths: 8 civilian workers (5 Pakistani, 1 Australian, 2 South African; Barrick said 4 employees and 4 contractors), 1 Pakistani "
        "soldier and all 7 attackers; about 14 wounded; more than 1,000 employees evacuated. Barrick suspended all operations at the project; no "
        "restart date had been given by 14 Dec 2026. Pakistan blamed India and Afghanistan, which both deny it. Sources: Express Tribune, Al Jazeera, "
        "Geo News, France 24, NPR (5-6 Dec 2026); one outlet's figure of about 21 deaths is not corroborated. From news reports, not UCDP - the event "
        "may appear in UCDP's preliminary December 2026 release; do not count it twice.")

g = psycopg2.connect(host=ENV["LITHODAT_DB_HOST"], port=ENV["LITHODAT_DB_PORT"], dbname="interzona_cm", user=ENV["LITHODAT_DB_USER"], password=ENV["LITHODAT_DB_PASSWORD"])
c = g.cursor()
if "--undo" in sys.argv:
    c.execute("DELETE FROM core.project_notes WHERE created_by = %s", (TAG,)); g.commit(); print("undone"); sys.exit()
c.execute("SELECT count(*) FROM core.project_notes WHERE created_by = %s", (TAG,)); assert c.fetchone()[0] == 0, "already loaded"
c.execute("SELECT name FROM core.projects WHERE project_id = 3680"); print("project:", c.fetchone()[0])
c.execute("INSERT INTO core.project_notes (project_id, kind, note, is_active, created_by, created_date) VALUES (3680, 'caution', %s, true, %s, now()) RETURNING note_id", (NOTE, TAG))
nid = c.fetchone()[0]
if "--dry" in sys.argv:
    g.rollback(); print("DRY RUN - would add note", nid)
else:
    g.commit(); print("added note", nid)
