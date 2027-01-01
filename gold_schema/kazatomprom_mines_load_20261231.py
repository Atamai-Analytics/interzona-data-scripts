"""Kazatomprom production and reserves by mine, from the company's own annual reports (docs 195 = FY2025, 196 = FY2023).
SRK's report and letter are NOT used (their terms bar reuse). --dry = trial run, --run = save, --undo = remove.
Units: tonnes of uranium (tU), 100% basis."""
import re, sys, pymupdf
from load_gbase_grids_20261222 import connect
TAG = "kazatomprom_mines_20261231"
MODE = sys.argv[1] if len(sys.argv) > 1 else "--dry"
assert MODE in ("--dry", "--run", "--undo")
D = "D:/CriticalMineralsDB/Documents/RAG/Ingested/"
SRC = {"kap_iar_2025": ("Kazatomprom (2026) Integrated Annual Report 2025", "https://www.kazatomprom.kz/storage/ef/kap_iar_2025_final_eng234.pdf", 195),
       "kap_iar_2023": ("Kazatomprom (2024) Integrated Annual Report 2023", "https://www.kazatomprom.kz/storage/00/kazatomprom_iar_2023_eng.pdf", 196)}
# project, site key, name, pattern in production tables, chart label 2025, chart label 2023, deposits and contract terms (FY2025 report, PDF p209-210), IAEA point (only single-deposit operations with a clear match)
M = [(8, "SAURAN", "Kazatomprom-SaUran", r"SaUran LLP", "Sauran", "SAURAN", "Kanzhugan (contract from 1996, 51 years), Mynkuduk East (1996, 31 years), Moinkum Central (2010, 31 years) and Inkai block 3 (June 2024, 4 years). Uvanas and Moinkum South are being closed", None),
     (9, "RU6", "RU-6", r"RU-6 LLP", "RU-6", "RU-6", "North and South Karamurun (1996, 44 years)", None),
     (10, "APPAK", "APPAK", r"(?i:APPAK) LLP", "APPAK", "APPAK", "Mynkuduk West (2005, 30 years)", 1274205),
     (4, "INKAI", "JV Inkai", r"JV Inkai LLP(?:29|42)?", "Inkai", "INKAI", "Inkai block 1 (2000, 45 years)", None),
     (11, "BAIKEN", "Baiken-U", r"Baiken-U LLP", "Baiken U", "BAIKEN-U", "North Khorasan block 2 (2006, 49 years)", 1274206),
     (12, "ORTALYK", "MC ORTALYK", r"ORTALYK LLP", "ORTALYK", "ORTALYK", "Mynkuduk Central (2005, 28 years) and Zhalpak (2021, 25 years)", None),
     (13, "SEMIZBAY", "Semizbay-U", r"Semizbay-U LLP", "Semizbai-u", "SEMIZBAI-U", "Semizbay (2006, 25 years) and Irkol (2005, 25 years)", None),
     (14, "BUDENOVSKOYE", "JV Budenovskoye", r"JV Budenovskoye LLP", "Budenovskoye 6,7", "BUDENOVSKOYE 6,7", "Budenovskoye blocks 6 and 7 (2020, 25 years)", None),
     (15, "KARATAU", "Karatau", r"Karatau LLP", "Karatau", "KARATAU", "Budenovskoye block 2 (2005, 35 years)", None),
     (16, "AKBASTAU", "JV Akbastau", r"JV Akbastau JSC", "Akbastau", "AKBASTAU", "Budenovskoye block 1 (2007, 30 years) and blocks 3 and 4 (2007, 31 years)", 1274185),
     (17, "TURANIUM", "Turanium", r"(?:Turanium LLP|JV Khorassan-U LLP)", "Khorasan-U", "KHORASAN-U", "North Khorasan block 1 (2005, 53 years). The company was called JV Khorasan-U until it was renamed", 1274196),
     (18, "ZARECHNOYE", "JV Zarechnoye", r"JV (?i:Zarechnoye) JSC", "ZARECHNOYE", "ZARECHNOYE", "Zarechnoye (2002, 26 years)", 1274214),
     (19, "KATCO", "JV KATCO", r"JV (?i:Katco) LLP", "KATCO", "KATCO", "Moinkum South (northern part) and Tortkuduk (2000, 39 years)", None),
     (20, "SMCC", "JV South Mining Chemical Company", r"(?:JV South Mining Chemical Company LLP|JV SMCC LLP)", "SMCC", "SMCC", "Akdala (2001, 25 years) and Inkai block 4 (2005, 24 years)", None)]
