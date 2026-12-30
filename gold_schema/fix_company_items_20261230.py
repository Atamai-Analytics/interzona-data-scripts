"""The 24 'other things noticed' in company_details_review_20261229.xlsx, rechecked 30 Dec 2026: new names, insolvencies, one sale, one duplicate, a wrong exchange and a wrong website.
Old names stay in brackets so a search for them still works. Published owner names, shares and years are not changed.
  python -X utf8 fix_company_items_20261230.py --dry | --apply | --undo      (then build_knowledge_graph.py)"""
import json, os, sys
from load_gbase_grids_20261222 import connect
MODE = [a for a in sys.argv[1:] if a in ("--dry", "--apply", "--undo")]; assert len(MODE) == 1, __doc__
MODE = MODE[0]; TAG = "company_items_20261230"; BAK = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data", "company_items_before_20261230.json")
KPMG = "https://assets.kpmg.com/content/dam/kpmg/au/pdf/creditors/jervois-group/jervois-companies-letter-to-creditors-suppliers-doca-execution-12-may-2025.pdf"
LITH = "https://kpmg.com/ca/en/services/advisory/deal-advisory/creditorlinks/lithion-technologies-inc-et-al.html"; KARI = "https://www.namibian.com.na/karibib-lithium-project-sale-gets-greenlight/"
HB = "https://honeybadgersilver.com/honey-badger-silver-closes-transformative-acquisition-of-the-important-pc-silver-project-in-the-northwest-territories/"
# company_id: (name now, {column: new value})
COMP = {584: ("Fertoz Limited", dict(name="Canadian Phosphate Limited (formerly Fertoz Limited)", ticker="CP8", exchange="ASX")),
 850: ("Magnis Energy Technologies (delisted Jan 2026)", dict(name="Ryzon Materials Limited (formerly Magnis Energy Technologies, delisted Jan 2026)", ticker="RYZ")),
 530: ("International Lithium Corporation", dict(name="ILC Critical Minerals Ltd. (formerly International Lithium Corporation)", ticker="ILC", exchange="TSXV")),
 577: ("CVW CleanTech Inc.", dict(name="CVW Sustainable Royalties Inc. (formerly CVW CleanTech Inc.)", ticker="CVW", exchange="TSXV")),
 942: ("Cornish Metals Inc.", dict(name="Cornish Metals plc", ticker="TIN", exchange="AIM")), 752: ("Meteoric Resources NL", dict(name="Meteoric Resources Limited")),
 513: ("Exterra Solutions Carbone Inc.", dict(short_name="Exterra Technologies")), 803: ("Lion Copper and Gold Corp.", dict(name="Lion Copper Corp. (formerly Lion Copper and Gold Corp.)", ticker="LCU", exchange="NASDAQ/CSE")),
 822: ("Jervois Global Ltd", dict(name="Jervois Global Ltd (in liquidation)")), 515: ("Lithion Technologies", dict(name="Lithion Technologies (bankrupt Sep 2026)")),
 626: ("Baffinland Iron Mines Corporation", dict(name="Baffinland Iron Mines Corporation (in creditor protection)")), 873: ("Lepidico Ltd (in administration)", dict(name="Lepidico Ltd (in liquidation)")),
 414: ("Northvolt Revolt AB", dict(name="Northvolt Revolt AB (bankrupt)")), 579: ("MGX Minerals Inc.", dict(name="MGX Minerals Inc. (delisted Jul 2023)")),
 554: ("Orano Canada Inc.", dict(website="https://orano.group/canada/en")), 345: ("Renewable Metals Pty Ltd", dict(short_name="Renewable Metals", company_type="Technology start-up")), 651: ("Renewable Metals", dict(is_active=False))}
