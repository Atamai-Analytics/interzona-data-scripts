"""Tungsten build-out 11 Dec 2026 -> interzona_cm (tag claude_report_summaries_tungsten_20261211).

Non-China tungsten projects at study stage or later (after the Jill Cooper review showed the tungsten pipeline answer was thin).
For each downloaded company disclosure (ASX releases, NI 43-101 technical report, annual reports / AIF - company filings, so the
summary unit is kept as text like the earlier report-summary batches): one docs.documents row with ~900-word chunks embedded
with voyage-3-large; core.resource_estimates rows (one per class, as reported, never summed); docs.extracted_facts fs_* study
economics (new fact types: fs_mining_cost = mining cost per tonne, fs_opex_per_t = site operating cost per tonne, fs_npv_pretax_5pct)
and a full_report_reference per document. Every figure below was read from the PDF page given in the note (not from search snippets).
Also: links projects 749/750/752/754/756 to their occurrences, re-points project 753 (Mt Mulgine) from the molybdenite export
occurrence to Mulgine Trench, sets Watershed project status DEVELOPMENT, and adds a Sangdong project (Almonty) so its facts can be
queried by project_id like the others.
Source files: D:/CriticalMineralsDB/Documents/RAG/Ingest/tungsten_20261211/ (downloaded 11 Dec 2026 with the user's OK).
Usage: python -E -P tungsten_report_load_20261211.py [--dry]      undo: --undo (deletes the tag's rows, restores project links)
"""
import os, re, sys, time, json, requests, psycopg2
import fitz   # pymupdf

DRY, UNDO = "--dry" in sys.argv, "--undo" in sys.argv
TAG = "claude_report_summaries_tungsten_20261211"
ROOT = "D:/CriticalMineralsDB/Documents/RAG/Ingest/tungsten_20261211"
HERE = os.path.dirname(os.path.abspath(__file__))
ENV = {}
for f in (os.path.join(HERE, "..", ".env"), r"C:\Users\dean\critical-minerals-ai\.env.local"):
    for l in open(f, encoding="utf-8"):
        l = l.strip()
        if l and not l.startswith("#") and "=" in l:
            k, v = l.split("=", 1); ENV.setdefault(k.strip(), v.strip().strip('"').strip("'"))
TARGET, OVERLAP, VERSION = 900, 100, "2026-10-08"
JORC, NI = "JORC 2012", "NI 43-101 (CIM 2014)"
W, SN = 1103, 1097
SANGDONG = "NEW_SANGDONG"     # replaced by the new project id at load time

# G6M FY2026 annual report p10 holds the statement only as an image; transcription appended to that document's text.
G6M_TABLE = """[page 10] [Ore Reserves and Mineral Resources statement, transcribed from the image on page 10 of the FY2026 annual report]
Resource opening balance and grade (1 July 2022): Dolphin Indicated Mineral Resource 9.60 Mt at 0.90% WO3, 8.64 MMTU contained;
Bold Head Indicated 1.61 Mt at 0.92% WO3 (1.48 MMTU), Bold Head Inferred 0.15 Mt at 0.85% WO3 (0.13 MMTU), Bold Head total 1.76 Mt
at 0.91% WO3 (1.61 MMTU); total 11.36 Mt at 0.91% WO3 (the printed total contained metal reads 1.03).
Reserve opening balance and grade (1 July 2022): Dolphin Probable Ore Reserve 4.43 Mt at 0.92% WO3, 4.08 MMTU; Bold Head Probable
0.45 Mt at 0.89% WO3, 0.40 MMTU; total 4.88 Mt at 0.92% WO3, 4.48 MMTU.
Footnotes: Dolphin figures from the 16 Dec 2020 Revised Feasibility Study (King Island Scheelite), reserve cut-off 0.7% WO3 underground
and 0.2% open cut, resource cut-off 0.2% WO3; Bold Head from the 26 Jun 2023 maiden reserve (0.7% WO3 cut-off). The company states no
update other than depletion following its annual review for the year ended 30 June 2026."""

