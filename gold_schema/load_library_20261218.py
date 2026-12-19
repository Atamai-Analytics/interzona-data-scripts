"""Library batch 18 Dec 2026 (RAG/Ingest -> RAG/Ingested/library_20261218).

Full text (CC BY / public domain) went in first with rag_ingest_manifest.py (fulltext_20261218/manifest_20261218.json, tag claude_ingest_20261218):
  1057 JRC RMIS brief, rare-earth permanent magnet supply chain (JRC147927, CC BY 4.0)
  1058 MDPI Minerals special issue reprint, precious and critical mineral beneficiation (articles CC BY 4.0)
  1059 G20 Doral Declaration, 15 Dec 2026 (White House text, US Government work; OCR, G2O->G20 cleaned, site footer cut)
This script then
  summaries  - loads the own-words summaries in SUMMARIES (load_text_summary.py, tag claude_ingest_summaries_20261218)
  data       - facts the documents support (tag migration_library_20261218):
               * Cardross (Tartana Minerals, Qld) JORC 2012 Inferred gold resource at the preferred 0.1 g/t cut-off + Au on occ 1096035
               * Spaniard (occ 1159875): mullock-sample results appended to comments (no resource; never drilled)
               * Ngualla (occ 3806): total Mineral Resource row (Oct 2022, 214.4 Mt @ 2.15% TREO, per Peak Rare Earths as compiled in the
                 Itanisa report) + reserve split in comments
               * planned gallium capacity (Payne Institute commentary): Gramercy (ATALCO) 50 t/yr, Pavlodar (ERG) 15 t/yr, Onsan (Korea Zinc)
                 15.5 t/yr new circuit - facility_status 'In development'
Comment appends are backed up to library_20261218_backup.json so --undo restores them.
Usage: python -X utf8 load_library_20261218.py summaries|data [--dry] | --undo
"""
import os, sys, json, subprocess, psycopg2
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = "D:/CriticalMineralsDB/Documents/RAG/Ingested/library_20261218"
SUMDIR = f"{ROOT}/summaries_20261218"
SUM_TAG, DATA_TAG = "claude_ingest_summaries_20261218", "migration_library_20261218"
BACKUP = HERE / "library_20261218_backup.json"
DRY = "--dry" in sys.argv

