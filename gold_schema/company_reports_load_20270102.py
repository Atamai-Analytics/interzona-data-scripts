"""Ten producers' own annual reports (trial of 2 Jan 2027): yearly accounts, mine figures, forecasts, and one own-words library entry per cited report.
Facts: data/company_reports_trial/<Company>.json (checked by company_reports_check_20270102.py). --dry (default) = trial, rolled back; --run = save; --undo = remove."""
import glob, json, os, re, sys
from collections import Counter, defaultdict
from company_reports_check_20270102 import num, DOTS
from load_gbase_grids_20261222 import connect
MODE = sys.argv[1] if len(sys.argv) > 1 else "--dry"; assert MODE in ("--dry", "--run", "--undo")
TAG, VERSION = "claude_company_reports_20270102", "2026-10-08"
HERE = os.path.dirname(os.path.abspath(__file__)); D = "D:/CriticalMineralsDB/Documents/Company_Reports_Trial_20270102/"
CO = dict(Ivanhoe=694, Capstone=778, Boliden=708, NickelInd=707, Harita=711, Northam=730, Tharisa=894, Jupiter=727, Champion=503, AMG=726)
NAME = dict(Ivanhoe="Ivanhoe Mines", Capstone="Capstone Copper", Boliden="Boliden", NickelInd="Nickel Industries", Harita="Harita Nickel", Northam="Northam Platinum", Tharisa="Tharisa", Jupiter="Jupiter Mines", Champion="Champion Iron", AMG="AMG Critical Materials")
FIN = ("operating_metrics", "statement_items", "financial_ratios", "cash_flow", "balance_sheet", "income_statement")
T = {  # file -> title
 "AMG-2025-Annual-Report-1.pdf": "Annual Report 2025",
 "202203086784-1.pdf": "Annual and Sustainability Report 2021", "202303076693-1.pdf": "Annual and Sustainability Report 2022", "202403050637-1.pdf": "Annual and Sustainability Report 2023",
 "202503192744-1.pdf": "Annual and Sustainability Report 2024", "202603040118-1.pdf": "Annual and Sustainability Report 2025",
 "2022-Year-end-Report-to-Shareholders.pdf": "Year-end Report to Shareholders 2022", "2023-Capstone-Copper-Corp.-Year-end-Report-to-Shareholders-1.pdf": "Year-end Report to Shareholders 2023",
 "2023-NI-43-101-Technical-Report-on-the-Cozamin-Mine-Zacatecas-Mexico.pdf": "NI 43-101 Technical Report, Cozamin Mine, Mexico (effective 1 January 2023)",
 "2024-Capstone-Copper-Corp-Year-end-Report-to-Shareholders.pdf": "Year-end Report to Shareholders 2024", "2025-Q4-Report-to-Shareholders.pdf": "Year-end Report to Shareholders 2025", "Annual-Information-Form-2025-Final.pdf": "Annual Information Form 2025",
 "2022-05-26-annual-report-fy2022-sedar.pdf": "Annual Report, year to 31 March 2022", "2023-05-31-annual-report-fy2023-sedar.pdf": "Annual Report, year to 31 March 2023", "2024-05-31-annual-report-fy2024-asx.pdf": "Annual Report, year to 31 March 2024",
 "fy2025-annual-report-asx-20250529.pdf": "Annual Report, year to 31 March 2025", "annual-report-fy2026-asx-2026-05-28.pdf": "Annual Report, year to 31 March 2026",
 "cia-technical-report-ni-43-101-2023-3813138-000000-40-era-0002-r00.pdf": "NI 43-101 Technical Report, Bloom Lake Mine, Quebec (2023)",
 "Annual Report 2022.pdf": "Annual Report 2022", "Harita Nickel Annual Report.pdf": "Annual Report 2023", "Harita Nickel 2024 Annual Report.pdf": "Annual Report 2024", "Laporan Keuangan 31 Desember 2025.pdf": "Consolidated financial statements, 31 December 2025",
 "1025010-Kamoa-Copper-Kamoa-Kakula-MRMR-Update-Technical-Report-31-March-2026_SEDAR-Compressed.pdf": "Technical Report, Kamoa-Kakula resource and reserve update (31 March 2026)",
 "20211231_-_00000_-_ivanhoe_mines_ltd__afs_final.pdf": "Annual financial statements 2021", "31_december_2022_-_ivanhoe_mines_ltd_-_annual_financial.pdf": "Annual financial statements 2022", "20231231-Ivanhoe-Mines-Ltd-AFS_-Final.pdf": "Annual financial statements 2023",
 "20241231-00000-Ivanhoe-Mines-Ltd.-AFS-vF.pdf": "Annual financial statements 2024", "20251231-00000-Ivanhoe-Mines-Ltd.AFS-vF.pdf": "Annual financial statements 2025", "20251231-00000-MDA-vF.pdf": "Management's discussion and analysis 2025",
 "2021_annual_Information_form.pdf": "Annual Information Form 2021", "2022_annual_Information_form.pdf": "Annual Information Form 2022", "IVN_AIF_31-Dec-2023_v9a-CLEAN_formatted_Final_FILED.pdf": "Annual Information Form 2023",
 "IVN_AIF_31-Dec-2024-vF.pdf": "Annual Information Form 2024", "20260331-IVN_AIF_31-Dec-2025-ABF2.pdf": "Annual Information Form 2025",
 "2388056.pdf": "Annual Report, year to 28 February 2022", "20230531 Jupiter Mines Annual Report 2023 (Final).pdf": "Annual Report, year to 28 February 2023", "20240930-Jupiter-Mines-2024-Annual-Report_WEB.pdf": "Annual Report, year to 30 June 2024",
 "20250926-Jupiter-Mines-2025-Annual-Report.pdf": "Annual Report, year to 30 June 2025", "20260930-Jupiter-Mines-Annual-Report-2026-Final.pdf": "Annual Report, year to 30 June 2026",
 "16-04-2021-2020-Annual-Report.pdf": "Annual Report 2020 (as Nickel Mines Limited)", "2025-Annual-Report.pdf": "Annual Report 2025",
 "1462-annual-integrated-report-2022.pdf": "Annual integrated report, year to 30 June 2022", "1463-annual-financial-statements-2022.pdf": "Annual financial statements, 30 June 2022", "1523-annual-financial-statements-2023.pdf": "Annual financial statements, 30 June 2023",
 "northam_1552.pdf": "Annual financial statements, 30 June 2024", "northam_1555.pdf": "Annual integrated report, year to 30 June 2024", "northam_1609.pdf": "Annual financial statements, 30 June 2025", "northam_1625.pdf": "Annual financial statements, 30 June 2026",
 "northam_1629.pdf": "Annual integrated report, year to 30 June 2026", "northam_1634.pdf": "Mineral Resources and Mineral Reserves statement, 30 June 2026",
 "annual-report-2022.pdf": "Integrated annual report, year to 30 September 2022", "tharisa-ir-2023.pdf": "Integrated annual report, year to 30 September 2023", "tharisa-ir-2024-web.pdf": "Integrated annual report, year to 30 September 2024",
 "tharisa-iar-2025.pdf": "Integrated annual report, year to 30 September 2025", "tharisa-iar-2026.pdf": "Integrated annual report, year to 30 September 2026", "tharisa-mineral-resource-and-mineral-reserve-statement-2026.pdf": "Mineral resource and reserve statement 2026"}