# project_id: (company now, {column: new value}, dated note added to the description)
PROJ = {3804: (850, dict(name="Nachu Graphite Project (Ryzon Materials, formerly Magnis Energy)"), "Ryzon agreed in April 2026 to sell the project's Tanzanian companies to Sow Good (Nasdaq: SOWG); on 2 December 2026 one Tanzanian consent was still missing and no closing has been found. Source: https://www.globenewswire.com/news-release/2026/12/02/3413824/0/en/sow-good-provides-update-on-nachu-graphite-acquisition.html"),
 3637: (752, {}, "Lynas Rare Earths has agreed to buy Meteoric; shareholders vote on 1 February 2027. Source: https://announcements.asx.com.au/asxpdf/20261001/pdf/074stfmyyvwykm.pdf"),
 3755: (822, {}, f"Jervois Global has been in liquidation since 9 May 2025, when its interests in this mine, the São Miguel Paulista refinery and Jervois Finland passed to New JRV Topco Holdings LLC. Source: {KPMG}"),
 3363: (515, {}, f"Lithion Technologies and Lithion Saint-Bruno filed for bankruptcy on 3 September 2026, after court-approved asset sales in March and April 2026. Source: {LITH}"),
 3549: (626, {}, "Baffinland has been in creditor protection since 15 May 2026; in October 2026 the mine was still running while a sale was being prepared. Source: https://www.cbc.ca/news/canada/north/judge-orders-court-appointed-officers-to-lead-sale-of-baffinland-s-assets-9.7384037"),
 3848: (873, dict(name="Karibib Lithium Project + Abu Dhabi chemical plant (Lepidico, in liquidation)"), f"Lepidico has been in liquidation since May 2025. Namibia's competition authority approved the sale of Karibib to African Critical Elements in October 2026; no closing has been found. Source: {KARI}"),
 3440: (555, {}, "The project company, Western Potash, has been in creditor protection since 21 August 2026 with a court-approved sale process; the parent, Western Resources, is not. No outcome has been found. Source: https://cfcanada.fticonsulting.com/WesternPotashCorporation/"),
 292: (414, {}, "Northvolt Revolt is part of the Northvolt bankruptcy. Lyten agreed on 13 March 2026 to buy the recycling plant; no closing has been found. Source: https://lyten.com/2026/03/13/lyten-to-acquire-northvolt-revolt-battery-recycling-plant/"),
 3310: (493, {}, "Trading in Canada Carbon has been stopped by an Ontario order since May 2026 for late accounts; no lifting has been found. Source: https://www.globenewswire.com/news-release/2026/05/11/3292412/0/en/Canada-Carbon-Inc-Announces-Cease-Trade-Order-Financial-Review-and-CRA-Audit.html"),
 3482: (579, {}, "MGX Minerals was removed from its exchange in July 2023 and no later activity has been found. Source: https://www.newsfilecorp.com/release/175460/CSE-Bulletin-Delist-MGX-Minerals-Inc.-XMG"),
 3543: (622, {}, f"Honey Badger Silver bought Canadian Zinc Corporation, the project's owner, from Resource Capital Fund VI in April 2026. NorZinc is the former owner. Source: {HB}")}
JN = f"Jervois Global has been in liquidation since 9 May 2025, when its Idaho, São Miguel Paulista and Finnish businesses passed to New JRV Topco Holdings LLC. Source: {KPMG}"
JB = f"Jervois Global has been in liquidation since 9 May 2025. Its main businesses passed to New JRV Topco Holdings LLC; the liquidators' letter does not name Niquelandia separately. Source: {KPMG}"
LN = f"Lepidico has been in liquidation since May 2025. The sale of its Karibib project to African Critical Elements was approved by Namibia's competition authority in October 2026; no closing has been found. Source: {KARI}"
NOTE = {1671: (822, JN), 56072: (822, JN), 58894: (822, JN), 56071: (822, JB), 62214: (873, LN), 62217: (873, LN)}
HBS = ("Honey Badger Silver Inc.", "TUF", "TSXV", "https://honeybadgersilver.com"); PRAIRIE, NORZINC_ROW = 3543, 3657
COLS = {"companies": ("company_id", ["name", "short_name", "ticker", "exchange", "website", "company_type", "is_active", "modified_by", "modified_date"], list(COMP)),
 "projects": ("project_id", ["name", "company_id", "description", "modified_by", "modified_date"], list(PROJ)), "occurrence_ownership": ("ownership_id", ["link_note"], list(NOTE)), "project_ownership": ("project_ownership_id", ["is_active"], [NORZINC_ROW]),
 "company_commodities": ("company_commodity_id", ["company_id"], [114, 115, 116, 117, 118]), "company_funding_rounds": ("funding_round_id", ["company_id"], [26])}
g, c = connect(); c.execute("SET lock_timeout = '10s'"); c.execute("SET statement_timeout = '60s'")
def one(q, a=()): c.execute(q, a); return c.fetchone()
def snap():
    out = {}
    for t, (k, cols, ids) in COLS.items():
        c.execute(f"SELECT {k}, " + ", ".join(x + ("::text" if x == "modified_date" else "") for x in cols) + f" FROM core.{t} WHERE {k} = ANY(%s) ORDER BY 1", (ids,)); out[t] = [list(r) for r in c.fetchall()]; assert len(out[t]) == len(ids), t
    return out
def put(t, i, d, stamp=False):
    q = ", ".join(f"{x} = %s" for x in d) + (", modified_by = %s, modified_date = now()" if stamp else ""); c.execute(f"UPDATE core.{t} SET {q} WHERE {COLS[t][0]} = %s", (*d.values(), *([TAG] if stamp else []), i)); assert c.rowcount == 1, (t, i)
def undo(b):
    for t, (k, cols, ids) in COLS.items():
        for r in b[t]: put(t, r[0], dict(zip(cols, r[1:])))
    c.execute("DELETE FROM core.project_ownership WHERE created_by = %s", (TAG,)); c.execute("DELETE FROM core.companies WHERE created_by = %s", (TAG,)); assert c.rowcount == 1
