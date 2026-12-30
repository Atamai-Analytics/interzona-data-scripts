"""Library batch 30 Dec 2026 (RAG/Ingest -> RAG/Ingested/library_20261230): 13 PDFs in full (DOE Critical Materials Assessment 2023, US public domain; company
filings: 11 Sherritt annual reports 2015-2025, Botswana Minerals 2026), 3 US Government texts, 3 own-words summaries, and the DOE critical-materials list
brought up to date (helium Oct 2026, metallurgical coal May 2025). Skipped: Namibia (doc 1085) and Beyond the Ore (doc 1053), identical files already loaded;
the browser print of the 2025 list (same notice as 2025-19813.pdf).
Usage: python -X utf8 load_library_20261230.py --dry | --apply | --undo"""
import json, subprocess, sys
from pathlib import Path
from load_gbase_grids_20261222 import connect
HERE = Path(__file__).resolve().parent; RAG = Path("D:/CriticalMineralsDB/Documents/RAG"); BASE = RAG / "Ingested/library_20261230"; SUM = BASE / "summaries_20261230"
MODE = [a for a in sys.argv[1:] if a in ("--dry", "--apply", "--undo")]; assert len(MODE) == 1, __doc__
MODE = MODE[0]; TAG = "claude_library_20261230"; DOE = "Critical materials for energy (DOE)"; LISTS = HERE / "data/critical_lists.json"
SH = {2015: "SHERRITT_ANNUAL_REPORT_2015_FINAL", 2016: "2016-Financial-Report-FINAL", 2017: "WEB-2017-Sherritt-ENGLISH-Annual-Report", 2018: "2018-Financial-Results-2-20-Final", 2019: "Sherritt-ANNUAL-REPORT-Final",
      2020: "Sherritt-Intl-ANNUAL-REPORT", 2021: "2021-Sherritt-Financial-Report-Final", 2022: "sherritt-annual-report-2022", 2023: "2023-sherritt-_-annual-report", 2024: "Sherritt-Intl_ANNUAL-REPORT-FINAL", 2025: "2025-Annual-Report-FINAL"}
PDFS = [{"file": f + ".pdf", "title": f"Sherritt International Corporation - Annual Report {y} (year ended 31 December {y}; Moa nickel-cobalt joint venture, Cuba, and Fort Saskatchewan refinery, Canada)", "domain": "ANNUAL_REPORT", "dtype": "Annual Report", "pdate": None, "url": "https://www.sherritt.com", "label": f"Sherritt International Annual Report {y}"} for y, f in SH.items()]
PDFS += [{"file": "1796724578368.pdf", "title": "Botswana Minerals plc (formerly Botswana Diamonds plc) - Reports and Consolidated Financial Statements for the year ended 30 June 2026 (copper exploration in north-west Botswana, diamonds)", "domain": "ANNUAL_REPORT", "dtype": "Annual Report", "pdate": "2026-12-07", "url": None, "label": "Botswana Minerals Annual Report FY2026"},
         {"file": "doe-critical-material-assessment_07312023.pdf", "title": "U.S. Department of Energy - Critical Materials Assessment (July 2023; US Government work, public domain)", "domain": "RESEARCH", "dtype": "Report", "pdate": "2023-07-31", "url": "https://www.energy.gov/sites/default/files/2023-07/doe-critical-material-assessment_07312023.pdf", "label": "DOE Critical Materials Assessment 2023", "types": {"REFERENCES": [[139, 164], [257, 262]]}}]
