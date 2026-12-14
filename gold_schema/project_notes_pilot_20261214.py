"""Project notes pilot (14 Dec 2026): the TIN and RARE-EARTH project paragraphs of the app note (src/lib/schema-context.ts, documents topic)
rewritten as core.project_notes rows (see project_notes_schema_20261214.py). The chat tool project_brief and the search_documents /
read_document results now carry these notes, so the paragraphs can leave the app note. Wording follows the app-note paragraphs as of
commit c0058cb (14 Dec 2026). --undo removes the rows.
Usage: python -E -X utf8 project_notes_pilot_20261214.py [--undo]
"""
import os, sys, psycopg2

TAG = "claude_project_notes_pilot_20261214"
N = [  # (project_id, kind, note, source_document_id)
 # ---- TIN (documents 985-1000) ----
 (3949, "basis", "Resources and reserves come from the April 2022 NI 43-101 technical report (doc 985). The Mpama North figures date from 2019 (resource 30 Jun 2019, reserve 31 Dec 2019) and much has been mined since - say they are old.", 985),
 (3949, "study_status", "The 2022 report is a PEA on Mpama South with NO NPV or IRR; there is no NPV for Bisie in the library.", 985),
 (3949, "caution", "Current output, AISC and guidance are in the Q3 2026 MD&A (doc 997), which says an updated resource estimate is due in late Q4 2026. The occurrence position is approximate (centre of permit PE13155).", 997),
 (3949, "ownership", "Alphamin holds 84.14%; figures are on a 100% basis.", 985),
 (3955, "ownership", "Tasmania Tin Joint Venture, 50/50; Metals X holds 50%. Figures are on a 100% basis.", 1000),
 (3955, "basis", "Resource at 31 Mar 2026: Renison Bell 21.8 Mt at 1.38% Sn (300 kt Sn) plus the separate Rentails tailings resource 27.5 Mt at 0.43% Sn. Ore Reserve at 31 Mar 2026: 8.28 Mt at 1.34% Sn for 111.2 kt Sn, about 9.5 years, released 8 Dec 2026 (doc 1000 holds only the first two pages of that release).", 1000),
 (3955, "caution", "Producing mine; no NPV in the library. Older Geoscience Australia resource rows sit on the same occurrence - quote the newest effective date.", 993),
 (3956, "study_status", "Producing. The FY2026 annual report (year to 28 Feb 2026) has NO tabulated resource or reserve and no study economics - operating figures only.", 994),
 (3957, "basis", "The 2025 annual report gives tin TONNES only: resource 799,592 t Sn and reserve 313,000 t Sn, split onshore/offshore, with no ore tonnage, grade, classification or reporting code. Rows are labelled 'Measured+Indicated+Inferred' / 'Proven+Probable' only as totals - say so.", 995),
 (3958, "study_status", "The 4Q25 results give production and costs only - no reserves, resources or study economics.", 996),
 (3958, "caution", "Minsur sold Taboca (the Pitinga mine, Brazil) in 2025.", 996),
 (3953, "basis", "DFS April 2025: NPV in A$, capex in EUR (149.3M), operating costs in US$ - keep each currency. Maiden Ore Reserve 15.9 Mt at 0.36% Sn.", 990),
 (3953, "price_case", "Base case US$30,000/t Sn.", 990),
 (3953, "caution", "The occurrence point is the Fuente Obejuna town position, not the deposit.", 990),
 (3952, "price_case", "DFS base case US$26,000/t Sn; a spot-price case is in the text.", 989),
 (3952, "caution", "Metals X made a cash offer for First Tin (the owner) in November 2026.", None),
 (755, "study_status", "PFS August 2026 with NO Ore Reserve; about a third of the production target is Inferred resource.", 991),
 (755, "price_case", "US$45,000/t Sn, US$1,500/mtu WO3 and US$50/oz Ag (tin-tungsten-silver).", 991),
 (3954, "study_status", "Latest economics are the September 2024 SCOPING study (pre-tax NPV8 A$122M at US$28,000/t Sn), which PRE-DATES the February 2026 Queen Hill and July 2026 Severn resource updates. No PFS had been released as of 13 Dec 2026.", 992),
 (3954, "basis", "Current resource from the 2 July 2026 release (doc 999): project total 13.36 Mt at 0.86% Sn for 115.3 kt Sn; rows sit on the Queen Hill, Severn and Heemskirk (Montana, St Dizier) occurrences.", 999),
 (3950, "basis", "PEA September 2025: the BASE-CASE NPV is at a 6% discount rate - GBP180M post-tax (US$235M), at US$33,900/t Sn. The 8% figure (GBP140M) is a sensitivity.", 986),
 (3950, "caution", "PEA only, no Ore Reserve. Upper Mine contained metal is stated only as tin-equivalent.", 986),
 (3951, "study_status", "The March 2026 release is an economic SENSITIVITY update of the 2020 scoping study, NOT a study, on a 100% Inferred resource.", 987),
 (3951, "price_case", "Base case NPV8 US$1.54bn is driven mainly by tungsten at US$1,200/mtu WO3 (tin US$38,000/t, copper US$11,000/t, silver US$75/oz).", 987),
 (3279, "study_status", "The latest study is the August 2018 PEA - old; post-tax NPV8 C$5.6M at US$21,038/t Sn.", 988),
 # ---- RARE EARTHS (Monte Alto doc 735 + documents 746-766) ----
 (3635, "basis", "S-K 1300 resource plus a JORC Probable reserve, grades in ppm PREO (payable rare-earth oxide). The occurrence point is a regional approximation.", None),
 (735, "basis", "DFS refresh September 2026, A$, PRE-TAX NPV only. Resource rows are % THM (heavy mineral) per area plus one project-total REE row (% TREO+Y2O3).", None),
 (3636, "price_case", "The headline NPV is the SPOT-price case; a Western-floor price case is in the text.", None),
 (35, "basis", "Niobium-scandium-titanium project with rare earths as by-products (scandium is a co-product). Resource and reserve tonnage is in MILLIONS OF SHORT TONS. The 2026 reserve is Proven 7.57 + Probable 38.36 = 45.9 M short tons - give both classes and the total; the 36.656 Mt S-K 1300 reserve is the OLDER 2022 estimate.", None),
 (3637, "caution", "Lynas agreed to acquire Meteoric's Caldeira in September 2026.", None),
 (3637, "basis", "DFS July 2026, spot-price case; the 151 Mt reserve is from the DFS - the 16 July release (doc 750) is superseded.", None),
 (739, "basis", "Updated DFS July 2026 (Hastings/Wyloo), A$, PRE-TAX NPV only.", None),
 (34, "basis", "Economics are from the May 2026 FID and the 17 June 2026 economics clarification; those documents carry no resource rows.", None),
 (136, "basis", "Astron/Energy Fuels JV, Phase 1 BFS March 2026, A$. Mineral sands: resource and reserve rows are commodity 'Heavy Mineral Sand' in % HM; the product is a rare-earth concentrate.", None),
 (733, "caution", "ASM's Dubbo is now Energy Fuels'; the latest study is a heap-leach SCOPING study (July 2025, A$).", None),
 (3638, "basis", "Agricola PEA March 2025: the NPV is stated only as a 12.5-15% discount range (fs_npv_pretax / fs_npv_posttax).", None),
 (3642, "basis", "Phosphogypsum stacks; reserve 30.2 Mt at 0.435% TREO. PFS December 2026, US$.", None),
 (3641, "study_status", "Resource only (August 2026); NO economic study.", None),
 (3644, "study_status", "NO current economic study (no PEA, PFS or FS). The 29 Feb 2024 S-K 1300 report is resource only: Bull Hill oxide, effective 31 Dec 2023, M+I 6.02 Mt at 4.08% TREO, Inferred 1.90 Mt at 3.61%; no capital costs, no reserve. Say so in any Bear Lodge answer.", 766),
 (3615, "study_status", "Stage 1 FS December 2026 for a 2-year concentrate export: capex, payback and price figures but NO NPV/IRR and no Ore Reserve. The occurrence point is a town centre.", None),
 (3640, "caution", "Stage 1 DFS March 2023 (US$); the occurrence point is a regional approximation.", None),
]

