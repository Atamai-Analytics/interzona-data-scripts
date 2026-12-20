"""Library batch 19-20 Dec 2026 (RAG/Ingest -> RAG/Ingested/library_20261219).

Full text (open licence / company filing) went in first with rag_ingest_manifest.py (fulltext_20261219/manifest_20261219.json, tag claude_ingest_20261219):
  1069 Akwemoh et al., REE in coal mine drainage, critical review (Int. J. Coal Geology 327, 105130, Oct 2026, CC BY)
  1070 Government of Alberta, Renewing Alberta's mineral future: progress update (Nov 2026, Open Government Licence - Alberta)
  1071 Energy Transition Minerals (ASX: ETM), Kvanefjeld case: Greenland files its defence (ASX announcement, 16 Dec 2026)
This script then
  summaries  - loads the own-words summaries in SUMMARIES (load_text_summary.py, tag claude_ingest_summaries_20261219): Institute of the
               Americas Brazil overview, IMF WP/26/272, and six older Alberta documents (2021 strategy, 2021 overview, 2021 next-generation
               industry sheet, 2023 critical minerals / brine-hosted minerals / helium fact sheets) - (c) Government of Alberta with no licence
               stated in the files, and the Alberta licence pages could not be reached on 19 Dec 2026, so summaries only
  data       - 'caution' project note on Kvanefjeld (project 28): exploitation-licence litigation status from doc 1071 (tag migration_library_20261219)
Duplicates of files already handled 15/18 Dec (docs 1051-1057, and the anonymous March 2026 report skipped 15 Dec) were not reloaded.
Usage: python -X utf8 load_library_20261219.py summaries|data [--dry] | --undo
"""
import sys, subprocess, psycopg2
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = "D:/CriticalMineralsDB/Documents/RAG/Ingested/library_20261219"
SUMDIR = f"{ROOT}/summaries_20261219"
SUM_TAG, DATA_TAG = "claude_ingest_summaries_20261219", "migration_library_20261219"
ETM_DOC, KVANEFJELD = 1071, 28
DRY = "--dry" in sys.argv
AB = "https://open.alberta.ca"

# (file, title, label, domain, pdate, url)
SUMMARIES = [
    ("institute_americas_brazil_critical_minerals_2026_summary.txt",
     "Institute of the Americas (Mateus Zanini Fernandes Pires, Christopher Nyce) - Brazil: A Country Overview of Opportunities and Challenges in Critical Minerals (report, 2026, no exact date; October 2026 or later) - Interzona summary (own words)",
     "Institute of the Americas 2026 - Brazil critical minerals overview", "POLICY", None, "https://www.iamericas.org"),
    ("imf_wp26272_critical_matter_fragmentation_2026_summary.txt",
     "IMF Working Paper WP/26/272 (Christopher Evans, Carlos Morales, Marika Santoro, Martin Stuermer) - A Critical Matter: Geoeconomic Fragmentation, Minerals and the Energy Transition (Dec 2026) - Interzona summary (own words)",
     "IMF WP/26/272 2026 - geoeconomic fragmentation, minerals and the energy transition", "SUPPLY_CHAIN", "2026-12-01", "https://www.imf.org"),
    ("alberta_renewing_minerals_future_strategy_2021_summary.txt",
     "Government of Alberta (Ministry of Energy) - Renewing Alberta's Mineral Future: a strategy to re-energize Alberta's minerals sector (Nov 2021) - Interzona summary (own words)",
     "Alberta 2021 - Renewing Alberta's mineral future strategy", "POLICY", "2021-11-01", AB),
    ("alberta_minerals_strategy_action_plan_overview_2021_summary.txt",
     "Government of Alberta - Renewing Alberta's mineral future: strategy and action plan (overview sheet, Nov 2021) - Interzona summary (own words)",
     "Alberta 2021 - mineral strategy and action plan overview", "POLICY", "2021-11-01", AB),
    ("alberta_next_generation_minerals_industry_2021_summary.txt",
     "Government of Alberta - The next-generation minerals industry in Alberta (fact sheet, Nov 2021) - Interzona summary (own words)",
     "Alberta 2021 - next-generation minerals industry fact sheet", "POLICY", "2021-11-01", AB),
    ("alberta_critical_minerals_potential_2023_summary.txt",
     "Government of Alberta - Alberta's Critical Minerals Potential (fact sheet, Apr 2023) - Interzona summary (own words)",
     "Alberta 2023 - critical minerals potential fact sheet", "POLICY", "2023-04-01", AB),
    ("alberta_brine_hosted_minerals_development_2023_summary.txt",
     "Government of Alberta - Brine-hosted minerals development: implementation of the Mineral Resource Development Act (fact sheet, Mar 2023) - Interzona summary (own words)",
     "Alberta 2023 - brine-hosted minerals development (lithium brine regulation)", "POLICY", "2023-03-01", AB),
    ("alberta_helium_facts_figures_2023_summary.txt",
     "Government of Alberta - Helium: facts and figures (fact sheet, Apr 2023) - Interzona summary (own words)",
     "Alberta 2023 - helium facts and figures", "POLICY", "2023-04-01", AB),
]