HEL = "doe_helium_critical_material_list_2026_notice.txt"
TEXTS = [  # file, title, label, type, date, url
 (HEL, "U.S. Department of Energy - Critical Material List; Addition of Helium (Federal Register 91 FR 67558, 27 October 2026; US Government work, public domain)", "DOE critical material list: helium added, October 2026", "Government notice", "2026-10-27", "https://www.federalregister.gov/documents/2026/10/27/2026-21884/critical-material-list-addition-of-helium"),
 ("interior_final_2025_critical_minerals_list_notice.txt", "U.S. Geological Survey, Department of the Interior - Final 2025 List of Critical Minerals (Federal Register 90 FR 50494, 7 November 2025; US Government work, public domain)", "US final 2025 List of Critical Minerals, official notice", "Government notice", "2025-11-07", "https://www.govinfo.gov/content/pkg/FR-2025-11-07/pdf/2025-19813.pdf"),
 ("usgs_about_2025_critical_minerals_list_page.txt", "U.S. Geological Survey - About the 2025 List of Critical Minerals (web page with questions and answers, 6 November 2025; US Government work, public domain)", "USGS questions and answers on the 2025 List of Critical Minerals", "Government web page", "2025-11-06", "https://www.usgs.gov/programs/mineral-resources-program"),
 ("csis_chips_and_minerals_2026_summary.txt", "Baskaran, G. (CSIS) - Chips and Minerals: The Limits of U.S.-China Economic Statecraft (Critical Questions, 29 Dec 2026) - Interzona summary (own words)", "CSIS chips and minerals, US-China, December 2026", "Summary", "2026-12-29", "https://www.csis.org"),
 ("ica_europe_copper_ewaste_2026_summary.txt", "International Copper Association Europe - From e-waste to strategic raw materials: copper at the heart of Europe's circular economy (undated brochure, received Dec 2026) - Interzona summary (own words)", "Copper from e-waste in Europe, industry brochure", "Summary", None, None),
 ("pakistan_mineral_target_balochistan_2026_summary.txt", "Prior, D. - Pakistan's $14 Billion Mineral Dream Runs Into A Wall Of Conflict And Mistrust (news article, 25 Dec 2026) - Interzona summary (own words)", "Pakistan mineral export target and Balochistan conflict, December 2026", "Summary", "2026-12-25", None)]


def run(cmd):
    r = subprocess.run([sys.executable, "-X", "utf8", *map(str, cmd)], cwd=HERE, capture_output=True, text=True, encoding="utf-8"); out = (r.stdout + r.stderr).strip()
    assert r.returncode == 0, out[-1500:]; return out


def doe_list(c, doc):
    c.execute("SELECT id, year, document_id, page FROM markets.critical_mineral_lists WHERE list = %s ORDER BY id", (DOE,)); old = c.fetchall(); assert len(old) == 18 and {r[1:3] for r in old} == {(2023, 612)}, old[:2]
    c.execute("UPDATE markets.critical_mineral_lists SET year = 2026, document_id = %s, page = 1 WHERE list = %s", (doc, DOE))
    c.executemany("INSERT INTO markets.critical_mineral_lists (jurisdiction, list, year, document_id, page, mineral_key, as_published) VALUES ('US', %s, 2026, %s, 1, %s, %s)", [(DOE, doc, "helium", "helium"), (DOE, doc, "coking_coal", "metallurgical grade coal for steelmaking")])


def main():
    g, c = connect()
    if MODE == "--undo":
        c.execute("DELETE FROM markets.critical_mineral_lists WHERE list = %s AND mineral_key IN ('helium', 'coking_coal')", (DOE,)); c.execute("UPDATE markets.critical_mineral_lists SET year = 2023, document_id = 612 WHERE list = %s", (DOE,))
        c.execute("DELETE FROM docs.document_chunks WHERE document_id IN (SELECT document_id FROM docs.documents WHERE created_by = %s)", (TAG,)); c.execute("DELETE FROM docs.documents WHERE created_by = %s", (TAG,)); print("documents removed:", c.rowcount); g.commit(); return
    man = BASE / "manifest_20261230.json"; man.write_text(json.dumps(PDFS, ensure_ascii=False, indent=1), encoding="utf-8")
    root = BASE if MODE == "--apply" else RAG / "Ingest"; dry = ["--dry"] if MODE == "--dry" else []
    for p in PDFS: assert (root / p["file"]).exists(), p["file"]
    print(run(["rag_ingest_manifest.py", man, "--root", root, "--by", TAG, *dry]))
    for f, title, label, dt, date, url in TEXTS:
        print(f, "->", run(["load_text_summary.py", SUM / f, "--title", title, "--label", label, "--by", TAG, "--domain", "POLICY", "--dtype", dt, "--target", "160", *(["--pdate", date] if date else []), *(["--url", url] if url else []), *dry]).splitlines()[-1][:160])
    c.execute("SELECT document_id FROM docs.documents WHERE file_path LIKE %s AND is_active", ("%" + HEL,)); r = c.fetchone(); doe_list(c, r[0] if r else 612)
    c.execute("UPDATE docs.documents SET company_id = 575 WHERE created_by = %s AND title LIKE 'Sherritt%%'", (TAG,)); print("linked to Sherritt:", c.rowcount)
    c.execute("SELECT list, year, count(*) FROM markets.critical_mineral_lists WHERE jurisdiction = 'US' GROUP BY 1, 2"); print(c.fetchall())
    if MODE == "--apply": g.commit(); print("SAVED")
    else: g.rollback(); print("practice run, nothing saved")


if __name__ == "__main__": main()