# key, file, pages (or 'all'), project_id, occurrence_id, company_id, title, document_type, publication_date, url, label,
# resources: (occurrence_id or None=doc occurrence, commodity_id, class, standard, eff_date, Mt, grade, grade_unit, contained, contained_unit, note)
# facts: (fact_type, numeric, unit, text)
P = [
 ("watershed_dfs", "watershed_dfs_20261115.pdf", (1, 45), 756, 1096019, 326,
  "Tungsten Mining NL - Watershed Tungsten Project Definitive Feasibility Study, Queensland: ASX announcement (16 Nov 2026)",
  "Feasibility Study Announcement (JORC)", "2026-11-16", "https://asx.api.markitdigital.com/asx-research/1.0/file/2924-03161723-6A1355039", "Watershed DFS 2026",
  [(None, W, "Probable", JORC, "2026-11-16", 36.6, 0.124, "% WO3", 45.5, "kt WO3", "Allan Earl (Snowden Optiro); 0.04% WO3 cut-off; no Inferred converted; 10% of pit material is Inferred and scheduled as ore (p18)")],
  [("fs_npv_pretax_8pct", 1569, "A$M", "Pre-tax NPV8, real ungeared, valued at 1 Nov 2026, at Fastmarkets LoM average APT US$1,500/mtu; Ore Reserve-only case A$1,400M; at spot US$2,675/mtu A$4,121M (p1, p18)"),
   ("fs_npv_posttax_8pct", 1105, "A$M", "Post-tax NPV8 (p1, p4)"),
   ("fs_irr_pretax", 70, "%", "Pre-tax IRR; pre-tax payback 18 months from first revenue (p1)"), ("fs_irr_posttax", 57, "%", "Post-tax IRR; post-tax payback 20 months (p4)"),
   ("fs_initial_capex", 264.4, "A$M", "Total pre-production capital incl. contingency (April 2026 basis); go-forward A$206.6M from Nov 2026 after A$57.8M already committed (p4-5)"),
   ("fs_sustaining_capex", 88.8, "A$M", "LoM sustaining capital; total LoM capital incl. leasing A$370M (p5, p56)"),
   ("fs_peak_funding", 277, "A$M", "Peak unlevered funding requirement; ~A$255M still to fund; targeting up to ~70% senior debt (p10)"),
   ("fs_mine_life", 13.1, "years", "Processing life 13.1 years (mining 10.2 years); 3.5 Mtpa crusher; first production targeted June 2027; FID targeted Dec 2026 (p1, p5)"),
   ("fs_price_assumption", 1500, "US$/mtu APT", "Fastmarkets life-of-mine average APT price (p1)"),
   ("fs_c1_cost", 440, "US$/mtu WO3", "LoM C1 cash cost US$440/mtu (A$629/mtu) (p1, p36)"), ("fs_aisc", 538, "US$/mtu WO3", "LoM AISC US$538/mtu (A$768/mtu) (p36)"),
   ("fs_mining_cost", 26.66, "A$/t ore", "Mining (contract) A$26.66 per tonne of ore, 54.9% of C1 (operating cost summary, p36)"),
   ("fs_opex_per_t", 48.5, "A$/t ore", "Production cost per tonne of ore (key outcomes table, p5)")]),
 ("watershed_mre", "watershed_mre_20260618.pdf", (1, 14), 756, 1096019, 326,
  "Tungsten Mining NL - Watershed Updated Mineral Resource Estimate (JORC 2012), Queensland: ASX announcement (18 Jun 2026)",
  "Mineral Resource Estimate Announcement (JORC)", "2026-06-18", "https://announcements.asx.com.au/asxpdf/20260618/pdf/070r74syw3bpvc.pdf", "Watershed MRE Jun 2026",
  [(None, W, "Measured", JORC, "2026-06-18", 12.5, 0.126, "% WO3", None, None, "0.04% WO3 cut-off (lowered from 0.05%); total M+I+Inf 69.7 Mt at 0.109% WO3 for 76.0 kt WO3 (p2)"),
   (None, W, "Indicated", JORC, "2026-06-18", 41.9, 0.104, "% WO3", None, None, "0.04% WO3 cut-off (p2)"),
   (None, W, "Inferred", JORC, "2026-06-18", 15.3, 0.112, "% WO3", None, None, "0.04% WO3 cut-off (p2)")],
  []),
 ("watershed_pee", "watershed_pee_20260618.pdf", (1, 20), 756, 1096019, 326,
  "Tungsten Mining NL - Watershed Preliminary Economic Evaluation: ASX announcement (18 Jun 2026; superseded by the Nov 2026 DFS)",
  "Preliminary Economic Evaluation (JORC)", "2026-06-18", "https://announcements.asx.com.au/asxpdf/20260618/pdf/070rjjdch4my9x.pdf", "Watershed PEE Jun 2026 (superseded)",
  [], []),
 ("mulgine_pfs", "mtmulgine_pfs_20260831.pdf", (1, 24), 753, 783549, 326,
  "Tungsten Mining NL - Mt Mulgine Tungsten Project Pre-Feasibility Study, Western Australia: ASX announcement (1 Sep 2026)",
  "Pre-Feasibility Study Announcement (JORC)", "2026-09-01", "https://asx.api.markitdigital.com/asx-research/1.0/file/2924-03129861-6A1341546", "Mt Mulgine PFS 2026",
  [(None, W, "Probable", JORC, "2026-09-01", 144, 0.10, "% WO3", None, None, "Mulgine Trench updated reserve (Sep 2026), 0.05% WO3 cut-off; also 287 ppm Mo, 0.12 g/t Au, 6.2 g/t Ag, 0.04% Cu; maiden reserve Jan 2021 was 135 Mt (p10). Resource unchanged since May 2020 (Indicated 175 Mt, Inferred 72 Mt at 0.11% WO3)")],
  [("fs_npv_pretax_8pct", 6823, "A$M", "Pre-tax NPV8, base case 8 Mtpa, Fastmarkets forecast LoM US$1,509/mtu APT; spot case (US$3,088/mtu) A$15,553M; 16 Mtpa expansion case A$8,195M (p2-3)"),
   ("fs_npv_posttax_8pct", 4796, "A$M", "Post-tax NPV8, base case 8 Mtpa (p3)"),
   ("fs_irr_pretax", 55, "%", "Pre-tax IRR, base case (p3)"), ("fs_irr_posttax", 48, "%", "Post-tax IRR; post-tax payback 32 months from first revenue (p3)"),
   ("fs_initial_capex", 870, "A$M", "Initial (Stage 1, 2027-29) development capital incl. contingency, +/-25% AACE Class 3/4; Stage 2 expansion +A$420M (p1-3)"),
   ("fs_mine_life", 21.9, "years", "Life of mine 21.9 years at 8 Mtpa; 173 Mt mill feed at 0.11% WO3, 13% Inferred; first production targeted Q2 2029, FID Q1 2028 (p2-3)"),
   ("fs_price_assumption", 1509, "US$/mtu APT", "Fastmarkets forecast LoM average (p2-3)"),
   ("fs_c1_cost", 53, "US$/mtu WO3", "C1 cash cost per mtu WO3 (headline, p1); gross average cash cost US$345.73/mtu before by-product credits (p3)"),
   ("fs_aisc", 127, "US$/mtu WO3", "AISC net of by-product credits, US$127 (A$181) per mtu (p1, p3)"),
   ("fs_mining_cost", 10.84, "A$/t milled", "Mining A$10.84 per tonne milled; A$6.13 per tonne of total material mined (p18)"),
   ("fs_opex_per_t", 35.40, "A$/t ore", "Production costs per tonne of ore, base case (p3); processing A$24.53/t milled (p18)")]),
 ("molyhil_ss", "molyhil_scoping_20260428.pdf", (3, 72), 750, 1095835, 323,
  "Tivan Ltd - Molyhil Tungsten Project Scoping Study, Northern Territory: ASX announcement (29 Apr 2026)",
  "Scoping Study Announcement (JORC)", "2026-04-29", "https://asx.api.markitdigital.com/asx-research/1.0/file/2924-03083691-6A1322588", "Molyhil Scoping 2026",
  [(None, W, "Measured", JORC, None, 1.16, 0.34, "% WO3", 3.9, "kt WO3", "2024 open-pit MRE by H&S Consultants for Investigator Resources, above 0.05% WO3 and 150mRL; 0.11% Mo (Table 4, p27)"),
   (None, W, "Indicated", JORC, None, 1.67, 0.27, "% WO3", 4.6, "kt WO3", "2024 MRE (H&S Consultants); 0.10% Mo (p27)"),
   (None, W, "Inferred", JORC, None, 1.82, 0.20, "% WO3", 3.6, "kt WO3", "2024 MRE (H&S Consultants); total 4.65 Mt at 0.26% WO3, 12.1 kt WO3 (p27)")],
  [("fs_npv_pretax_8pct", 534.3, "A$M", "Pre-tax NPV8, real, NPV date June 2028; pre-tax payback 0.8 years (p62)"),
   ("fs_npv_posttax_8pct", 355.0, "A$M", "Post-tax NPV8; post-tax payback 1.1 years (p62)"),
   ("fs_irr_pretax", 114.2, "%", "Pre-tax IRR (p62)"), ("fs_irr_posttax", 79.1, "%", "Post-tax IRR (p62)"),
   ("fs_initial_capex", 187.3, "A$M", "Pre-production capital incl. 25% contingency (A$187.4M in the cautionary text); underground development A$20.5M in 2034; sustaining A$17.8M (p67)"),
   ("fs_mine_life", 9, "years", "Production July 2029 to June 2038 at 530 ktpa; open pit ~7 years then underground years 7-9; 3.99 Mt scheduled, 23.5% Inferred (p3, p65, p67)"),
   ("fs_price_assumption", 1000, "US$/mtu WO3", "STEPPED price: US$1,250/mtu years 1-3, US$1,000 years 4-6, US$750 years 7-9; Mo US$30/lb (p65, p67)"),
   ("fs_mining_cost", 42.0, "A$/t ore", "Mining costs A$42.0 per tonne ore (A$191.1/mtu) (Table 13, p65)"),
   ("fs_opex_per_t", 90.5, "A$/t ore", "Operating cost per tonne ore treated (A$33.2/t net of Mo by-product credits); A$411.2/mtu gross, A$151.1/mtu net (p65, p67)")]),
 ("lindsay_ss", "mtlindsay_scoping_20260929.pdf", (1, 25), 752, 1095571, 325,
  "Critica Ltd (formerly Venture Minerals) - Mt Lindsay Tin-Tungsten Project Scoping Study, Tasmania: ASX announcement (29 Sep 2026)",
  "Scoping Study Announcement (JORC)", "2026-09-29", "https://announcements.asx.com.au/asxpdf/20260929/pdf/074n5nyx5ddbx0.pdf", "Mt Lindsay Scoping 2026",
  [(None, W, "Indicated", JORC, "2026-09-14", 12, 0.17, "% WO3", 20, "kt WO3", "Main + No.2 deposits at 0.4% SnEq cut-off (1.22% SnEq); same tonnage as the Sn row - never add W and Sn rows (Table 8, p15)"),
   (None, W, "Inferred", JORC, "2026-09-14", 2.3, 0.12, "% WO3", 2.7, "kt WO3", "0.85% SnEq (Table 8, p15)"),
   (None, SN, "Indicated", JORC, "2026-09-14", 12, 0.24, "% Sn", 28, "kt Sn", "Same tonnage as the WO3 row (Table 8, p15)"),
   (None, SN, "Inferred", JORC, "2026-09-14", 2.3, 0.16, "% Sn", 3.8, "kt Sn", "Same tonnage as the WO3 row (Table 8, p15)")],
  [("fs_npv_pretax_8pct", 1415.6, "A$M", "Pre-tax NPV8, base case 1.0 Mtpa underground, APT US$2,500/mtu, tin US$45,000/t; tungsten ~75% of revenue (p4-5)"),
   ("fs_npv_posttax_8pct", 1006.0, "A$M", "After-tax NPV8; payback 1.92 years (p4)"),
   ("fs_irr_pretax", 64.9, "%", "Pre-tax IRR (p4)"), ("fs_irr_posttax", 55.6, "%", "After-tax IRR (p4)"),
   ("fs_initial_capex", 244.5, "A$M", "Pre-production capital; total LOM capital incl. sustaining and closure A$441.8M; accuracy -25%/+50% (p2, p4)"),
   ("fs_mine_life", 11.6, "years", "Processing schedule 11.6 years (mining schedule 13.5 years); 10.9 Mt processed, ~8% Inferred (p4)"),
   ("fs_price_assumption", 2500, "US$/mtu APT", "Base-case APT price; tin US$45,000/t (p5, p15)")]),
 ("ocallaghans_mre", "ocallaghans_mre_20260329.pdf", (1, 9), 754, 784555, 327,
  "Greatland Resources - December 2025 O'Callaghans Mineral Resource Statement, Western Australia: ASX announcement (30 Mar 2026)",
  "Mineral Resource Estimate Announcement (JORC)", "2026-03-30", "https://asx.api.markitdigital.com/asx-research/1.0/file/2924-03073258-6A1318361", "O'Callaghans MRE Dec 2025",
  [(None, W, "Indicated", JORC, "2025-12-31", 65, 0.35, "% WO3", 232, "kt WO3", "NSR cut-off at US$450/mtu APT; 0.30% Cu, 0.58% Zn, 0.28% Pb; no current study (Newcrest 2014 PFS only) (Table 1, p3)"),
   (None, W, "Inferred", JORC, "2025-12-31", 4, 0.31, "% WO3", 14, "kt WO3", "Total 70 Mt at 0.35% WO3, 246 kt WO3 (Table 1, p3)")],
  []),
 ("g6m_ar", "g6m_annual_report_fy2026.pdf", (1, 17), 749, 1095226, 322,
  "Group 6 Metals Ltd - Annual Report for the year ended 30 June 2026 (Dolphin tungsten mine, King Island, Tasmania; reserves and resources statement)",
  "Annual Report", "2026-09-25", "https://asx.api.markitdigital.com/asx-research/1.0/file/2924-03140249-2A1699588", "G6M Annual Report FY2026",
  [(None, W, "Indicated", JORC, "2022-07-01", 9.60, 0.90, "% WO3", 8.64, "Mmtu WO3", "Dolphin opening balance 1 Jul 2022 (from Dec 2020 Revised FS); FY2026 annual report: no update other than depletion; 0.2% WO3 cut-off (p10 image)"),
   (None, W, "Probable", JORC, "2022-07-01", 4.43, 0.92, "% WO3", 4.08, "Mmtu WO3", "Dolphin opening balance 1 Jul 2022; cut-off 0.7% WO3 underground, 0.2% open cut; mining since then not deducted in the statement (p10 image)"),
   (1094932, W, "Indicated", JORC, "2023-06-26", 1.61, 0.92, "% WO3", 1.48, "Mmtu WO3", "Bold Head (Group 6 Metals, King Island) per FY2026 annual report p10 (maiden reserve release 26 Jun 2023)"),
   (1094932, W, "Inferred", JORC, "2023-06-26", 0.15, 0.85, "% WO3", 0.13, "Mmtu WO3", "Bold Head per FY2026 annual report p10"),
   (1094932, W, "Probable", JORC, "2023-06-26", 0.45, 0.89, "% WO3", 0.40, "Mmtu WO3", "Bold Head maiden reserve, 0.7% WO3 cut-off; to be mined after Dolphin open cut (p10; 26 Jun 2023 release)")],
  []),
 ("boldhead_2023", "g6m_boldhead_reserve_20230626.pdf", (1, 14), 749, 1094932, 322,
  "Group 6 Metals Ltd - Bold Head Maiden Mineral Reserve Estimate, King Island, Tasmania: ASX announcement (26 Jun 2023)",
  "Ore Reserve Announcement (JORC)", "2023-06-26", "https://asx.api.markitdigital.com/asx-research/1.0/file/2924-02679478-2A1456629", "Bold Head reserve 2023",
  [], []),
 ("eqr_ar", "eqr_annual_report_2026.pdf", (1, 25), 751, None, 324,
  "EQ Resources Ltd - Annual Report 2026 (Mt Carbine, Queensland, and Barruecopardo, Spain; resources and reserves as at 30 June 2026)",
  "Annual Report", "2026-09-30", "https://announcements.asx.com.au/asxpdf/20260930/pdf/074px4sgpjwyz2.pdf", "EQR Annual Report 2026",
  [(354259, W, "Measured", JORC, "2026-06-30", 6.85, 0.177, "% WO3", 1.214, "Mmtu WO3", "Barruecopardo (Saloro, 100% EQR) in-situ; change from 2025 is depletion only; CP Jorg Pohl (p13)"),
   (354259, W, "Indicated", JORC, "2026-06-30", 9.52, 0.177, "% WO3", 1.683, "Mmtu WO3", "Barruecopardo in-situ (p13)"),
   (354259, W, "Inferred", JORC, "2026-06-30", 3.85, 0.259, "% WO3", 0.998, "Mmtu WO3", "Barruecopardo in-situ; resource subtotal 20.22 Mt at 0.193% WO3 (p13)"),
   (354259, W, "Proven", JORC, "2026-06-30", 2.40, 0.14, "% WO3", 0.330, "Mmtu WO3", "Barruecopardo open cut Proved; plus Proved stockpiles 0.05 Mt ore (0.10%), 0.18 Mt marginal (0.05%), 0.32 Mt scalping (0.06%) - total reserve 12.16 Mt at 0.13% WO3 incl. stockpiles; CP J.M. Montero (p13)"),
   (354259, W, "Probable", JORC, "2026-06-30", 9.21, 0.14, "% WO3", 1.255, "Mmtu WO3", "Barruecopardo open cut Probable; open cut total 11.61 Mt at 0.14% (p13)"),
   (1096100, W, "Indicated", JORC, "2026-06-30", 17.34, 0.280, "% WO3", 4.936, "Mmtu WO3", "Mt Carbine in-situ; depletion only since Measured Group May 2023 MRE; CP Michael Mills (Xenith) (p18)"),
   (1096100, W, "Inferred", JORC, "2026-06-30", 10.64, 0.300, "% WO3", 3.201, "Mmtu WO3", "Mt Carbine in-situ; in-situ subtotal 28.00 Mt at 0.29% (p18)"),
   (1096100, W, "Indicated", JORC, "2026-06-30", 9.38, 0.075, "% WO3", 0.704, "Mmtu WO3", "Mt Carbine LOW-GRADE STOCKPILE (LGSP), not in-situ; total resource incl. LGSP 40.80 Mt at 0.22% WO3 (p18)"),
   (1096100, W, "Inferred", JORC, "2026-06-30", 3.41, 0.068, "% WO3", 0.221, "Mmtu WO3", "Mt Carbine LGSP Inferred, two lines in the statement (2.58 Mt at 0.070% and 0.83 Mt at 0.060%) combined here (p18)"),
   (1096100, W, "Probable", JORC, "2026-06-30", 4.47, 0.32, "% WO3", 1.417, "Mmtu WO3", "Mt Carbine open cut; CP Lee White (Xenith) (p18)"),
   (1096100, W, "Probable", JORC, "2026-06-30", 9.38, 0.08, "% WO3", 0.704, "Mmtu WO3", "Mt Carbine LOW-GRADE STOCKPILE reserve; total reserve 13.85 Mt at 0.15% WO3 (p18)")],
  []),
 ("sangdong_tr", "sangdong_ni43101_2025.pdf", [(17, 30), (319, 334)], SANGDONG, 322557, 722,
  "Adam Wheeler for Almonty Industries - NI 43-101 and JORC (2012) Technical Report on the Mineral Resources and Reserves of the Sangdong Project, South Korea (effective 28 Feb 2025): Section 1 Summary, Section 22 economics and Sections 25-26",
  "NI 43-101 Technical Report (summary sections)", "2025-07-09", "https://almonty.com/wp-content/uploads/2025/09/Sangdong_NI43_JORC_Tech_Rep_March25_v3.pdf", "Sangdong TR 2025",
  [(None, W, "Indicated", NI, "2025-02-28", 8.029, 0.51, "% WO3", None, None, "0.15% WO3 cut-off at US$450/mtu APT; 0.06% MoS2; inclusive of reserves; also JORC-consistent (Table 25-1, p329)"),
   (None, W, "Inferred", NI, "2025-02-28", 50.686, 0.43, "% WO3", None, None, "0.05% MoS2 (Table 25-1, p329)"),
   (None, W, "Probable", NI, "2025-02-28", 8.579, 0.42, "% WO3", 36.14, "kt WO3", "Stope cut-offs 0.16-0.18% WO3; ~14 years at 640 ktpa; CP/QP Adam Wheeler. The 2016 reserve was 7.9 Mt at 0.45% (Table 25-2, p330)")],
  [("fs_npv_posttax_5pct", 343.7, "US$M", "After-tax NPV5, 'onwards only' (cash flows from 2025, excluding capital spent before 2025), APT US$450/mtu; the report text also gives US$271.3M for the whole project from 2021 (p322-323)"),
   ("fs_npv_pretax_5pct", 447.4, "US$M", "Pre-tax NPV5, onwards only (Table 22-3, p323)"),
   ("fs_irr_posttax", 49.5, "%", "After-tax IRR, whole project; after-tax payback 1.77 years (onwards only) (p323)"), ("fs_irr_pretax", 62.5, "%", "Pre-tax IRR, whole project (p323)"),
   ("fs_mine_life", 14, "years", "~14 years at 640 ktpa mill capacity (Phase I); Phase I commissioned 2026 (p330)"),
   ("fs_price_assumption", 450, "US$/mtu APT", "Base case APT US$450/mtu (range 370-510), received price factor 78% (Table 22-2, p321)"),
   ("fs_c1_cost", 126.8, "US$/mtu WO3", "Cash cost = operating cost / recovered MTUs (Table 22-3, p323)"), ("fs_aisc", 136.3, "US$/mtu WO3", "AISC (Table 22-3, p323)"),
   ("fs_mining_cost", 25.23, "US$/t ore", "Average stoping (mining) cost per tonne ore, contractor-operated; processing US$15.55/t, G&A US$5.02/t (Table 22-2, p321)"),
   ("fs_opex_per_t", 45.8, "US$/t ore", "Assumed total operating cost per tonne used for the resource cut-off (Table 25-1 note 9, p329)")]),
 ("almonty_aif", "almonty_aif_fy25.pdf", (1, 25), None, 354255, 722,
  "Almonty Industries - Annual Information Form for FY2025 (Mar 2026): Panasqueira (Portugal), Sangdong (Korea), Los Santos (Spain, planned closure) business description",
  "Annual Information Form", "2026-03-31", "https://almonty.com/wp-content/uploads/2026/03/AII-AIF-FY25CAN_DMS_1015843488.1.pdf", "Almonty AIF FY2025",
  [], []),
 ("nuiphao_ar", "nuiphao_mht_ar2025.pdf", (1, 25), None, 1225892, None,
  "Masan High-Tech Materials - Annual and Sustainability Report 2025 (Nui Phao tungsten-polymetallic mine, Viet Nam; reserves under Vietnamese national licensing, not JORC/NI 43-101)",
  "Annual Report", "2026-04-15", "https://masanhightechmaterials.com/wp-content/uploads/2026/04/EN_AnnualReport_2025.pdf", "MHT Annual Report 2025",
  [], []),
 ("borralha_pea", "borralha_pea_release_20260302.txt", "all", 333, 475155, 407,
  "Allied Critical Metals (Borralha holder Mineralia) - Borralha Tungsten Project Preliminary Economic Assessment results release, Portugal (2 Mar 2026; NI 43-101 PEA report filed on SEDAR+ 14 Apr 2026)",
  "PEA Results Release (NI 43-101)", "2026-03-02", "https://alliedcritical.com/2026/03/02/allied-critical-metals-delivers-robust-initial-pea-at-the-borralha-project/", "Borralha PEA 2026",
  [],
  [("fs_npv_posttax_8pct", 182.7, "C$M", "After-tax NPV8 BASE case at Argus long-term forecast (~US$704/mtu average; mine design at US$659) = US$134.0M, IRR 27.2%; at a flat US$1,000/mtu C$473.4M (US$346.6M), IRR 48.8%; at US$1,500/mtu C$963.8M (US$706.4M), IRR 78.4%; PEA includes Inferred"),
   ("fs_irr_posttax", 27.2, "%", "After-tax IRR, base case (Argus forecast); 48.8% at US$1,000/mtu"),
   ("fs_initial_capex", 124.2, "C$M", "Initial capital ~C$124.2M (US$91M); 4.2-year payback (US$1,000 case)"),
   ("fs_mine_life", 11, "years", "Initial 11-year mine plan, Santa Helena Breccia only, 1.4 Mtpa underground, ~1,708 t WO3/yr average (peak 2,388 t)"),
   ("fs_price_assumption", 704, "US$/mtu WO3", "Base case = Argus long-term forecast averaging ~US$704/mtu"),
   ("fs_aisc", 303, "US$/mtu WO3", "AISC ~US$303/mtu (C$413.84)"),
   ("fs_opex_per_t", 49, "US$/t processed", "LoM average operating cost per tonne processed (~US$245/mtu)")]),
]
# Pilot Mountain (Guardian Metal, PFS 30 Jun 2026) and Mactung (Fireweed, 2023 NI 43-101) are not here: their hosts block automated
# downloads (LSE RNS / SEDAR+); the user downloads them manually.


