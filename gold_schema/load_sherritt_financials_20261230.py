"""Sherritt International (company 575): yearly figures 2015-2025 from its own annual reports (documents loaded by load_library_20261230.py).
Statements (C$), statement items, nickel/cobalt operating figures and ratios. Every year is taken from THAT YEAR'S report, as first published; where the next
report restated a figure the note says so (2019 is the big one: Ambatovy moved to discontinued operations). Figures were read by position on the page, checked
by arithmetic and against the prior-year column of the next report (data/sherritt_financials_20261230.json).
Usage: python -X utf8 load_sherritt_financials_20261230.py --dry | --apply | --undo
"""
import json, sys, re, datetime
from load_gbase_grids_20261222 import connect
MODE = [a for a in sys.argv[1:] if a in ("--dry", "--apply", "--undo")]; assert len(MODE) == 1, __doc__
MODE = MODE[0]; TAG = "claude_sherritt_fin_20261230"; CO = 575
J = json.load(open("data/sherritt_financials_20261230.json", encoding="utf-8"))
TABLES = ("operating_metrics", "statement_items", "financial_ratios", "cash_flow", "balance_sheet", "income_statement")
M = lambda v: None if v is None else round(v * 1_000_000)
g, c = connect()
def counts():
    out = {}
    for t in TABLES: c.execute(f"SELECT count(*) FROM financials.{t}"); out[t] = c.fetchone()[0]
    return out
def undo():
    n = {}
    for t in TABLES: c.execute(f"DELETE FROM financials.{t} WHERE created_by=%s AND company_id=%s", (TAG, CO)); n[t] = c.rowcount
    return n
def ins(t, **k):
    k.update(company_id=CO, created_by=TAG); v = [json.dumps(x, ensure_ascii=False) if isinstance(x, dict) else x for x in k.values()]
    c.execute(f"INSERT INTO financials.{t} ({','.join(k)}) VALUES ({','.join(['%s'] * len(k))})", v)

RESTATE = {
 2016: "The 2017 report shows cash of 268.6 for this date because 1.0 of restricted cash was moved to its own line.",
 2019: "RESTATED LATER: Sherritt gave up its Ambatovy interest on 31 August 2020, so the 2020 report moved Ambatovy to discontinued operations and shows 2019 as revenue 136.3, loss from operations 85.9, loss before tax 139.2, loss from continuing operations 142.4 and loss from discontinued operations 225.3. The loss for the year, 367.7, did not change.",
}
SPECIAL = {
 2015: "The 1,876.7 share of loss of the associate is mostly the write-down of the Ambatovy nickel mine in Madagascar.",
 2017: "Profit comes from a one-off 629.0 gain when Sherritt cut its Ambatovy interest from 40% to 12% in December 2017 and 1.4 billion of Ambatovy partner loans left the balance sheet; without it the year was a loss.",
 2020: "Includes a 142.3 gain on the debenture exchange (inside net finance income) and the gain on giving up Ambatovy (inside discontinued operations).",
 2023: "Revenue and cost of sales include cobalt received from the Moa joint venture under the Cobalt Swap with its Cuban partner and resold.",
 2025: "Includes a 32.4 gain on the 2025 debt and equity transactions (inside net finance income).",
}
JV = "Sherritt's half of the Moa nickel-cobalt joint venture (Cuba) is NOT in revenue or cost of sales: it is one line, share of joint venture result, inside operating_income. For the business including that half see combined_revenue_non_gaap."