SKIP = ("Jupiter", "2023-06-30")  # a four-month period: must not stand beside full years
METRIC = dict(production="production", sales_volume="sales_volume", average_realised_price="average_realised_price", ore_milled="ore_processed", head_grade="head_grade", recovery="recovery_rate", unit_cost_c1="unit_cost_cash", unit_cost_aisc="unit_cost_total", unit_cost_total="unit_cost_total")
UNIT = {"t": "tonnes", "million t": "Mt", "million tonnes": "Mt", "thousand oz": "koz", "t payable": "tonnes payable", "US$/lb C1": "US$/lb", "US$/lb payable copper": "US$/lb", "US cents/lb": "US cents/lb"}
DDL = """CREATE TABLE IF NOT EXISTS financials.operating_guidance (
 operating_guidance_id bigserial PRIMARY KEY, company_id integer NOT NULL REFERENCES core.companies(company_id), period_end_date date NOT NULL, asset_name varchar(200), commodity varchar(100),
 measure varchar(40) NOT NULL CHECK (measure IN ('production','sales_volume','unit_cost_cash')), value_low numeric NOT NULL, value_high numeric NOT NULL, unit varchar(40) NOT NULL, basis text,
 latest_in_reports_held boolean NOT NULL DEFAULT true, source_document_id bigint REFERENCES docs.documents(document_id), page_number integer, created_by varchar(100), created_date timestamptz NOT NULL DEFAULT now(), is_active boolean NOT NULL DEFAULT true,
 CHECK (value_low <= value_high))"""