def study_name(title):
    study = re.sub(r"\s*:.*$", "", title)
    if not re.search(r"\b(19|20)\d\d\b", study):
        m = re.search(r"\b\d{1,2} [A-Z][a-z]{2,8} (19|20)\d\d\b|\b[A-Z][a-z]{2,8} (19|20)\d\d\b|\b(19|20)\d\d\b", title)
        if m: study += f" ({m.group(0)})"
    return study


def text_of(key, fname, pages):
    path = f"{ROOT}/{fname}"
    if fname.endswith(".txt"):
        return path, open(path, encoding="utf-8").read()
    d = fitz.open(path)
    ranges = [pages] if isinstance(pages, tuple) else pages
    out = []
    for a, b in ranges:
        for i in range(a - 1, min(b, d.page_count)):
            out.append(f"[page {i + 1}]\n{d[i].get_text()}")
        out.append("\n[...]\n")
    if key == "g6m_ar":
        out.append(G6M_TABLE)
    return path, "\n".join(out)


def embed(texts):
    for attempt in range(4):
        try:
            r = requests.post("https://api.voyageai.com/v1/embeddings", headers={"Authorization": f"Bearer {ENV['VOYAGE_API_KEY']}"},
                              json={"input": texts, "model": "voyage-3-large", "input_type": "document"}, timeout=180)
            r.raise_for_status()
            return [d["embedding"] for d in r.json()["data"]]
        except Exception as e:
            print("embed retry", attempt, e, file=sys.stderr); time.sleep(3 + 3 * attempt)
    raise RuntimeError("embedding failed")