def load():
    c.execute("SELECT document_id,title FROM docs.documents WHERE company_id=%s AND title LIKE 'Sherritt International Corporation - Annual Report %%'", (CO,))
    doc = {int(re.search(r"Annual Report (\d{4})", t)[1]): i for i, t in c.fetchall()}; assert sorted(doc) == list(range(2015, 2026)), doc
    for ys, r in J["statements"].items():
        y = int(ys); end = datetime.date(y, 12, 31); d = doc[y]; pg = r["pages"]; ebitda, comb, pe = J["ebitda"][ys]; v = lambda k: r[k][0]
        base = dict(period_end_date=end, period_type="FY"); src = f"Sherritt Annual Report {y} (document {d}), PDF page "
        costs = -sum(x[0] for x in r["opex_lines"].values() if x[0] < 0); gains = sum(x[0] for x in r["opex_lines"].values() if x[0] > 0)
        gross = round(v("revenue") + v("cost"), 1); assert abs(gross - costs + gains + v("share") - v("op")) < .11, y
        note = (f"FY{y}, audited, IFRS, C$ millions converted to dollars, as first published in the {y} report. {JV} gross_profit is calculated (revenue less cost of sales; the report prints no subtotal). "
                f"operating_expenses = administrative expenses plus impairments shown on the statement; operating_income = the report's own '(loss) earnings from operations and joint venture'"
                f"{' and associate' if 'associate (Ambatovy)' in r['share_lines'] else ''}, so gross_profit - operating_expenses + gains + share of joint venture/associate = operating_income. "
                f"net_income is for the whole company including discontinued operations. {SPECIAL.get(y, '')} {RESTATE.get(y, '')}").strip()
        li = {"note": re.sub(r"  +", " ", note), "source": src + str(pg["IS"]), "expense_and_gain_lines": {k: M(x[0]) for k, x in r["opex_lines"].items() if x[0]},
              "share_of_results": {k: M(x) for k, x in r["share_lines"].items()}, "net_finance_income_expense": M(v("net_fin")), "profit_before_tax": M(v("pbt")), "income_tax": M(v("tax")),
              "net_income_continuing_operations": M(v("cont")), "net_income_discontinued_operations": M(v("disc")), "eps_continuing_operations": v("eps_cont"),
              "combined_revenue_non_gaap": M(comb), "combined_revenue_note": f"Sherritt's own non-GAAP figure, PDF page {pe}: company revenue plus its share of the joint ventures"}
        ins("income_statement", **base, currency="CAD", revenue=M(v("revenue")), cost_of_revenue=-M(v("cost")), gross_profit=M(gross), operating_expenses=M(costs), operating_income=M(v("op")),
            net_income=M(v("net")), eps_basic=v("eps_basic"), eps_diluted=v("eps_dil"), line_items=li, source_document_id=d)
        bn = (f"31 December {y}, IFRS, C$ millions converted to dollars. total_debt = loans and borrowings, current and non-current (lease and other financial liabilities are outside it)."
              + (f" It includes {v('nonrec'):,} of non-recourse Ambatovy partner loans." if v("nonrec") else "") + (" It includes the Ambatovy partner loans (1,303.2 non-recourse, as split out in the 2016 report)." if y == 2015 else "") + " " + RESTATE.get(2016, "") * (y == 2016)).strip()
        ins("balance_sheet", **base, currency="CAD", total_assets=M(v("ta")), total_current_assets=M(v("tca")), cash_and_equivalents=M(v("cash")), total_liabilities=M(v("tl")), total_current_liabilities=M(v("tcl")),
            total_debt=M(v("debt")), total_equity=M(v("te")), line_items={"note": bn, "source": src + str(pg["BS"]), "short_term_investments": M(v("sti")), "restricted_cash": M(v("rc"))}, source_document_id=d)
        capex = round(-(v("ppe") + v("intang")), 1)
        ins("cash_flow", **base, currency="CAD", operating_cash_flow=M(v("ocf")), investing_cash_flow=M(v("icf")), financing_cash_flow=M(v("fcf")), capital_expenditures=M(capex), free_cash_flow=M(round(v("ocf") - capex, 1)),
            cash_end_of_period=M(v("end")), source_document_id=d, line_items={"note": f"FY{y}, IFRS, C$ millions converted to dollars. capital_expenditures = property, plant and equipment plus intangible assets, Sherritt's own spending only (not the Moa joint venture's); free_cash_flow = operating cash flow less that. Operating cash flow includes discontinued operations and cash distributed by the Moa joint venture.",
            "source": src + str(pg["CF"]), "ppe_expenditures": -M(v("ppe")), "intangible_expenditures": -M(v("intang")), "interest_paid": -M(v("int_paid")), "fx_effect_on_cash": M(v("fx")), "cash_start_of_period": M(v("open")), "operating_cash_flow_continuing": M(v("ocf_cont"))})
        ok = "read from that year's own report; checked by arithmetic and against the prior-year column of the next report"
        later = " (restated in the 2020 report, see income_statement note)" if y == 2019 else ""
        items = [("depreciation_amortisation", M(v("da")), pg["CF"], "depletion, depreciation and amortization, cash flow statement"), ("finance_costs", -M(v("fin_exp")), pg["IS"], "financing expense" + later),
                 ("income_tax_expense", -M(v("tax")), pg["IS"], "continuing operations; negative = tax recovery"), ("profit_before_tax", M(v("pbt")), pg["IS"], "continuing operations, includes share of joint venture results" + later),
                 ("finance_income", M(v("fin_inc")), pg["IS"], ("financing income, all kinds" if y <= 2018 else "interest income on financial assets at amortized cost only (narrower than 2015-2018)") + later),
                 ("weighted_avg_shares_basic", M(J["shares"][ys]), SHARE_PAGE[y], "weighted-average number of common shares, basic"), ("ebitda_reported", M(ebitda), pe, "Adjusted EBITDA, Sherritt's own non-GAAP measure, includes its share of the joint ventures")]
        if v("div"): items.append(("dividends_paid", -M(v("div")), pg["CF"], "dividends paid on common shares"))
        for it, val, p, b in items: ins("statement_items", **base, item=it, value=val, currency="CAD", source_document_id=d, page_number=p, basis=b, extraction_confidence="high", check_note=ok)
        rev, ta, te = M(v("revenue")), M(v("ta")), M(v("te")); q = lambda a, b: round(a / b, 4)
        ins("financial_ratios", **base, current_ratio=q(v("tca"), v("tcl")), debt_to_equity=q(v("debt"), v("te")), gross_margin=q(M(gross), rev), operating_margin=q(M(v("op")), rev), net_margin=q(M(v("net")), rev),
            return_on_equity=q(M(v("net")), te), return_on_assets=q(M(v("net")), ta), source_document_id=d, ratio_data={"note": "Calculated from the stored Sherritt statements (IFRS, C$). Read the margins with care: Sherritt's half of the Moa joint venture is left out of revenue but its result is inside operating and net income, so operating and net margins can pass 100% either way. Return on equity and assets use year-end balances."})
        for grp, asset in (("moa", "Moa Joint Venture and Fort Site"), ("ambatovy", "Ambatovy")):
            t = J[grp].get(ys)
            if not t: continue
            p, x = t[0], dict(zip(J["fields"], t[1:]))
            b = ("Sherritt's share: 50% of the Moa Joint Venture; Fort Site 100%" if grp == "moa" else "Sherritt's share: 40%" if y < 2017 else "Sherritt's share: 40% to 10 December 2017, 12% after" if y == 2017 else "Sherritt's share: 12%")
            sus = ("calculated: sustaining 27.2 + tailings facility 24.3, the same basis as 2024 and before; " if y == 2025 else "") + b
            cob = "; includes cobalt sold under the Cobalt Swap" if grp == "moa" and y >= 2023 else ""
            nd = "net direct cash cost (NDCC) per pound of nickel sold, after cobalt and fertilizer by-product credits; " + b
            full, b = b, b.replace("; Fort Site 100%", "")  # the metal is all from the joint venture; Fort Site 100% applies to fertilizer and spending
            nd = nd.replace("; Fort Site 100%", "")
            rowsm = [("mixed_sulphides", "Mixed sulphides (contained nickel and cobalt)", "production", "tonnes", b), ("ni", "Nickel", "production", "tonnes", "finished nickel; " + b), ("co", "Cobalt", "production", "tonnes", "finished cobalt; " + b), ("fert", "Fertilizer", "production", "tonnes", full),
                     ("s_ni", "Nickel", "sales_volume", "tonnes", "finished nickel; " + b), ("s_co", "Cobalt", "sales_volume", "tonnes", "finished cobalt; " + b + cob), ("s_fert", "Fertilizer", "sales_volume", "tonnes", full),
                     ("p_ni", "Nickel", "average_realised_price", "C$/lb", "average realized price; " + b), ("p_co", "Cobalt", "average_realised_price", "C$/lb", "average realized price; " + b + cob), ("p_fert", "Fertilizer", "average_realised_price", "C$/t", "average realized price; " + full),
                     ("ndcc", "Nickel", "unit_cost_cash", "US$/lb", nd), ("rec", "Nickel", "recovery_rate", "%", "nickel recovery, ore to finished metal"), ("sust", "Nickel and cobalt", "capex_sustaining", "C$ million", sus)]
            for f, com, met, unit, basis in rowsm:
                if x[f] is None: continue
                ins("operating_metrics", **base, asset_name=asset, commodity=com, metric=met, value=x[f], unit=unit, basis=basis, source_document_id=d, page_number=p, source_note=f"Management's discussion and analysis, review of operations, {y} report", extraction_confidence="medium" if (y == 2025 and f == "sust") else "high")