def unit(u, b):
    m = re.fullmatch(r"(.+?) \((mill|report does not say if contained metal)\)", u)
    if m: u, b = m[1], b + "; " + ("sulphide mill only" if m[2] == "mill" else m[2])
    u = UNIT.get(u, u); u = re.sub(r"^USD/", "US$/", u); u = re.sub(r"^CAD/", "C$/", u); return re.sub(r"^t (?=Ni|Co)", "tonnes ", u), b
g, c = connect()
def undo():
    n = {}
    c.execute("SELECT to_regclass('financials.operating_guidance')")
    for t in ((("operating_guidance",) if c.fetchone()[0] else ()) + FIN): c.execute(f"DELETE FROM financials.{t} WHERE created_by=%s", (TAG,)); n[t] = c.rowcount
    c.execute("DELETE FROM docs.document_chunks WHERE document_id IN (SELECT document_id FROM docs.documents WHERE created_by=%s)", (TAG,)); n["chunks"] = c.rowcount
    c.execute("DELETE FROM docs.documents WHERE created_by=%s", (TAG,)); n["documents"] = c.rowcount; return n
if MODE == "--undo": print(undo()); g.commit(); sys.exit()
BUF = []
def flush():
    for n in range(0, len(BUF), 200): c.execute(b";".join(BUF[n:n + 200]))
    BUF.clear()
def ins(t, **k):   # rows are sent in batches, one trip to the database per 200
    k["created_by"] = TAG; BUF.append(c.mogrify(f"INSERT INTO {t} ({','.join(k)}) VALUES ({','.join(['%s'] * len(k))})", [json.dumps(x, ensure_ascii=False) if isinstance(x, dict) else x for x in k.values()]))
log = json.load(open(D + "downloads.json", encoding="utf8")); URL = {os.path.basename(p[1].replace("\\", "/")): (p[0], p[1]) for v in log.values() for p in v if isinstance(p, list) and len(p) > 1}
J = {k: json.load(open(f"{HERE}/data/company_reports_trial/{k}.json", encoding="utf8")) for k in CO}
for k, i in CO.items():
    for t in FIN: c.execute(f"SELECT count(*) FROM financials.{t} WHERE company_id=%s", (i,)); assert c.fetchone()[0] == 0, (k, t)
def val(k, s, name):
    x = s["items"].get(name)
    if not x: return None
    v = num(x["printed"], k in DOTS); u = str(x.get("unit", ""))
    if name.startswith("eps"): return round(v / 100, 6) if "cents" in u else v
    return round(v * (x["scale"] if "scale" in x else 1_000_000 if "million" in u.lower() else s["scale"]), 2)