def chunks_of(text, label):
    page, out, buf, start = 1, [], [], None
    for tok in re.split(r"(\[page \d+\])", text):
        m = re.fullmatch(r"\[page (\d+)\]", tok)
        if m: page = int(m.group(1)); continue
        for w in tok.split():
            if start is None: start = page
            buf.append(w)
            if len(buf) >= TARGET:
                out.append((start, " ".join(buf))); buf = buf[-OVERLAP:]; start = page
    if len(buf) > OVERLAP or not out: out.append((start or 1, " ".join(buf)))
    return [(p, f"[{label}] {t}") for p, t in out]


g = psycopg2.connect(host=ENV["LITHODAT_DB_HOST"], port=ENV["LITHODAT_DB_PORT"], dbname="interzona_cm", user=ENV["LITHODAT_DB_USER"], password=ENV["LITHODAT_DB_PASSWORD"])
c = g.cursor()
LINKS = {749: 1095226, 750: 1095835, 752: 1095571, 754: 784555, 756: 1096019, 753: 783549}

if UNDO:
    c.execute("DELETE FROM docs.extracted_facts WHERE fact_data->>'loaded_by' = %s", (TAG,)); nf = c.rowcount
    c.execute("DELETE FROM core.resource_estimates WHERE created_by = %s", (TAG,)); nr = c.rowcount
    c.execute("DELETE FROM docs.document_chunks WHERE document_id IN (SELECT document_id FROM docs.documents WHERE created_by = %s)", (TAG,)); nc = c.rowcount
    c.execute("DELETE FROM docs.documents WHERE created_by = %s", (TAG,)); nd = c.rowcount
    c.execute("DELETE FROM core.projects WHERE created_by = %s", (TAG,)); np_ = c.rowcount
    c.execute("UPDATE core.projects SET occurrence_id = NULL WHERE project_id IN (749,750,752,754,756) AND modified_by = %s", (TAG,))
    c.execute("UPDATE core.projects SET occurrence_id = 813885 WHERE project_id = 753 AND modified_by = %s", (TAG,))
    c.execute("UPDATE core.projects SET status = 'EXPLORATION' WHERE project_id = 756 AND modified_by = %s", (TAG,))
    g.commit(); print("UNDO facts", nf, "resources", nr, "chunks", nc, "docs", nd, "projects", np_); sys.exit()