COUNT = "SELECT (SELECT count(*) FROM core.companies WHERE is_active), (SELECT count(*) FROM core.projects WHERE is_active), (SELECT count(*) FROM core.project_ownership WHERE is_active), (SELECT count(link_note) FROM core.occurrence_ownership WHERE is_active), (SELECT count(*) FROM core.company_funding_rounds)"
if MODE == "--undo": undo(json.load(open(BAK, encoding="utf-8"))); g.commit(); sys.exit("restored")
start, before = one(COUNT), snap()
for r in before["companies"]: assert r[1] == COMP[r[0]][0], r
for r in before["projects"]: assert r[2] == PROJ[r[0]][0], r
c.execute("SELECT ownership_id, company_id, link_note FROM core.occurrence_ownership WHERE ownership_id = ANY(%s)", (list(NOTE),))
for i, k, n in c.fetchall(): assert k == NOTE[i][0] and n is None, i
assert all(r[1] == 651 for t in ("company_commodities", "company_funding_rounds") for r in before[t]) and not one("SELECT 1 FROM core.company_commodities WHERE company_id = 345") and not one("SELECT 1 FROM core.companies WHERE name ILIKE 'honey badger%%'", ())
assert one("SELECT owner_name FROM core.project_ownership WHERE project_ownership_id = %s AND project_id = %s", (NORZINC_ROW, PRAIRIE))[0] == "NorZinc Ltd."
if MODE == "--apply": json.dump(before, open(BAK, "x", encoding="utf-8"), ensure_ascii=False)
for i, (_, d) in COMP.items(): put("companies", i, d, True)
hb = one("INSERT INTO core.companies (name, ticker, exchange, website, hq_jurisdiction_id, company_type, is_active, created_by) VALUES (%s,%s,%s,%s,(SELECT hq_jurisdiction_id FROM core.companies WHERE company_id = 622),'Explorer/Developer',true,%s) RETURNING company_id", (*HBS, TAG))[0]
desc = {r[0]: r[3] for r in before["projects"]}
for i, (_, d, n) in PROJ.items(): put("projects", i, {**d, "description": ((desc[i] or "").rstrip() + " Update 30 Dec 2026: " + n).strip(), **({"company_id": hb} if i == PRAIRIE else {})}, True)
put("project_ownership", NORZINC_ROW, {"is_active": False}); c.execute("INSERT INTO core.project_ownership (project_id, company_id, owner_name, share_pct, as_of_year, is_active, created_by) VALUES (%s,%s,%s,100,2026,true,%s)", (PRAIRIE, hb, HBS[0], TAG))
for i, (_, n) in NOTE.items(): put("occurrence_ownership", i, {"link_note": n})
for i in COLS["company_commodities"][2]: put("company_commodities", i, {"company_id": 345})
put("company_funding_rounds", 26, {"company_id": 345})
end = one(COUNT); print("active companies, projects, project owners, site notes, funding rounds:", start, "->", end); assert end == (start[0], start[1], start[2], start[3] + 6, start[4])
c.execute("SELECT k.company_id, k.name, k.short_name, k.ticker, k.exchange, k.website FROM core.companies k WHERE (k.modified_by = %s OR k.created_by = %s) AND k.is_active ORDER BY 1", (TAG, TAG)); print(*c.fetchall(), sep="\n")
for n in ("Fertoz", "Fertoz Limited", "Canadian Phosphate", "Magnis", "Ryzon", "International Lithium", "ILC Critical Minerals", "CVW CleanTech", "Cornish Metals", "Meteoric", "Exterra Technologies", "Lion Copper", "Lion Copper and Gold", "Jervois Global", "Jervois", "Lithion", "Baffinland", "Lepidico", "Northvolt", "Honey Badger", "Renewable Metals", "Orano Canada"):
    r = one("""SELECT c.name FROM core.companies c WHERE EXISTS (SELECT 1 FROM core.companies k WHERE (k.company_id = c.company_id OR (k.parent_company_id = c.company_id AND k.is_active)) AND (EXISTS (SELECT 1 FROM core.projects p WHERE p.company_id = k.company_id AND p.is_active) OR EXISTS (SELECT 1 FROM core.occurrence_ownership w WHERE w.company_id = k.company_id AND w.is_active)))
      AND (upper(c.ticker) = upper(%s) OR c.short_name ILIKE %s OR c.name ILIKE %s) ORDER BY coalesce(upper(c.ticker) = upper(%s), false) DESC, coalesce(lower(c.short_name) = lower(%s), false) DESC, (lower(c.name) = lower(%s)) DESC, (c.name ILIKE %s) DESC, c.company_id LIMIT 1""", (n, f"%{n}%", f"%{n}%", n, n, n, f"{n}%")); print("   lookup:", n, "->", r and r[0])
if MODE == "--apply": g.commit(); print("SAVED")
else: undo(before); print("undo tested:", one(COUNT) == start and snap() == before); g.rollback(); print("practice run, nothing saved")