def big(v, cur): a = abs(v); return ("-" if v < 0 else "") + cur + " " + (f"{a/1e12:,.2f} trillion" if a >= 1e12 else f"{a/1e6:,.1f} million")
# 1. one library entry per cited report, in our own words
entries = []
for k in CO:
    used = {x["file"] for p in ("statements", "metrics", "notes") for x in J[k][p] if not (p != "notes" and (k, x["period_end"]) == SKIP)}
    for f in sorted(used, key=lambda f: list(T).index(f)):
        bits = []
        for s in sorted(J[k]["statements"], key=lambda s: s["period_end"]):
            if s["file"] != f or (k, s["period_end"]) == SKIP: continue
            v = lambda n: val(k, s, n); own = v("net_income_to_owners"); own = v("net_income") if own is None else own
            a = [(l, x) for l, x in (("revenue", v("revenue")), ("net income to owners", own), ("operating cash flow", v("operating_cash_flow")), ("total assets", v("total_assets")), ("total equity", v("total_equity")), ("total debt", v("total_debt"))) if x is not None]
            bits.append(f"Year to {s['period_end']}: " + ", ".join(f"{l} {big(x, s['currency'])}" for l, x in a) + ".")
        as_ = sorted({m["asset"] for m in J[k]["metrics"] if m["file"] == f and (k, m["period_end"]) != SKIP})
        if as_: bits.append("Mine and plant figures held from this report: " + ", ".join(as_) + ".")
        bits += [f"{n['topic'].capitalize()}: {n['text']} " + (f"Main source page {n['page']}." if "page " in n["text"] else f"(page {n['page']})") for n in J[k]["notes"] if n["file"] == f]
        title = f"{NAME[k]} - {T[f]} - Interzona summary (own words)"; tech = bool(re.search("Technical Report|eserve statement|Reserves statement", T[f]))
        entries.append((k, f, title, tech, f"[{title[:90]}] Interzona summary (own words): " + " ".join(bits)))
vec = [None] * len(entries)
if MODE == "--run":
    import requests
    key = None
    for f in (os.path.join(HERE, "..", ".env"), r"C:\Users\dean\critical-minerals-ai\.env.local"):
        for l in open(f, encoding="utf-8"):
            if l.startswith("VOYAGE_API_KEY="): key = key or l.split("=", 1)[1].strip().strip("\"'")
    r = requests.post("https://api.voyageai.com/v1/embeddings", headers={"Authorization": f"Bearer {key}"}, json={"input": [e[4] for e in entries], "model": "voyage-3-large", "input_type": "document"}, timeout=120); r.raise_for_status()
    vec = ["[" + ",".join(f"{x:.6f}" for x in e["embedding"]) + "]" for e in r.json()["data"]]
DOC = {}
for (k, f, title, tech, text), v in zip(entries, vec):
    u, path = URL[f]; dom = "TECHNICAL_REPORT" if tech else "ANNUAL_REPORT"; pages = open(f"{D}{k}/{os.path.splitext(f)[0]}.txt", encoding="utf8").read().count("\f")
    c.execute("INSERT INTO docs.documents (title,domain,document_type,company_id,source_url,file_path,page_count,language,is_active,created_by) VALUES (%s,%s,%s,%s,%s,%s,%s,'en',true,%s) RETURNING document_id", (title, dom, "Technical report (summary)" if tech else "Annual report (summary)", CO[k], u, path, pages, TAG)); DOC[k, f] = c.fetchone()[0]
    c.execute("INSERT INTO docs.document_chunks (document_id,domain,chunk_index,content,token_count,embedding,embedding_model,embedding_version,section_type,company_id) VALUES (%s,%s,0,%s,%s,%s::vector,'voyage-3-large',%s,'BODY',%s)", (DOC[k, f], dom, text, len(text.split()), v, VERSION, CO[k]))