c.execute("SELECT count(*) FROM docs.documents WHERE created_by = %s", (TAG,))
assert c.fetchone()[0] == 0 or DRY, "already loaded - run --undo first"
c.execute("SELECT project_id, occurrence_id FROM core.projects WHERE project_id = ANY(%s)", (list(LINKS),)); print("project links before:", c.fetchall())

if not DRY:
    for pid, occ in LINKS.items():
        c.execute("UPDATE core.projects SET occurrence_id = %s, modified_by = %s, modified_date = now() WHERE project_id = %s", (occ, TAG, pid))
    c.execute("UPDATE core.projects SET status = 'DEVELOPMENT', modified_by = %s, modified_date = now() WHERE project_id = 756", (TAG,))
    c.execute("""INSERT INTO core.projects (company_id, name, jurisdiction_id, status, primary_commodity_id, geom, description, occurrence_id, asset_type, created_by)
                 SELECT 722, 'Sangdong Tungsten Mine', o.jurisdiction_id, 'PRODUCER', 1103, o.geom,
                 'Almonty Industries (100%% via Almonty Korea Tungsten). Underground scheelite mine, Gangwon-do, South Korea; Phase I (640 ktpa) commissioned 2026, Phase II planned. NI 43-101/JORC reserve 8.58 Mt at 0.42%% WO3 (28 Feb 2025).',
                 o.occurrence_id, 'MINE', %s FROM core.occurrences o WHERE o.occurrence_id = 322557 RETURNING project_id""", (TAG,))
    sang = c.fetchone()[0]