SHARE_PAGE = {2015: 124, 2016: 94, 2017: 97, 2018: 104, 2019: 105, 2020: 103, 2021: 100, 2022: 111, 2023: 109, 2024: 109, 2025: 102}

before = counts()
if MODE == "--undo": print("removed", undo()); g.commit(); sys.exit()
for t in TABLES: c.execute(f"SELECT count(*) FROM financials.{t} WHERE company_id=%s", (CO,)); assert c.fetchone()[0] == 0, t
load(); after = counts(); print("added", {t: after[t] - before[t] for t in TABLES})
c.execute("SELECT count(*) FROM financials.balance_sheet WHERE created_by=%s AND abs(total_assets-total_liabilities-total_equity)>110000", (TAG,)); assert c.fetchone()[0] == 0
c.execute("SELECT count(*) FROM financials.income_statement i WHERE created_by=%s AND eps_basic IS NOT NULL AND abs(net_income/(SELECT value FROM financials.statement_items s WHERE s.company_id=i.company_id AND s.period_end_date=i.period_end_date AND item='weighted_avg_shares_basic')-eps_basic)>0.0151", (TAG,)); print("years where profit / shares does not match the printed per-share figure:", c.fetchone()[0])
c.execute("""SELECT extract(year FROM i.period_end_date)::int, round(i.revenue/1e6,1), round((i.line_items->>'combined_revenue_non_gaap')::numeric/1e6,1), round(i.net_income/1e6,1), i.eps_basic, round(b.total_debt/1e6,1), round(f.free_cash_flow/1e6,1),
 max(m.value) FILTER (WHERE m.metric='production' AND m.commodity='Nickel'), max(m.value) FILTER (WHERE m.metric='production' AND m.commodity='Cobalt'), max(m.value) FILTER (WHERE m.metric='unit_cost_cash')
 FROM financials.income_statement i JOIN financials.balance_sheet b USING (company_id,period_end_date) JOIN financials.cash_flow f USING (company_id,period_end_date) JOIN financials.operating_metrics m USING (company_id,period_end_date)
 WHERE i.company_id=575 AND m.asset_name LIKE 'Moa%%' GROUP BY i.period_end_date,i.revenue,i.line_items,i.net_income,i.eps_basic,b.total_debt,f.free_cash_flow ORDER BY 1""".replace("%%", "%"))
print("year revenue combined net eps debt fcf Ni Co NDCC"); [print(*r) for r in c.fetchall()]
if MODE == "--dry":
    print("undo test", undo()); assert counts() == before; g.rollback(); print("TRIAL ONLY: nothing saved")
else: g.commit(); print("SAVED")