# (file, title, label, domain, pdate, url)
SUMMARIES = [
    ("payne_us_allied_gallium_2026_summary.txt",
     "Payne Institute (Ian Lange, Morgan Bazilian) - The U.S. and Allied Gallium Supply Chain, Military Demand and New Capacity (commentary, 15 Dec 2026) - Interzona summary (own words)",
     "Payne Institute 2026 - US and allied gallium supply", "SUPPLY_CHAIN", "2026-12-15", "https://payneinstitute.mines.edu"),
    ("mca_critical_minerals_good_guide_2026_summary.txt",
     "Minerals Council of Australia - Good Guide to Critical Minerals (industry guide, 2026; lists as at March 2026) - Interzona summary (own words)",
     "MCA Good Guide to Critical Minerals 2026", "POLICY", None, "https://minerals.org.au"),
    ("tartana_spaniard_mullock_2026_summary.txt",
     "Tartana Minerals Limited (ASX: TAT) - Undrilled Spaniard delivers exceptionally high grade gold in mullock samples, with tin and indium potential (ASX release, 17 Dec 2026) - Interzona summary (own words)",
     "Tartana Spaniard mullock samples ASX 17 Dec 2026", "TECHNICAL_REPORT", "2026-12-17", "https://tartanaminerals.com.au"),
    ("ngualla_research_report_itanisa_2026_summary.txt",
     "Rodson Itanisa (University of Dar es Salaam student) - Ngualla Rare Earth Project: research report (independent compilation of company and press figures, Nov 2026) - Interzona summary (own words)",
     "Ngualla rare earth project research report 2026", "TECHNICAL_REPORT", "2026-11-01", None),
    ("paris_peace_forum_transition_minerals_2026_summary.txt",
     "Paris Peace Forum (Global Council for Responsible Transition Minerals) - Transition Minerals at the 2026 Paris Peace Forum, 10-11 November 2026 (event outcome document, Dec 2026) - Interzona summary (own words)",
     "Paris Peace Forum 2026 - transition minerals outcomes", "POLICY", "2026-12-01", "https://parispeaceforum.org"),
    ("asean_critical_minerals_policy_brief_2026_summary.txt",
     "ASEAN Secretariat - ASEAN Critical Minerals Policy Brief 2026: regional definition and initial list of 30 critical minerals, value chains and strategic investment (policy brief, Nov 2026) - Interzona summary (own words)",
     "ASEAN Critical Minerals Policy Brief 2026", "POLICY", "2026-11-24", "https://asean.org"),
    ("reuters_eu_crm_projects_liquidity_2026_summary.txt",
     "Reuters (Eric Onstad) - EXCLUSIVE: Some critical mineral firms chosen by EU flag project liquidity concerns (news article, 8 Sep 2026) - Interzona summary (own words)",
     "Reuters 8 Sep 2026 - EU CRMA strategic projects liquidity", "POLICY", "2026-09-08", "https://www.reuters.com"),
    ("ey_trade_policy_critical_minerals_2026_summary.txt",
     "EY (Blake Harden, Evan Giesemann, Samantha Schwarz; Washington Council Ernst & Young) - Trade policy and the 2026 redesign of critical mineral supply chains (web article, 2026, after May) - Interzona summary (own words)",
     "EY 2026 - trade policy and critical mineral supply chains", "POLICY", None, "https://www.ey.com/en_us"),
    # loaded later the same day on the user's go-ahead; the copy we hold is a pre-release draft
    ("lynai_mines_end_to_end_exploration_draft_2026_summary.txt",
     "LynAI Mines (GeoVision AI Mining; X.-C. Wang) - End-to-end AI exploration chain, two gold projects and MiningClaw public beta (press release dated 17 Dec 2026; REVIEW DRAFT, NOT CLEARED FOR RELEASE - pre-publication copy, may differ from any published version) - Interzona summary (own words)",
     "LynAI Mines 17 Dec 2026 press release (review draft)", "TECHNOLOGY", "2026-12-17", "https://miningclaw.lynaimining.com"),
]

ENV = {k.strip(): v.strip().strip('"').strip("'") for k, v in (l.split("=", 1) for l in (HERE.parent / ".env").read_text(encoding="utf-8").splitlines() if "=" in l and not l.startswith("#"))}


def conn():
    return psycopg2.connect(host=ENV["LITHODAT_DB_HOST"], port=ENV["LITHODAT_DB_PORT"], dbname="interzona_cm", user=ENV["LITHODAT_DB_USER"], password=ENV["LITHODAT_DB_PASSWORD"])


def load_summaries():
    for f, title, label, domain, pdate, url in SUMMARIES:
        cmd = [sys.executable, "-X", "utf8", str(HERE / "load_text_summary.py"), f"{SUMDIR}/{f}", "--title", title, "--label", label, "--by", SUM_TAG, "--domain", domain]
        if pdate: cmd += ["--pdate", pdate]
        if url: cmd += ["--url", url]
        if DRY: cmd.append("--dry")
        r = subprocess.run(cmd, cwd=HERE, capture_output=True, text=True, encoding="utf-8")
        print(f, "->", (r.stdout + r.stderr).strip().splitlines()[-1])


def doc_id(c, fname):
    c.execute("SELECT document_id FROM docs.documents WHERE file_path LIKE %s AND created_by = %s", ("%" + fname, SUM_TAG))
    r = c.fetchone(); assert r, f"summary not loaded: {fname}"
    return r[0]