else:
    sang = -1
tot_c = tot_r = tot_f = 0
for key, fname, pages, pid, occ, comp, title, dtype, pdate, url, label, res, facts in P:
    if pid == SANGDONG: pid = sang
    jur = None
    if occ:
        c.execute("SELECT jurisdiction_id FROM core.occurrences WHERE occurrence_id = %s", (occ,)); jur = c.fetchone()[0]
    path, text = text_of(key, fname, pages)
    text = re.sub(r"[ \t]+", " ", text)
    ch = chunks_of(text, label)
    assert len(dtype) <= 50, dtype
    for r in res: assert len(r[7] or "") <= 20 and len(r[9] or "") <= 20, r
    if DRY:
        print(f"DRY {key:16s} words={len(text.split()):6d} chunks={len(ch):3d} res={len(res)} facts={len(facts)} occ={occ} pid={pid}"); tot_c += len(ch); continue
    vecs = []
    for i in range(0, len(ch), 16):
        vecs += embed([x[1] for x in ch[i:i + 16]]); time.sleep(0.2)
    c.execute("""INSERT INTO docs.documents (title, domain, document_type, company_id, project_id, occurrence_id, jurisdiction_id, publication_date, source_url,
                 file_path, page_count, language, is_active, created_by) VALUES (%s,'TECHNICAL_REPORT',%s,%s,%s,%s,%s,%s,%s,%s,NULL,'en',true,%s) RETURNING document_id""",
              (title, dtype, comp, pid, occ, jur, pdate, url, path.replace("/", "\\"), TAG))
    did = c.fetchone()[0]
    for idx, ((pg, txt), v) in enumerate(zip(ch, vecs)):
        c.execute("""INSERT INTO docs.document_chunks (document_id, domain, chunk_index, page_number, section_heading, content, token_count, embedding,
                     embedding_model, embedding_version, section_type, company_id, project_id, occurrence_id, jurisdiction_id)
                     VALUES (%s,'TECHNICAL_REPORT',%s,%s,NULL,%s,%s,%s::vector,'voyage-3-large',%s,'BODY',%s,%s,%s,%s)""",
                  (did, idx, pg, txt, len(txt.split()), "[" + ",".join(f"{x:.6f}" for x in v) + "]", VERSION, comp, pid, occ, jur))
    for (rocc, cid, cls, std, eff, t, gr, gu, cm, cmu, note) in res:
        c.execute("""INSERT INTO core.resource_estimates (occurrence_id, commodity_id, classification, reporting_standard, effective_date, tonnage, tonnage_unit,
                     grade, grade_unit, contained_metal, contained_metal_unit, competent_person, source_document_id, is_active, created_by)
                     VALUES (%s,%s,%s,%s,%s,%s,'Mt',%s,%s,%s,%s,%s,%s,true,%s)""", (rocc or occ, cid, cls, std, eff, t, gr, gu, cm, cmu, note, did, TAG))
        tot_r += 1
    study = study_name(title)
    for (ft, num, unit, txt) in facts:
        c.execute("""INSERT INTO docs.extracted_facts (document_id, occurrence_id, project_id, company_id, fact_type, fact_value_text, fact_value_numeric, fact_value_unit,
                     fact_data, extraction_confidence) VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,'HIGH')""",
                  (did, occ, pid, comp, ft, txt, num, unit, json.dumps({"study": study, "source": label, "loaded_by": TAG})))
        tot_f += 1
    c.execute("""INSERT INTO docs.extracted_facts (document_id, occurrence_id, project_id, company_id, fact_type, fact_value_text, fact_data, extraction_confidence)
                 VALUES (%s,%s,%s,%s,'full_report_reference',%s,%s,'HIGH')""", (did, occ, pid, comp, url, json.dumps({"study": study, "loaded_by": TAG})))
    tot_f += 1
    g.commit(); tot_c += len(ch)
    print(f"OK doc {did} {key}: {len(ch)} chunks, {len(res)} resource rows, {len(facts) + 1} facts", flush=True)
print("TOTAL chunks", tot_c, "resource rows", tot_r, "facts", tot_f, "sangdong project", sang)
g.close()