CAUTION = {20: "Kazatomprom's 2025 annual report says the Akdala contract was ended by the authorities on 28 January 2026, from its expiry date. The mine area goes into Kazatomprom's trust management until a new contract is arranged, so output from this operation may change.",
           4: "Kazatomprom's share of Inkai output is set by an agreement, not by its 60% stake: it took 1,797 tU of 3,215 tU in 2025 and 1,619 tU of 2,992 tU in 2024. Inkai block 2 (42 thousand tU of resources, exploration) belongs to Kazatomprom directly and is not part of JV Inkai.",
           8: "Stated resources rose from 22.6 to 102 thousand tU between end-2023 and end-2025. The report does not explain it by mine; the Inkai block 3 contract of June 2024 is the likely reason (Interzona's reading, not a company statement)."}
g, c = connect()
if MODE == "--undo":
    c.execute("UPDATE core.projects SET occurrence_id=NULL, modified_by=%s WHERE modified_by=%s AND project_id BETWEEN 8 AND 20", (TAG + "_undo", TAG)); print("project links removed", c.rowcount)
    for q in ("DELETE FROM core.project_notes WHERE created_by=%s", "DELETE FROM core.mine_production_sites WHERE created_by=%s"): c.execute(q, (TAG,)); print(q[12:45], c.rowcount)
    c.execute("DELETE FROM core.mine_production_sources WHERE source_id = ANY(%s)", (list(SRC),)); g.commit(); print("UNDONE"); sys.exit()
sq = lambda t: re.sub(r"\s+", " ", t)
A, B = pymupdf.open(D + "Kazatomprom_IAR_FY2025.pdf"), pymupdf.open(D + "Kazatomprom_IAR_FY2023.pdf")
num = lambda x: float(x.replace(",", ""))
def production(page, years):
    t = sq(page.get_text()); t = t[t.index("(tU as U3O8)"):]; out = {}
    for m in M:
        r = re.search(m[3] + r" ([\d.]+) ?% ([\d,]+) ([\d,]+)(?= )", t); assert r, m[2]
        out[m[0]] = (float(r[1]), {years[0]: num(r[2]), years[1]: num(r[3])})
    tot = re.search(r"Total(?: tU as U3O8)? ([\d,]+) ([\d,]+)", t)
    return out, dict(zip(years, (num(tot[1]), num(tot[2]))))
p25, t25 = production(A[27], (2025, 2024)); p23, t23 = production(B[32], (2022, 2023))
T = {**t25, **t23}; P = {m[0]: {**p23[m[0]][1], **p25[m[0]][1]} for m in M}
for y in sorted(T): s = sum(P[k][y] for k in P); print("production", y, "sum of mines", s, "company total", T[y], "difference", s - T[y]); assert abs(s - T[y]) <= 5
# 2025 chart: horizontal bars, label at left, two numbers to the right at the label's height (reserves above resources)
W = [w for w in A[32].get_text("words") if 660 < w[0] < 1160 and 110 < w[1] < 475]; N = [w for w in W if re.fullmatch(r"\d+", w[4]) and w[0] > 775]
R25 = {}
for m in M:
    first = m[4].split()[0]; L = [w for w in W if w[4] == first and w[0] < 775]; y = min(L, key=lambda w: w[1]); yc = (y[1] + y[3]) / 2
    two = sorted([w for w in N if abs((w[1] + w[3]) / 2 - yc) < 11], key=lambda w: w[1]); assert len(two) == 2, (m[2], two)
    R25[m[0]] = (int(two[0][4]), int(two[1][4]))