# 2. accounts
c.execute(DDL); c.execute("GRANT SELECT ON financials.operating_guidance TO cm_app_readonly"); look = []
for k, i in CO.items():
    for s in J[k]["statements"]:
        pe = s["period_end"]
        if (k, pe) == SKIP: continue
        v = lambda n: val(k, s, n); pg = lambda n: s["items"][n]["page"]; d = DOC[k, s["file"]]; base = dict(company_id=i, period_end_date=pe, period_type="FY"); cur = s["currency"]
        own = v("net_income_to_owners"); tot = v("net_income"); ni = tot if own is None else own; cost = None if v("cost_of_revenue") is None else abs(v("cost_of_revenue")); rev, gp = v("revenue"), v("gross_profit"); gap = False
        if None not in (rev, cost, gp) and abs(rev - cost - gp) > max(2 * s["scale"], .002 * rev): gap = True; look.append(f"{k} {pe}: revenue {rev:,.0f} - cost {cost:,.0f} is not gross profit {gp:,.0f} (as printed)")
        src = f"{NAME[k]}, {T[s['file']]} (document {d}), PDF page "
        li = {"note": f"{s.get('basis', 'as first published')}. {J[k]['currency_note']} net_income here is the owners' share." + (" Gross profit is as printed; it is not simply revenue less cost_of_revenue, because the report shows depreciation or one-off items on separate lines." if gap else ""), "source": src + str(pg("net_income")), "profit_total": tot, "profit_before_tax": v("profit_before_tax")}
        if k == "Jupiter":
            li["tshipi_mine_100pct"] = {f"{m['metric']} ({m['unit']})": num(m["printed"]) for m in J[k]["metrics"] if m["period_end"] == pe and m["metric"] in ("ebitda",) or m["period_end"] == pe and m["metric"] in ("revenue", "net_income") and "ZAR" in m["unit"]}
            sp = [num(m["printed"]) for m in J[k]["metrics"] if m["period_end"] == pe and m["metric"] == "share_of_profit"]; li["share_of_tshipi_profit_aud"] = sp[0] if sp else None
        ins("financials.income_statement", **base, currency=cur, revenue=rev, cost_of_revenue=cost, gross_profit=gp, operating_income=v("operating_income"), net_income=ni, eps_basic=v("eps_basic"), eps_diluted=v("eps_diluted"), line_items=li, source_document_id=d)
        nd = v("net_debt_reported")
        if s["items"].get("net_debt_reported", {}).get("note", "").startswith("brackets here mean debt"): nd = abs(nd)
        ins("financials.balance_sheet", **base, currency=cur, total_assets=v("total_assets"), total_current_assets=v("total_current_assets"), cash_and_equivalents=v("cash_and_equivalents"), total_liabilities=v("total_liabilities"), total_current_liabilities=v("total_current_liabilities"),
            total_debt=v("total_debt"), total_equity=v("total_equity"), source_document_id=d, line_items={"source": src + str(pg("total_assets")), "net_debt_reported": nd, "note": "net_debt_reported is the company's own figure; negative = net cash." + ("" if v("total_debt") is not None else " The report prints no single total for debt, so total_debt is empty.")})
        ocf = v("operating_cash_flow"); cap = None if v("capital_expenditures") is None else abs(v("capital_expenditures"))
        ins("financials.cash_flow", **base, currency=cur, operating_cash_flow=ocf, investing_cash_flow=v("investing_cash_flow"), financing_cash_flow=v("financing_cash_flow"), capital_expenditures=cap, free_cash_flow=None if None in (ocf, cap) else round(ocf - cap, 2), source_document_id=d,
            line_items={"source": src + str(pg("operating_cash_flow")), "note": "free_cash_flow is calculated here: operating cash flow less capital_expenditures."})
        for it, n, b in (("profit_before_tax", "profit_before_tax", "as printed"), ("ebitda_reported", "ebitda_reported", s["items"].get("ebitda_reported", {}).get("label", "EBITDA as the company reports it") + ", the company's own measure")):
            if v(n) is not None: ins("financials.statement_items", **base, item=it, value=v(n), currency=cur, source_document_id=d, page_number=pg(n), basis=b, extraction_confidence="high", check_note="figure found on the cited page; accounts checked by arithmetic")
        q = lambda a, b: None if a is None or not b else round(a / b, 4)
        small = bool(rev) and abs(ni) > rev
        ins("financials.financial_ratios", **base, current_ratio=q(v("total_current_assets"), v("total_current_liabilities")), debt_to_equity=q(v("total_debt"), v("total_equity")), gross_margin=q(gp, rev), operating_margin=q(v("operating_income"), rev), net_margin=q(ni, rev),
            return_on_equity=q(ni, v("total_equity")), return_on_assets=q(ni, v("total_assets")), source_document_id=d, ratio_data={"note": "Calculated from the stored statements; returns use year-end balances." + (" Margins pass 100% because most profit comes from a joint venture that is not in revenue." if small else "")})