HERE = os.path.dirname(os.path.abspath(__file__))
ENV = {}
for l in open(os.path.join(HERE, "..", ".env"), encoding="utf-8"):
    l = l.strip()
    if l and not l.startswith("#") and "=" in l:
        k, v = l.split("=", 1); ENV.setdefault(k.strip(), v.strip().strip('"').strip("'"))
g = psycopg2.connect(host=ENV["LITHODAT_DB_HOST"], port=ENV["LITHODAT_DB_PORT"], dbname="interzona_cm", user=ENV["LITHODAT_DB_USER"], password=ENV["LITHODAT_DB_PASSWORD"])
c = g.cursor()
if "--undo" in sys.argv:
    c.execute("DELETE FROM core.project_notes WHERE created_by = %s", (TAG,)); g.commit(); print("undone", c.rowcount); sys.exit()
c.execute("SELECT count(*) FROM core.project_notes WHERE created_by = %s", (TAG,)); assert c.fetchone()[0] == 0, "already loaded"
c.execute("SELECT project_id FROM core.projects WHERE project_id = ANY(%s) AND is_active", ([x[0] for x in N],))
ok = {r[0] for r in c.fetchall()}; missing = {x[0] for x in N} - ok; assert not missing, missing
for pid, kind, note, doc in N:
    c.execute("INSERT INTO core.project_notes (project_id, kind, note, source_document_id, created_by) VALUES (%s,%s,%s,%s,%s)", (pid, kind, note, doc, TAG))
g.commit(); print("notes", len(N), "projects", len({x[0] for x in N}))