print("reserves 2025 sum", sum(v[0] for v in R25.values()), "company total 531.0; resources", sum(v[1] for v in R25.values()), "+ Inkai block 2 (42) = company total 786.4")
assert abs(sum(v[0] for v in R25.values()) - 531.0) <= 5 and abs(sum(v[1] for v in R25.values()) + 42 - 786.4) <= 5
# 2023: every mine is stated in the text in report order; the chart values (read from the page image) are the second reading
txt = [(num(a), num(b)) for pg in range(18, 26) for a, b in re.findall(r"As of 1 January 2024.{0,140}?was ([\d,]+) tonnes.{0,90}?stood at ([\d,]+) tonnes", sq(B[pg].get_text()))]
CHART23 = {12: (33.5, 33.5), 9: (11.9, 11.9), 8: (20.2, 22.6), 4: (123.9, 144.2), 10: (14.3, 18.5), 11: (14.4, 14.4), 17: (33.1, 44.1), 16: (34.3, 34.3), 15: (33.5, 129.9), 20: (72.7, 74.9), 18: (3.3, 3.9), 13: (8.8, 19.8), 19: (49.0, 53.5), 14: (114.0, 119.9)}
assert sorted(txt) == sorted((round(a * 1000), round(b * 1000)) for a, b in CHART23.values()), txt
print("reserves 2023: text and chart agree for", len(txt), "mines; sum", round(sum(v[0] for v in CHART23.values()), 1), "company total 566.9; resources", round(sum(v[1] for v in CHART23.values()), 1), "+ Inkai 2,3 (125.1) = company total 850.5")
assert abs(sum(v[0] for v in CHART23.values()) - 566.9) < .3 and abs(sum(v[1] for v in CHART23.values()) + 125.1 - 850.5) < .3
c.execute("SELECT project_id, share_pct FROM core.project_ownership WHERE is_active AND company_id=30 AND project_id BETWEEN 4 AND 20"); own = {a: float(b) for a, b in c.fetchall()}
print("ownership differs from our records:", [(m[2], own.get(m[0]), p25[m[0]][0]) for m in M if own.get(m[0]) != p25[m[0]][0]])
c.execute("SELECT count(*) FROM core.mine_production_sites WHERE site_id LIKE 'KAP-%'"); assert c.fetchone()[0] == 0, "already loaded"
for s, (cit, url, doc) in SRC.items(): c.execute("INSERT INTO core.mine_production_sources (source_id, citation, url) VALUES (%s,%s,%s)", (s, cit, url))
n = [0, 0, 0, 0]
for prj, key, name, _, _, _, dep, occ in M:
    sid = f"KAP-{key}"
    c.execute("""INSERT INTO core.mine_production_sites (site_id, name, facility_type, primary_commodity, commodities_products, activity_status, activity_status_year, country_name, gid_0, source_id, comment, occurrence_id, link_method, created_by)
                 VALUES (%s,%s,'Mine','Uranium','Uranium','Operating',2025,'Kazakhstan','KAZ','kap_iar_2025',%s,%s,%s,%s)""",
              (sid, name, f"In-situ recovery uranium operation (project_id {prj}). Deposits: {dep}.", occ, "deposit named in company report" if occ else None, TAG))
    for y in (2022, 2023, 2024, 2025):
        n[0] += 1
        c.execute("""INSERT INTO core.mine_production (site_id, year, record_type, commodity_id, commodity_name, value_tonnes, reporting_period, source_id, comment)
                     VALUES (%s,%s,'commodity','Me.U','Uranium',%s,'January-December',%s,'Tonnes of contained uranium (tU), 100%% basis; multiply by 1.1793 for tonnes of U3O8')""", (sid, y, P[prj][y], "kap_iar_2025" if y > 2023 else "kap_iar_2023"))
    for y, (a, b), s, r in ((2023, CHART23[prj], "kap_iar_2023", "nearest 100 t"), (2025, R25[prj], "kap_iar_2025", "nearest 1,000 t, read from a chart")):
        c.execute("INSERT INTO core.mine_production_reserves (site_id, year, commodity_id, commodity_name, commodity_tonnes, source_id, comment) VALUES (%s,%s,'Me.U','Uranium',%s,%s,%s)",
                  (sid, y, round(a * 1000), s, f"Ore reserves at 31 December {y}, tonnes of uranium, 100% basis, rounded to the {r}. Resources INCLUDING these reserves: {round(b * 1000):,} tU.")); n[1] += 1
    q, a, b = P[prj], CHART23[prj], R25[prj]
    note = (f"Output from Kazatomprom's annual reports, tonnes of uranium, 100% basis: {q[2022]:,.0f} (2022), {q[2023]:,.0f} (2023), {q[2024]:,.0f} (2024), {q[2025]:,.0f} (2025). "
            f"Ore reserves {a[0]:g} thousand tU at end-2023 and about {b[0]} thousand tU at end-2025; resources including reserves {a[1]:g} and about {b[1]} thousand tU (end-2025 figures are rounded to the nearest thousand). "
            f"Deposits and contracts: {dep}. Ore grade, costs and mine life by mine are not stored.")
    c.execute("INSERT INTO core.project_notes (project_id, kind, note, source_document_id, created_by) VALUES (%s,'basis',%s,195,%s)", (prj, note, TAG)); n[2] += 1
    if prj in CAUTION: c.execute("INSERT INTO core.project_notes (project_id, kind, note, source_document_id, created_by) VALUES (%s,'caution',%s,195,%s)", (prj, CAUTION[prj], TAG)); n[2] += 1
    if occ:
        c.execute("UPDATE core.projects SET occurrence_id=%s, modified_by=%s WHERE project_id=%s AND occurrence_id IS NULL", (occ, TAG, prj)); assert c.rowcount == 1; n[3] += 1
    print(f"{name:34s}", *(f"{q[y]:7,.0f}" for y in (2022, 2023, 2024, 2025)), "| reserves", a[0], "->", b[0], "| resources", a[1], "->", b[1], "| site", occ)
c.execute("SELECT project_id, occurrence_id FROM core.projects WHERE is_active AND occurrence_id = ANY(%s)", ([m[7] for m in M if m[7]],)); print("projects on the linked sites:", c.fetchall())
c.execute("SELECT note FROM core.project_notes WHERE created_by=%s AND project_id=19", (TAG,)); print("SAMPLE NOTE:", c.fetchone()[0])
print("production rows", n[0], "| reserve rows", n[1], "| notes", n[2], "| projects linked to a site", n[3])
if MODE == "--run": g.commit(); print("SAVED")
else: g.rollback(); print("TRIAL RUN: nothing saved")