NOTE = ("Exploitation-licence dispute (company account, ETM ASX announcement 16 Dec 2026, library doc 1071): Greenland Minerals A/S (ETM) has no "
        "exploitation licence. Greenland's Uranium Act (December 2021, 100 ppm uranium limit) blocks the project; ETM is suing in the High Court of "
        "Greenland, arguing the 2021 law cannot remove a right it says it earned when the Government confirmed in April 2020 that licence conditions "
        "were met. The Government filed its defence on 15 December 2026, arguing no right to a licence was ever acquired. ETM says a hearing could be "
        "from autumn 2027 or in the first half of 2028; a damages arbitration is stayed until the court case ends. ETM's exploration licence expired in "
        "June (the release gives no year; read as June 2026) and the Government has begun the post-expiry administrative process (ETM asked that irreversible closure work wait for the ruling). "
        "These are ETM's statements, not court findings. Do not describe Kvanefjeld as near production or permitted.")


def conn():
    env = {k.strip(): v.strip().strip('"').strip("'") for k, v in (l.split("=", 1) for l in (HERE.parent / ".env").read_text(encoding="utf-8").splitlines()
                                                                     if "=" in l and not l.startswith("#"))}
    return psycopg2.connect(host=env["LITHODAT_DB_HOST"], port=env["LITHODAT_DB_PORT"], dbname="interzona_cm", user=env["LITHODAT_DB_USER"],
                            password=env["LITHODAT_DB_PASSWORD"])


def load_summaries():
    for f, title, label, domain, pdate, url in SUMMARIES:
        cmd = [sys.executable, "-X", "utf8", str(HERE / "load_text_summary.py"), f"{SUMDIR}/{f}", "--title", title, "--label", label, "--by", SUM_TAG, "--domain", domain]
        if pdate: cmd += ["--pdate", pdate]
        if url: cmd += ["--url", url]
        if DRY: cmd.append("--dry")
        r = subprocess.run(cmd, cwd=HERE, capture_output=True, text=True, encoding="utf-8")
        print(f, "->", (r.stdout + r.stderr).strip().splitlines()[-1])


def load_data():
    g = conn(); c = g.cursor()
    c.execute("SELECT count(*) FROM core.project_notes WHERE created_by = %s", (DATA_TAG,)); assert c.fetchone()[0] == 0, "already loaded"
    c.execute("SELECT name FROM core.projects WHERE project_id = %s", (KVANEFJELD,)); assert c.fetchone()[0] == "Kvanefjeld"
    c.execute("SELECT created_by FROM docs.documents WHERE document_id = %s", (ETM_DOC,)); assert c.fetchone()[0] == "claude_ingest_20261219"
    c.execute("""INSERT INTO core.project_notes (project_id, kind, note, source_document_id, is_active, created_by, created_date)
                 VALUES (%s, 'caution', %s, %s, true, %s, now()) RETURNING note_id""", (KVANEFJELD, NOTE, ETM_DOC, DATA_TAG))
    nid = c.fetchone()[0]
    if DRY: g.rollback(); print("DRY - would add Kvanefjeld note", nid)
    else: g.commit(); print("added Kvanefjeld note", nid)


def undo():
    g = conn(); c = g.cursor()
    c.execute("DELETE FROM core.project_notes WHERE created_by = %s", (DATA_TAG,)); print("project notes", c.rowcount)
    c.execute("DELETE FROM docs.document_chunks WHERE document_id IN (SELECT document_id FROM docs.documents WHERE created_by = %s)", (SUM_TAG,))
    c.execute("DELETE FROM docs.documents WHERE created_by = %s", (SUM_TAG,)); print("summary docs", c.rowcount)
    if DRY: g.rollback(); print("DRY - rolled back")
    else: g.commit()


if __name__ == "__main__":
    if "--undo" in sys.argv: undo()
    elif sys.argv[1] == "summaries": load_summaries()
    elif sys.argv[1] == "data": load_data()