# 3. mine figures and forecasts
    gd = defaultdict(dict)
    for m in J[k]["metrics"]:
        pe, b = m["period_end"], m.get("basis") or ""
        if (k, pe) == SKIP or (k == "Jupiter" and m["metric"] in ("revenue", "net_income", "ebitda", "share_of_profit")): continue
        com = m["commodity"][:1].upper() + m["commodity"][1:]; x = num(m["printed"], k in DOTS); mt = m["metric"]
        if mt.startswith("guidance"): gd[(m["asset"], com, m["unit"], b, pe)][mt[9:]] = (x, DOC[k, m["file"]], m["page"]); continue
        u, b = unit(m["unit"], b); met = METRIC[mt]
        if mt == "unit_cost_aisc" and not re.search("sustaining|AISC", b, re.I): b = "all-in sustaining cost; " + b
        if met == "unit_cost_total" and re.search("unit cash cost", b): met = "unit_cost_cash"
        if k == "Champion" and u.startswith("US$"): b += "; converted to US$ by the company"
        if "payable copper" in m["unit"]: b += "; per lb of payable copper"
        ins("financials.operating_metrics", company_id=i, period_end_date=pe, period_type="FY", asset_name=m["asset"], commodity=com, metric=met, value=x, unit=u, basis=b, source_document_id=DOC[k, m["file"]], page_number=m["page"], source_note="Company's own report", extraction_confidence="high")
    rows = []
    for (a, com, u0, b, pe), v in gd.items():
        assert set(v) == {"low", "high"}, (k, a, com, pe, v); u, b2 = unit(u0, b)
        me = "unit_cost_cash" if re.search(r"\$/|^R/|USD/", u0) else "sales_volume" if re.search("sales", b, re.I) else "production"; rows.append([a, com, me, u, b2 + ("; C1 cash cost" if "C1" in u0 and "C1" not in b2 else ""), pe, v])
    for r in rows:
        late = not any(o is not r and o[:4] == r[:4] and o[5] == r[5] and "revised" in o[4] for o in rows if "revised" not in r[4])
        v = r[6]; ins("financials.operating_guidance", company_id=i, period_end_date=r[5], asset_name=r[0], commodity=r[1], measure=r[2], value_low=v["low"][0], value_high=v["high"][0], unit=r[3], basis=r[4], latest_in_reports_held=late, source_document_id=v["low"][1], page_number=v["low"][2])
# 4. checks
flush()
def one(q): c.execute(q, (TAG,)); return c.fetchall()
print("documents", len(DOC), "|", {t: one(f"SELECT count(*) FROM financials.{t} WHERE created_by=%s")[0][0] for t in FIN + ("operating_guidance",)}); print("\n".join(look))
assert not one("SELECT 1 FROM financials.operating_metrics WHERE created_by=%s GROUP BY company_id,period_end_date,asset_name,commodity,metric,unit,basis HAVING count(*)>1")
print("accounts that do not balance:", one("SELECT company_id,period_end_date::text FROM financials.balance_sheet WHERE created_by=%s AND abs(total_assets-total_liabilities-total_equity)>0.002*total_assets"))
print("units:", [r for r in one("SELECT metric,unit,count(*) FROM financials.operating_metrics WHERE created_by=%s GROUP BY 1,2 ORDER BY 1,2")])
for r in one("SELECT i.company_id,i.period_end_date::text,i.currency,round(i.revenue/1e6,1),round(i.net_income/1e6,1),i.eps_basic,round(f.capital_expenditures/1e6,1),round(f.free_cash_flow/1e6,1),round(b.total_debt/1e6,1),(SELECT round(value/1e6,1) FROM financials.statement_items s WHERE s.company_id=i.company_id AND s.period_end_date=i.period_end_date AND item='ebitda_reported'),b.line_items->>'net_debt_reported' FROM financials.income_statement i JOIN financials.balance_sheet b USING(company_id,period_end_date) JOIN financials.cash_flow f USING(company_id,period_end_date) WHERE i.created_by=%s ORDER BY 1,2"): print(*r, sep=" | ")
for r in one("SELECT company_id,asset_name,commodity,measure,period_end_date::text,value_low::float,value_high::float,unit,latest_in_reports_held,left(basis,70) FROM financials.operating_guidance WHERE created_by=%s ORDER BY 1,2,3,4,5"): print(*r, sep=" | ")
print(entries[0][4][:700]); print(max(len(e[4]) for e in entries))
if MODE == "--dry": print("undo test", undo()); g.rollback(); print("TRIAL ONLY, nothing saved")
else: g.commit(); print("SAVED")