def load_data():
    g = conn(); c = g.cursor()
    c.execute("SELECT count(*) FROM core.resource_estimates WHERE created_by = %s", (DATA_TAG,)); assert c.fetchone()[0] == 0, "already loaded"
    d_tat, d_ng, d_ga = (doc_id(c, f) for f in ("tartana_spaniard_mullock_2026_summary.txt", "ngualla_research_report_itanisa_2026_summary.txt", "payne_us_allied_gallium_2026_summary.txt"))
    backup = {}

    def append_comment(oid, text):
        c.execute("SELECT comments FROM core.occurrences WHERE occurrence_id = %s", (oid,)); old = c.fetchone()[0]
        backup[str(oid)] = old
        c.execute("UPDATE core.occurrences SET comments = %s, modified_by = %s, modified_date = now() WHERE occurrence_id = %s",
                  (((old + " | ") if old else "") + text, DATA_TAG, oid))

    # Tartana: Cardross Inferred resource (JORC 2012, reported 24 Oct 2025, amended 30 Oct 2025), preferred 0.1 g/t Au cut-off
    c.execute("""INSERT INTO core.resource_estimates (occurrence_id, commodity_id, classification, reporting_standard, effective_date, tonnage, tonnage_unit,
                 grade, grade_unit, contained_metal, contained_metal_unit, cutoff_grade, cutoff_grade_unit, competent_person, source_document_id, is_active,
                 created_by, source_system, zone_name, comments)
                 VALUES (1096035, 1116, 'Inferred', 'JORC code 2012', '2025-10-30', 50.4, 'Mt', 0.31, 'g/t Au', 502.3, 'koz Au', 0.1, 'g/t Au', 'Geoff Reed (Bluespoint)',
                 %s, true, %s, %s, 'Cardross', %s)""",
              (d_tat, DATA_TAG, f"LIBRARY_DOC_{d_tat}",
               "Tartana Minerals (ASX: TAT) Cardross gold resource as restated in its ASX release of 17 Dec 2026 (first reported 24 Oct 2025, amended 30 Oct 2025); "
               "preferred 0.1 g/t Au cut-off, 1.22 g/t top cut. Other cut-offs (not additive): 0.2 g/t 40.6 Mt @ 0.34 (443.8 koz); 0.3 g/t 22.8 Mt @ 0.42; 0.5 g/t 4.3 Mt @ 0.62. MLA 100271."))
    c.execute("""INSERT INTO core.occurrence_commodities (occurrence_id, commodity_id, commodity_role, is_active, created_by)
                 SELECT 1096035, 1116, 'PRIMARY', true, %s WHERE NOT EXISTS (SELECT 1 FROM core.occurrence_commodities WHERE occurrence_id = 1096035 AND commodity_id = 1116)""", (DATA_TAG,))
    append_comment(1096035, f"Tartana Minerals (ASX: TAT): gold deposit, JORC 2012 Inferred 50.4 Mt @ 0.31 g/t Au at 0.1 g/t cut-off (Oct 2025), mining lease application MLA 100271 (library doc {d_tat}).")
    append_comment(1159875, "Tartana Minerals (ASX: TAT) release 17 Dec 2026: historic Spaniard workings on EPM 27735, between Cardross and Mountain Maid, never drilled and "
                   "outside both resources; selected mullock (waste-dump) grab samples returned high gold and copper with elevated tin and indium (selective samples, "
                   f"not representative; no resource). Location MGA2020 zone 55 about 192,200 mE 8,108,170 mN (library doc {d_tat}).")
    # Ngualla: total Mineral Resource (no class split given in the source)
    c.execute("""INSERT INTO core.resource_estimates (occurrence_id, commodity_id, classification, reporting_standard, effective_date, tonnage, tonnage_unit,
                 grade, grade_unit, contained_metal, contained_metal_unit, source_document_id, is_active, created_by, source_system, zone_name, comments)
                 VALUES (3806, 1061, 'Resource (category not stated)', NULL, '2022-10-01', 214.4, 'Mt', 2.15, '%% TREO', 4.61, 'Mt TREO', %s, true, %s, %s, 'Ngualla', %s)""",
              (d_ng, DATA_TAG, f"LIBRARY_DOC_{d_ng}",
               "Peak Rare Earths Oct 2022 Mineral Resource update as compiled in an independent student research report (Nov 2026); reporting code, cut-off and "
               "category split not stated there - check against Peak's ASX release before relying on it. Includes the reserve."))
    append_comment(3806, "Ore Reserve split per the Apr 2017 BFS (as compiled in library doc %s): Proved 17.0 Mt @ 4.78%% TREO, Probable 1.5 Mt @ 5.10%%, total 18.5 Mt @ 4.80%% "
                   "(887 kt TREO); planned about 16,200 t/yr TREO in 45%% concentrate, 24-year life (2022 BFS update), capex US$321m (2022) / US$286.9m (Nov 2023 FEED); "
                   "Shenghe Resources owns Peak (since 30 Sep 2025), Tanzania 16%% free carried in Mamba Minerals; production targeted 2028." % d_ng)
    # Planned gallium capacity (Payne Institute commentary, status as of mid-Dec 2026)
    for oid, cap, note in [
        (578374, 50, "ATALCO (Atlantic Alumina) gallium circuit at the Gramercy alumina refinery: up to 50 t/yr; pilot in testing Aug 2026, no first metal announced by 15 Dec 2026; US Department of War US$400M (2026); DLA offtake up to 55.6 t over 5 years reported by Argus."),
        (467648, 15, "ERG (Eurasian Resources Group) gallium plant at Pavlodar: 15 t/yr, all output contracted to Mitsubishi; first output targeted Q3 then Q4 2026, not confirmed."),
        (1223633, 15.5, "Korea Zinc new gallium circuit at Onsan: 15.5 t/yr under construction, commercial output 2028 (separate from the older USGS 2019 row of 10 t)."),
    ]:
        c.execute("""INSERT INTO core.facility_capacity (occurrence_id, commodity_id, commodity_name, commodity_group, feature_type, facility_stage, product_form,
                     annual_capacity, capacity_unit, capacity_basis, capacity_notes, facility_status, data_year, source_system, source_row_id, is_active, created_by, created_date)
                     VALUES (%s, 1084, 'Gallium', 'Gallium', 'Mineral Processing Plant', 'Refinery', 'Metal (planned)', %s, 'mt', 'ELEMENTAL_CONTENT', %s,
                     'In development', 2026, %s, %s, true, %s, now())""",
                  (oid, cap, note + f" Source: Payne Institute commentary 15 Dec 2026 (library doc {d_ga}).", f"LIBRARY_DOC_{d_ga}", str(oid), DATA_TAG))
    print("Cardross row + Au, Spaniard/Cardross/Ngualla comments, Ngualla resource row, 3 gallium capacity rows")
    if DRY: g.rollback(); print("DRY - rolled back")
    else:
        g.commit(); json.dump(backup, open(BACKUP, "w", encoding="utf-8"), ensure_ascii=False, indent=1); print("committed; backup", BACKUP.name)


def undo():
    g = conn(); c = g.cursor()
    for t in ("core.resource_estimates", "core.facility_capacity", "core.occurrence_commodities"):
        c.execute(f"DELETE FROM {t} WHERE created_by = %s", (DATA_TAG,)); print(t, c.rowcount)
    if BACKUP.exists():
        for oid, old in json.load(open(BACKUP, encoding="utf-8")).items():
            c.execute("UPDATE core.occurrences SET comments = %s WHERE occurrence_id = %s", (old, int(oid)))
        print("comments restored", BACKUP.name)
    c.execute("DELETE FROM docs.document_chunks WHERE document_id IN (SELECT document_id FROM docs.documents WHERE created_by = %s)", (SUM_TAG,))
    c.execute("DELETE FROM docs.documents WHERE created_by = %s", (SUM_TAG,)); print("summary docs", c.rowcount)
    g.commit()


if __name__ == "__main__":
    if "--undo" in sys.argv: undo()
    elif sys.argv[1] == "summaries": load_summaries()
    elif sys.argv[1] == "data": load_data()
